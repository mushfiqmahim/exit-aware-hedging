"""Replay frozen SPY hedge orders at historical pre-close trade-bar references."""
import argparse
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from .data import archive, unique_index
from .horizon_study import COST_BPS, RISK_AVERSION


REFERENCES = {
    "last-reg-close": (1, "close"),
    "1m-open": (1, "open"),
    "5m-open": (5, "open"),
    "15m-open": (15, "open"),
}


def price_references(minutes, days, calendar):
    """Look up exact minute starts in US Eastern wall time. No as-of filling."""
    minutes = unique_index(minutes, "timestamp").sort_index()
    minutes.index = pd.DatetimeIndex(minutes.index).tz_localize("America/New_York")
    result = days[["close"]].rename(columns={"close": "daily-close"}).copy()
    if not result.index.equals(calendar.index):
        raise ValueError("Stock and exchange calendars differ")
    # Test vendor session classification against independently scheduled exchange hours.
    opens = calendar.open.dt.tz_convert("America/New_York")
    closes = calendar.close.dt.tz_convert("America/New_York")
    minute_dates = minutes.index.tz_localize(None).normalize()
    expected = (minutes.index >= opens.reindex(minute_dates).array) & (minutes.index < closes.reindex(minute_dates).array)
    if (not minute_dates.isin(calendar.index).all()
            or not np.array_equal(expected, minutes.session.eq("reg").to_numpy())):
        raise ValueError("Minute session label disagrees with the XNYS schedule")
    for name, (lag, field) in REFERENCES.items():
        times = pd.DatetimeIndex(closes - pd.Timedelta(minutes=lag))
        chosen = minutes.reindex(times)
        if (chosen.empty or not chosen.session.eq("reg").all() or not chosen.transactions.gt(0).all()
                or not chosen.volume.gt(0).all() or not chosen[field].gt(0).all()):
            raise ValueError(f"Missing or invalid exact regular-session bar: {name}")
        result[name] = chosen[field].to_numpy()
    if not np.isfinite(result.to_numpy()).all() or (result <= 0).any().any():
        raise ValueError("Invalid reference prices")
    return result


def stock_references(directory, download):
    import exchange_calendars as xcals

    with ZipFile(archive(directory, "stocks", download)) as z:
        minutes = pd.read_csv(z.open("minute_by_symbol/SPY_minute.csv"),
                              usecols=["timestamp", "open", "close", "volume", "transactions", "session"],
                              parse_dates=["timestamp"])
        days = pd.read_csv(z.open("day_by_symbol/SPY_day.csv"),
                           usecols=["date", "close", "dividend"], parse_dates=["date"]).set_index("date")
    calendar = xcals.get_calendar("XNYS", start="2022-07-01", end="2022-12-31").schedule
    return price_references(minutes, days, calendar), days.dividend.fillna(0)


def replay(ledger, prices):
    """Timing cost positive when trading at the minute reference is adverse."""
    ledger = ledger.copy()
    ledger["date"] = pd.to_datetime(ledger.date)
    ledger["decision"] = pd.to_datetime(ledger.decision)
    if (ledger.duplicated(["episode", "date"]).any()
            or not (ledger.decision < ledger.date).all()
            or not (ledger.trade == ledger.shares_after - ledger.shares_before).all()):
        raise ValueError("Invalid decision clock or trade size")
    for _, book in ledger.groupby("episode", sort=False):
        if (not book.date.is_monotonic_increasing or book.step.tolist() != list(range(6))
                or book.shares_before.iloc[0] != 0 or book.shares_after.iloc[-1] != 0
                or not np.array_equal(book.shares_before.iloc[1:], book.shares_after.iloc[:-1])):
            raise ValueError("Expected a complete, self-financing five-night share path")
    ref = prices.loc[ledger.date].set_axis(ledger.index)
    active = ledger.trade.ne(0)
    if not np.allclose(ref.loc[active, "daily-close"], ledger.loc[active, "spy_fill"], rtol=0, atol=1e-8):
        raise ValueError("Stored SPY fill and daily source price disagree")
    daily = ref["daily-close"]
    if not np.allclose(ledger.spy_cost, ledger.trade.abs() * daily * COST_BPS / 10000, atol=1e-8, rtol=0):
        raise ValueError("Ledger cost and baseline SPY notional disagree")
    summaries, episodes = [], []
    for name, price in ref.items():
        # At an unchanged EOD mark this is the exact cash difference for that order.
        cash_cost = ledger.trade * (price - daily)
        fee_change = ledger.trade.abs() * (price - daily) * COST_BPS / 10000
        net_change = -cash_cost - fee_change
        frame = ledger[["episode", "step"]].assign(
            timing_cost=cash_cost, adverse=cash_cost.clip(lower=0), favorable=-cash_cost.clip(upper=0),
            fee_change=fee_change, net_change=net_change, base_net=ledger.net,
            replay_net=ledger.net + net_change, gross=ledger.gross - cash_cost)
        agg = frame.groupby("episode")[["timing_cost", "adverse", "favorable",
                                       "fee_change", "net_change", "base_net", "replay_net"]].sum()
        episodes.append(agg.reset_index().assign(reference=name))
        # An entry-close order can affect cash before the first close-to-close holding interval.
        pnl = frame.loc[frame.step > 0, ["episode", "step", "gross"]].copy()
        first = pnl.step.eq(1)
        pnl.loc[first, "gross"] += pnl.loc[first, "episode"].map(
            frame.loc[frame.step.eq(0)].set_index("episode").gross)
        spy_cost = ledger.spy_cost.sum() + fee_change.sum()
        error = pnl.gross.std()
        summaries.append(dict(reference=name, episodes=len(agg), intervals=len(pnl), orders=int(active.sum()),
                              timing_cost=cash_cost.sum(), adverse=cash_cost.clip(lower=0).sum(),
                              favorable=-cash_cost.clip(upper=0).sum(), fee_change=fee_change.sum(),
                              net_change=net_change.sum(), base_net=ledger.net.sum(),
                              replay_net=agg.replay_net.sum(), min_episode_change=agg.net_change.min(),
                              max_episode_change=agg.net_change.max(), spy_cost=spy_cost,
                              error=error, risk_cost_per_day=RISK_AVERSION * error**2 / 2 + spy_cost / len(pnl)))
    return pd.DataFrame(summaries), pd.concat(episodes, ignore_index=True)


