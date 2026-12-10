"""Replay the frozen August 19, 2025 quote-clock experiment."""

import argparse
from dataclasses import dataclass
from pathlib import Path
from typing import NamedTuple

import numpy as np
import pandas as pd


DATE = '2025-08-19'
EXPIRY = '2025-09-19'
PREVIOUS_CLOSE = 6449.15
OPEN = (9 * 60 + 30) * 60_000
CLOCKS = range(OPEN + 60_000, 16 * 3_600_000, 60_000)
SIDE_FIELDS = {side: [side, side + '_size', side + '_exchange', side + '_condition']
               for side in ('bid', 'ask')}


def select_strike(path):
    strikes = set()
    for chunk in pd.read_csv(path, usecols=['symbol', 'right', 'expiration', 'strike'], chunksize=250_000):
        eligible = chunk.symbol.eq('SPX') & chunk.right.eq('PUT') & chunk.expiration.eq(EXPIRY)
        strikes.update(chunk.loc[eligible, 'strike'].dropna().unique())
    if not strikes:
        raise ValueError('No eligible standard SPX September puts')
    return min(strikes, key=lambda value: (abs(value - PREVIOUS_CLOSE), value))


def quote_frames(path, strike=None):
    columns = ['timestamp', *SIDE_FIELDS['bid'], *SIDE_FIELDS['ask']]
    with pd.read_csv(path, chunksize=150_000) as reader:
        for frame in reader:
            if strike is not None:
                frame = frame.loc[frame.symbol.eq('SPX') & frame.right.eq('PUT')
                                  & frame.expiration.eq(EXPIRY) & frame.strike.eq(strike)]
            if frame.empty:
                continue
            stamp = pd.to_datetime(frame.timestamp, format='ISO8601')
            midnight = pd.Timestamp(DATE)
            if not stamp.dt.normalize().eq(midnight).all():
                raise ValueError('Date outside the frozen sample')
            millis = (stamp - midnight) // pd.Timedelta(milliseconds=1)
            if not (midnight + pd.to_timedelta(millis, unit='ms')).eq(stamp).all():
                raise ValueError('Unexpected submillisecond timestamp')
            frame = frame.assign(timestamp=millis).loc[millis >= OPEN, columns]
            if not frame.empty:
                yield frame


class Side(NamedTuple):
    price: float
    size: int
    exchange: int
    condition: int


@dataclass
class Snapshot:
    at: int
    bid: Side | None
    ask: Side | None
    bid_change: int | None
    ask_change: int | None
    same_time_reports: int
    candidate_cost_low: float = np.nan
    candidate_cost_high: float = np.nan


    def valid(self):
        sides = [self.bid, self.ask]
        return (all(s is not None and np.isfinite(s).all() and s.price > 0 and s.exchange > 0
                    and s.size > 0 and float(s.size).is_integer() and s.condition in (0, 50)
                    for s in sides) and self.bid.price <= self.ask.price)


def change_time(previous, current, previous_time, timestamp):
    """Identify the last visible side change without guessing equal-time row order."""
    if len(current) > 1 or (previous and current.isdisjoint(previous)):
        return timestamp
    if len(previous) == 1:
        return previous_time
    # Initial singleton, or prior group with multiple possible terminal values.
    return None


def terminal_side(frame, side, previous, prior_change):
    """Recover the last visible side change from a chronologically sorted slice."""
    times = frame.timestamp.to_numpy()
    values = frame[SIDE_FIELDS[side]].to_numpy()
    end = np.searchsorted(times, times[-1])
    current = {tuple(v) for v in values[end:]}
    if len(current) > 1:
        return current, times[-1]
    final = next(iter(current))
    differences = np.flatnonzero((values != final).any(axis=1))
    if not len(differences):
        return current, change_time(previous, current, prior_change, times[0])
    differing_time = times[differences[-1]]
    left, right = np.searchsorted(times, differing_time), np.searchsorted(times, differing_time, 'right')
    # The unknown last state of the differing group may already match the current side.
    if (values[left:right] == final).all(axis=1).any():
        return current, None
    return current, times[right]


