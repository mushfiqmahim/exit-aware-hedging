"""Audit frozen SPX/SPY orders at synchronized, backwards-looking national quotes."""
import argparse
import hashlib
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from .data import archive, unique_index
from .horizon_study import COST_BPS, RISK_AVERSION, risk_cost

EVENTS = 'symbol event_ts sequence bid_ts ask_ts bid ask bid_size ask_size source'.split()
ORDER_KEYS = 'policy episode date decision contract step shares_before trade shares_after'.split()
ORDER_HASH = 'b95de45ae371684ae6b765e63f2aaa1b95aa0a4c96f875ce54cc59ae29106717'
OPTION_FILL_HASH = '7cf6884c6f56ec7413fc7e83813092e3546380a19a37a8c99e6bf6b405da0bf3'
POLICIES = ('daily-delta', 'one-step', 'five-night', 'final-night')
GROSS_INTERVALS = [f'gross_interval_{i}' for i in range(1, 6)]


def digest(frame):
    return hashlib.sha256(frame.to_csv(index=False, lineterminator='\n', float_format='%.8f').encode()).hexdigest()


def frozen_books(baseline, horizons):
    base = pd.read_csv(baseline)
    books = pd.concat([base.loc[base.policy.eq('delta')].assign(policy='daily-delta'),
                       pd.read_csv(horizons)], ignore_index=True)
    if digest(books[ORDER_KEYS].sort_values(['policy', 'date'])) != ORDER_HASH:
        raise ValueError('Order path differs from the frozen 14-episode SPX study')
    for _, rows in books.groupby('policy'):
        fills = rows.loc[rows.step.isin([0, 5]), ['date', 'contract', 'option_fill']].sort_values('date')
        if digest(fills) != OPTION_FILL_HASH:
            raise ValueError('Baseline opening or closing option price differs from frozen ledger')
    for col in ['episode', 'date', 'decision']:
        books[col] = pd.to_datetime(books[col])
    return books


def exchange_schedule():
    import exchange_calendars as xcals

    return xcals.get_calendar('XNYS', start='2022-07-01', end='2022-12-31').schedule


def check_book_clock(book, schedule):
    indices = schedule.index.get_indexer(book.date)
    if (len(indices) != 6 or min(indices) < 1 or not (np.diff(indices) == 1).all()
            or not (schedule.index[indices - 1] == book.decision).all()):
        raise ValueError('Orders require six consecutive sessions and strictly previous-session decisions')


def preclose_cutoff(session, minutes_before_close):
    cutoff = session.close - pd.Timedelta(minutes=minutes_before_close)
    if not session.open <= cutoff < session.close:
        raise ValueError('Requested clock is outside regular session')
    return cutoff


def market_inputs(directory, download):

    with ZipFile(archive(directory, 'stocks', download)) as z:
        days = pd.read_csv(z.open('day_by_symbol/SPY_day.csv'), usecols=['date', 'close', 'dividend'],
                           parse_dates=['date'])
        days = unique_index(days, 'date')
    days['dividend'] = days.dividend.fillna(0)
    schedule = exchange_schedule()
    if not days.index.equals(schedule.index):
        raise ValueError('Pinned SPY data and exchange sessions differ')
    return schedule, days


def check_manifest(manifest, checksum, quotes):
    if manifest.get('sha256') != checksum:
        raise ValueError('Normalized quote digest differs from source manifest')
    for leg in ['SPY', 'SPX']:
        meta = manifest.get('feeds', {}).get(leg, {})
        if (meta.get('coverage') != 'national_nbbo' or not str(meta.get('documentation', '')).startswith('https://')
                or not isinstance(meta.get('normalization'), str) or not meta['normalization'].strip()
                or not isinstance(meta.get('source'), str) or not meta['source'].strip()):
            raise ValueError(f'{leg} requires a documented national NBBO source and extraction notes')
        expected = quotes.symbol.eq('SPY') if leg == 'SPY' else quotes.symbol.ne('SPY')
        if not quotes.loc[expected, 'source'].eq(meta['source']).all():
            raise ValueError(f'{leg} event source differs from source manifest')