def reconcile_cash(ledger, prices, dividends, episodes):
    """Independently sum flat-to-flat cash using raw option fills and distributions."""
    dates = pd.DatetimeIndex(ledger.date)
    q = ledger.trade.to_numpy()
    option_cash = 100 * ledger.option_fill.fillna(0) * ((ledger.step == 0).astype(int) - (ledger.step == 5).astype(int))
    cash_dividends = dividends.loc[dates].to_numpy() * ledger.shares_before
    for reference in prices.columns:
        price = prices.loc[dates, reference].to_numpy()
        cash = option_cash + cash_dividends - q * price - abs(q) * price * COST_BPS / 10000
        direct = cash.groupby(ledger.episode).sum()
        report = episodes.loc[episodes.reference.eq(reference)].set_index("episode").loc[direct.index]
        if not np.allclose(direct, report.replay_net, rtol=0, atol=1e-6):
            raise ValueError(f"Episode cash and marked P&L disagree: {reference}")


def run(data, baseline, horizons, output, download=False):
    prices, dividends = stock_references(data, download)
    base = pd.read_csv(baseline)
    lab = pd.read_csv(horizons)
    complete = pd.concat([base.loc[base.policy.eq("delta")].assign(policy="daily-delta"), lab],
                         ignore_index=True)
    if set(complete.policy) != {"daily-delta", "one-step", "final-night", "five-night"}:
        raise ValueError("Expected daily delta and all three horizon policies")
    summaries, episodes = [], []
    keys = ["episode", "date", "step", "contract"]
    reference = complete.loc[complete.policy == "one-step", keys].reset_index(drop=True)
    for policy, ledger in complete.groupby("policy"):
        if not reference.equals(ledger[keys].reset_index(drop=True)):
            raise ValueError("Policies have different positions or calendar dates")
        summary, paths = replay(ledger.reset_index(drop=True), prices)
        reconcile_cash(ledger, prices, dividends, paths)
        summaries.append(summary.assign(policy=policy))
        episodes.append(paths.assign(policy=policy))
    result = pd.concat(summaries, ignore_index=True)
    baseline_scores = result.loc[result.reference.eq("daily-close")].set_index("policy")
    contrasts = []
    for label in ("daily-delta", "one-step"):
        for ref_name, group in result.groupby("reference", sort=False):
            view = group.set_index("policy")
            def gap(frame, metric):
                return frame.at["five-night", metric] - frame.at[label, metric]
            contrasts.append(dict(reference=ref_name, candidate="five-night", comparator=label,
                                  net_pnl_gap=gap(view, "replay_net"),
                                  change_in_net_pnl_gap=gap(view, "replay_net") - gap(baseline_scores, "base_net"),
                                  error_gap=gap(view, "error"), score_gap=gap(view, "risk_cost_per_day"),
                                  change_in_score_gap=gap(view, "risk_cost_per_day")
                                                      - gap(baseline_scores, "risk_cost_per_day")))
    output.mkdir(parents=True, exist_ok=True)
    pd.DataFrame(contrasts).to_csv(output / "contrasts.csv", index=False, float_format="%.12g")
    result.to_csv(output / "summary.csv", index=False, float_format="%.12g")
    pd.concat(episodes, ignore_index=True).to_csv(output / "episodes.csv", index=False, float_format="%.12g")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--baseline", type=Path, default=Path("work/ledger.csv"))
    parser.add_argument("--horizons", type=Path, default=Path("work/horizon/horizon-ledger.csv"))
    parser.add_argument("--output", type=Path, default=Path("work/timing"))
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    run(args.data, args.baseline, args.horizons, args.output, args.download)


if __name__ == "__main__":
    main()