def observe(frames, clocks):
    """Stream CSV chunks; preserve disorder diagnostics and group equal vendor timestamps."""
    clocks = np.asarray(clocks)
    pending, snapshots, at_cutoff, crossed = {}, {}, set(), set()
    previous = {'bid': set(), 'ask': set()}
    changed = {'bid': None, 'ask': None}
    last = None
    cursor = watermark = 0
    backward_rows = max_lag = 0
    observations = 0

    def finalize(stop):
        nonlocal cursor, last
        while cursor < stop:
            parts = pending.pop(cursor, [])
            if parts:
                batch = pd.concat(parts, ignore_index=True).sort_values('timestamp')
                for side in previous:
                    previous[side], changed[side] = terminal_side(batch, side, previous[side], changed[side])
                states = [Side(*next(iter(states))) if len(states) == 1 else None
                          for states in previous.values()]
                stamp = int(batch.timestamp.iloc[-1])
                n = len(batch) - batch.timestamp.searchsorted(stamp)
                # If side sizes disagree, preserve a price-only diagnostic for the
                # final-clock report when every possible final quote is two-sided and firm.
                tail = batch.iloc[-n:].drop_duplicates()
                options = []
                for row in tail.itertuples(index=False):
                    sides = [Side(*(getattr(row, key) for key in SIDE_FIELDS[side])) for side in previous]
                    candidate = Snapshot(stamp, *sides, None, None, n)
                    options.append((candidate.ask.price - candidate.bid.price) / 2 if candidate.valid() else np.nan)
                last = Snapshot(stamp, *states, changed['bid'], changed['ask'], n,
                                float(np.min(options)), float(np.max(options)))
            snapshots[clocks[cursor]] = last
            cursor += 1

    for frame in frames:
        ts = frame.timestamp.to_numpy()
        observations += len(ts)
        high = np.maximum.accumulate(np.maximum(ts, watermark))
        behind = high > ts
        if behind.any():
            lag = high[behind] - ts[behind]
            max_lag = max(max_lag, int(lag.max()))
            backward_rows += int(behind.sum())
            # Reject a clock if source order places any pre-clock report after a
            # report at or beyond it. Multiple reports within one millisecond
            # receive no arbitrary tie breaker.
            low_bins = np.searchsorted(clocks, ts[behind], side='right')
            high_bins = np.searchsorted(clocks, high[behind], side='right')
            for lo, hi in set(zip(low_bins, high_bins)):
                crossed.update(clocks[lo:hi])
        watermark = high[-1]
        within = ts[np.isin(ts, clocks)]
        at_cutoff.update(within)
        bins = np.searchsorted(clocks, ts, side='right')
        for index, group in frame.groupby(bins, sort=False):
            if index < cursor:
                raise ValueError('Late source record outside replay buffer')
            if index < len(clocks):
                pending.setdefault(index, []).append(group)
        # Keep the current and previous interval across input chunk boundaries.
        # A later cross-cutoff record is explicitly detected above.
        finalize(max(0, int(bins.max()) - 1))
    finalize(len(clocks))
    return snapshots, at_cutoff, crossed, {
        'raw_rows': observations, 'rows_behind_prior_max': backward_rows, 'max_reversal_ms': max_lag}


def clock_record(clock, option, stock, exact=(False, False), crossed=(False, False)):
    result = {'clock_ms': clock}
    for i, (label, state) in enumerate([('option', option), ('stock', stock)]):
        present = state is not None
        resolved = present and state.bid is not None and state.ask is not None
        result[label + '_present'] = present
        result[label + '_ambiguous_state'] = present and not resolved
        result[label + '_asof_tied'] = present and state.same_time_reports > 1
        result[label + '_excluded_at_cutoff'] = exact[i]
        result[label + '_crossed_cutoff_order'] = crossed[i]
        result[label + '_valid'] = present and state.valid() and not crossed[i]
        result[label + '_message_age_ms'] = clock - state.at if present else np.nan
        for side in ['bid', 'ask']:
            changed = getattr(state, side + '_change') if present else None
            result[f'{label}_{side}_change_age_ms'] = clock - changed if changed is not None else np.nan
    result['valid'] = result['option_valid'] and result['stock_valid']
    for label, keys in [('message', ['option_message_age_ms', 'stock_message_age_ms']),
                        ('visible', [f'{leg}_{side}_change_age_ms' for leg in ('option', 'stock')
                                     for side in ('bid', 'ask')])]:
        ages = np.array([result[key] for key in keys])
        result[label + '_all_times_known'] = bool(np.isfinite(ages).all())
        result[label + '_max_age_ms'] = ages.max()
        result[label + '_skew_ms'] = ages.max() - ages.min()
    for units in [1, 100]:
        result[f'capacity_{units}x'] = (result['valid'] and option.bid.size >= 1
                                         and stock.bid.size * units >= 500)
    for label, state, multiplier in [('option', option, 100), ('stock', stock, 500)]:
        result[label + '_half_spread_usd'] = (round((state.ask.price - state.bid.price) * multiplier / 2, 6)
                                              if result[label + '_valid'] else np.nan)
    result['combined_half_spread_usd'] = result['option_half_spread_usd'] + result['stock_half_spread_usd']
    if option and stock:
        for end in ['low', 'high']:
            result[f'candidate_combined_cost_{end}_usd'] = round(
                100 * getattr(option, 'candidate_cost_' + end) + 500 * getattr(stock, 'candidate_cost_' + end), 6)
    return result