def prepare_events(quotes):
    states = quotes[EVENTS].copy()
    if states.empty:
        return {}
    if not states.symbol.str.fullmatch(r'SPY|SPX\d{6}P\d{8}', na=False).all():
        raise ValueError('Expected SPY or a compact standard SPX put identifier')
    for col in ['event_ts', 'bid_ts', 'ask_ts']:
        fields = states[col].astype('string')
        if (col == 'event_ts' and fields.isna().any()) or not fields.dropna().str.contains(r'(?:Z|[+-]\d\d:\d\d)$').all():
            raise ValueError(f'{col} requires explicit timezone offsets')
        states[col] = pd.to_datetime(fields, utc=True, format='ISO8601')
    for col in ['sequence', 'bid', 'ask', 'bid_size', 'ask_size']:
        states[col] = pd.to_numeric(states[col], errors='raise')
    if (not np.isfinite(states.sequence).all() or (states.sequence < 0).any()
            or (states.sequence % 1 != 0).any() or states.duplicated(['symbol', 'event_ts', 'sequence']).any()):
        raise ValueError('Ambiguous event order or invalid sequence')
    states = states.sort_values(['symbol', 'event_ts', 'sequence'])
    return {symbol: part.set_index('event_ts') for symbol, part in states.groupby('symbol')}


def asof(stream, opening, cutoff, max_age):
    if stream is None:
        return None, 'missing'
    index = stream.index.searchsorted(cutoff, side='right') - 1
    if index < 0 or stream.index[index] < opening:
        return None, 'missing'
    update = stream.index[index]
    row = stream.iloc[index]
    times = [row.bid_ts, row.ask_ts]
    if pd.isna(times).any() or min(times) < opening or max(times) > update:
        return None, 'invalid side timestamp'
    if not np.isfinite([row.bid, row.ask]).all() or min(row.bid, row.ask) <= 0:
        return None, 'invalid price'
    if row.bid > row.ask:
        return None, 'crossed'
    if (not np.isfinite([row.bid_size, row.ask_size]).all() or min(row.bid_size, row.ask_size) <= 0
            or row.bid_size % 1 or row.ask_size % 1):
        return None, 'invalid size'
    if cutoff - min(times) > max_age:
        return None, 'stale'
    return row, 'ok'


def baseline_cash(book, days):
    data = days.loc[book.date]
    close, dividend = data.close.to_numpy(), data.dividend.to_numpy()
    before, trade, after = (book[c].to_numpy() for c in ['shares_before', 'trade', 'shares_after'])
    if (book.step.tolist() != list(range(6)) or book.date.iloc[0] != book.episode.iloc[0]
            or book.contract.nunique() != 1 or not book.date.is_unique
            or before[0] != 0 or after[-1] != 0 or not np.array_equal(before[1:], after[:-1])
            or not np.array_equal(after - before, trade) or not np.isfinite(trade).all() or (trade % 1).any()):
        raise ValueError('Invalid six-session frozen order path')
    if (not np.isfinite(close).all() or (close <= 0).any() or not np.isfinite(dividend).all()
            or (dividend < 0).any() or not np.isfinite(book.net).all()):
        raise ValueError('Invalid daily cash reference')
    fee = abs(trade) * close * COST_BPS / 10000
    if (not np.allclose(fee, book.spy_cost, atol=1e-7, rtol=0)
            or not np.allclose(close[trade != 0], book.spy_fill[trade != 0], atol=1e-7, rtol=0)):
        raise ValueError('Stored trade reference or modeled cost differs from daily SPY data')
    cash_dividend = before @ dividend
    option_cash = 100 * (book.option_fill.iloc[0] - book.option_fill.iloc[-1])
    cash = option_cash + cash_dividend - trade @ close - fee.sum()
    if not np.isclose(cash, book.net.sum(), atol=1e-6, rtol=0):
        raise ValueError('Baseline terminal cash and marked P&L do not reconcile')
    return cash, cash_dividend