def summarize(clocks):
    overall = {'attempted_clocks': len(clocks), 'both_valid': int(clocks.valid.sum()),
               'strict_verified_spx_spy': 0}
    for leg in ['option', 'stock']:
        for field in ['present', 'ambiguous_state', 'asof_tied', 'excluded_at_cutoff', 'crossed_cutoff_order', 'valid']:
            key = f'{leg}_{field}'
            overall[key] = int(clocks[key].sum())
    for branch in ['message', 'visible']:
        known = clocks.valid & clocks[f'{branch}_all_times_known']
        fresh = known & clocks[f'{branch}_max_age_ms'].le(1000)
        overall[branch + '_known_before_size'] = int(known.sum())
        overall[branch + '_fresh_before_size'] = int(fresh.sum())
        overall[branch + '_synchronous_before_size'] = int((fresh & clocks[f'{branch}_skew_ms'].le(100)).sum())
    counts = []
    for units in [1, 100]:
        capacity = clocks[f'capacity_{units}x']
        for branch in ['message', 'visible']:
            known = capacity & clocks[f'{branch}_all_times_known']
            fresh = known & clocks[f'{branch}_max_age_ms'].le(1000)
            synchronous = fresh & clocks[f'{branch}_skew_ms'].le(100)
            row = {'shares_per_reported_stock_unit': units, 'timestamp_diagnostic': branch,
                   'valid': int(clocks.valid.sum()), 'capacity': int(capacity.sum()), 'known': int(known.sum()),
                   'fresh': int(fresh.sum()), 'synchronous': int(synchronous.sum())}
            for stage, keep in [('capacity', capacity), ('synchronous', synchronous)]:
                for leg in ['option', 'stock', 'combined']:
                    values = clocks.loc[keep, leg + '_half_spread_usd']
                    row[f'{stage}_{leg}_mean_cost_usd'] = values.mean()
                    if leg == 'combined':
                        row[f'{stage}_combined_median_cost_usd'] = values.median()
            counts.append(row)
    return pd.DataFrame([overall]), pd.DataFrame(counts)


def study(paths, out):
    strike = select_strike(paths['spx'])
    opt, opt_at, opt_cross, opt_info = observe(quote_frames(paths['spx'], strike), CLOCKS)
    stk, stk_at, stk_cross, stk_info = observe(quote_frames(paths['stock']), CLOCKS)
    clocks = pd.DataFrame([clock_record(c, opt[c], stk[c], (c in opt_at, c in stk_at),
                                        (c in opt_cross, c in stk_cross)) for c in CLOCKS])
    overall, stages = summarize(clocks)
    for name, meta in [('option', opt_info), ('stock', stk_info)]:
        for key, value in meta.items():
            overall[f'{name}_{key}'] = value
    overall.insert(0, 'contract', f'SPX250919P{round(strike * 1000):08d}')
    last = clocks.tail(1).drop(columns='clock_ms').assign(clock_et='15:59:00')
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    for name, table in [('coverage', overall), ('screens', stages), ('close-minus-one', last)]:
        table.to_csv(out / f'{name}.csv', index=False, float_format='%.6f')


def main():
    from .theta_sample import source_files
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache', type=Path, required=True)
    parser.add_argument('--archive', type=Path)
    parser.add_argument('--download', action='store_true')
    parser.add_argument('--out', type=Path, default=Path('work/public-tick'))
    args = parser.parse_args()
    study(source_files(args.cache, archive=args.archive, download=args.download, keys=('spx', 'stock')), args.out)


if __name__ == '__main__':
    main()