def replay(books, quotes, schedule, days, minutes_before_close=1, max_age_ms=1000, max_skew_ms=100):
    if not np.isfinite([minutes_before_close, max_age_ms, max_skew_ms]).all() or min(minutes_before_close, max_age_ms, max_skew_ms) < 0 or minutes_before_close == 0:
        raise ValueError('Expected a pre-close clock and finite nonnegative bounds')
    age, skew = pd.Timedelta(milliseconds=max_age_ms), pd.Timedelta(milliseconds=max_skew_ms)
    streams = prepare_events(quotes)
    audit, episodes = [], []
    for (policy, episode), book in books.groupby(['policy', 'episode'], sort=True):
        book = book.sort_values('date')
        check_book_clock(book, schedule)
        baseline, dividends = baseline_cash(book, days)
        day_cash, midpoints, stock_cross, option_cross = [], [], [], []
        for order in book.itertuples():
            session = schedule.loc[order.date]
            cutoff = preclose_cutoff(session, minutes_before_close)
            stock, stock_status = asof(streams.get('SPY'), session.open, cutoff, age)
            put, put_status = asof(streams.get(order.contract), session.open, cutoff, age)
            status = 'ok'
            if stock is None or put is None:
                status = 'unavailable'
            else:
                stamps = [stock.ask_ts, stock.bid_ts, put.ask_ts, put.bid_ts]
                if max(stamps) - min(stamps) > skew:
                    status = 'asynchronous'
                elif order.trade > stock.ask_size or -order.trade > stock.bid_size:
                    status = 'SPY size'
                # Every valid option side has at least one whole contract; this book sells one.
            audit.append(dict(policy=policy, episode=episode, date=order.date, cutoff_utc=cutoff.tz_convert('UTC'),
                              spy_status=stock_status, spx_status=put_status, status=status))
            if status != 'ok':
                continue
            option_order = -1 if order.step == 0 else 1 if order.step == 5 else 0
            option_price = put.ask if option_order > 0 else put.bid
            stock_price = stock.ask if order.trade > 0 else stock.bid
            day_cash.append(-100 * option_order * option_price - order.trade * stock_price)
            midpoints.append(((put.ask + put.bid) / 2, (stock.ask + stock.bid) / 2))
            stock_cross.append(abs(order.trade) * (stock.ask - stock.bid) / 2)
            option_cross.append(100 * abs(option_order) * (put.ask - put.bid) / 2)
        row = dict(policy=policy, episode=episode, planned_sessions=6, qualified_sessions=len(day_cash),
                   baseline_net=baseline, dividend_cash=dividends, quote_reference_net=np.nan,
                   change_from_baseline=np.nan, spy_crossing=np.nan, spx_crossing=np.nan)
        row.update(dict.fromkeys(GROSS_INTERVALS, np.nan))
        if len(day_cash) == 6:
            cash = sum(day_cash) + dividends
            changes = np.diff(midpoints, axis=0)
            stock_return = changes[:, 1] + days.loc[book.date.iloc[1:], 'dividend'].to_numpy()
            gross = -100 * changes[:, 0] + book.shares_before.to_numpy()[1:] * stock_return
            marked = gross.sum() - sum(stock_cross) - sum(option_cross)
            if not np.isclose(cash, marked, atol=1e-6, rtol=0):
                raise ArithmeticError('Paired quote cash and independent marked P&L disagree')
            row.update(zip(GROSS_INTERVALS, gross, strict=True))
            row.update(quote_reference_net=cash, change_from_baseline=cash - baseline,
                       spy_crossing=sum(stock_cross), spx_crossing=sum(option_cross))
        episodes.append(row)
    return pd.DataFrame(audit), pd.DataFrame(episodes)


def contrasts(episodes):
    """Pool signed midpoint P&Ls from identical complete positions before taking sample variance."""
    rows = []
    pivot = episodes.pivot(index='episode', columns='policy', values='quote_reference_net')
    series = episodes.set_index(['policy', 'episode']).sort_index()
    for ref in ['daily-delta', 'one-step']:
        common = pivot[['five-night', ref]].dropna()
        diff = common['five-night'] - common[ref]
        row = dict(candidate='five-night', reference=ref, planned_episodes=len(pivot),
                   common_episodes=len(common), common_intervals=5 * len(common),
                   net_difference=diff.sum(min_count=1))
        for label, policy in [('candidate', 'five-night'), ('reference', ref)]:
            group = series.loc[policy].loc[common.index]
            gross = group[GROSS_INTERVALS].to_numpy().ravel()
            cost = group.spy_crossing.to_numpy()
            if not np.isfinite(gross).all() or not np.isfinite(cost).all() or (cost < 0).any():
                raise ValueError('Complete positions require all five gross intervals and SPY crossing costs')
            variance = gross.var(ddof=1) if len(gross) else np.nan
            fee = cost.sum() / len(gross) if len(gross) else np.nan
            row[f'{label}_daily_error'] = np.sqrt(variance)
            row[f'{label}_spy_crossing_per_interval'] = fee
            row[f'{label}_risk_cost_per_interval'] = risk_cost(variance, fee, RISK_AVERSION)
        row['risk_cost_difference'] = row['candidate_risk_cost_per_interval'] - row['reference_risk_cost_per_interval']
        rows.append(row)
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--quotes', type=Path, required=True, help='Normalized event CSV, possibly header only')
    parser.add_argument('--manifest', type=Path, help='Reviewed national-feed provenance, required for nonempty input')
    parser.add_argument('--baseline', type=Path, default=Path('work/ledger.csv'))
    parser.add_argument('--horizons', type=Path, default=Path('work/horizon/horizon-ledger.csv'))
    parser.add_argument('--data', type=Path, default=Path('data'))
    parser.add_argument('--download', action='store_true', help='Download the pinned baseline SPY archive if missing')
    parser.add_argument('--output', type=Path, default=Path('work/paired-quotes'))
    parser.add_argument('--minutes-before-close', type=int, default=1)
    parser.add_argument('--max-age-ms', type=int, default=1000)
    parser.add_argument('--max-skew-ms', type=int, default=100)
    args = parser.parse_args()
    books = frozen_books(args.baseline, args.horizons)
    schedule, days = market_inputs(args.data, args.download)
    with args.quotes.open('rb') as f:
        checksum = hashlib.file_digest(f, 'sha256').hexdigest()
        f.seek(0)
        quotes = pd.read_csv(f, usecols=EVENTS)
    if not quotes.empty and args.manifest is None:
        raise ValueError('Nonempty historical events require --manifest')
    if args.manifest:
        check_manifest(json.loads(args.manifest.read_text()), checksum, quotes)
    audit, episodes = replay(books, quotes, schedule, days, args.minutes_before_close,
                             args.max_age_ms, args.max_skew_ms)
    result = contrasts(episodes)
    args.output.mkdir(exist_ok=True, parents=True)
    for file, frame in [('coverage', audit), ('episodes', episodes), ('contrasts', result)]:
        frame.to_csv(args.output / f'{file}.csv', index=False, float_format='%.12g')
    config = dict(orders_sha256=ORDER_HASH, events_sha256=checksum, event_count=len(quotes),
                  minutes_before_close=args.minutes_before_close, max_age_ms=args.max_age_ms,
                  max_skew_ms=args.max_skew_ms, risk_aversion=RISK_AVERSION)
    (args.output / 'run.json').write_text(json.dumps(config, indent=2) + '\n')
    print(result.to_string(index=False))


if __name__ == '__main__':
    main()
