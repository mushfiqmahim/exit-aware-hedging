"""Frozen August 2019 standard SPX delta-hedging pilot."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .backtest import simulate, summarize
from .data import unique_index
from .etf_replication import HASHES, inputs
from .horizon import dynamic_hedge
from .horizon_study import COST_BPS, RISK_AVERSION, risk_cost
from .model import cost_aware, eligible, select_put
from .spx_august_source import ARCHIVE, SESSIONS, read_august_2019


def read_spy_history(directory, download):
    name = "underlying_prices.parquet"
    inputs(directory, download, {name: HASHES[name]})
    frame = pd.read_parquet(directory / name,
                            columns=["date", "symbol", "close", "dividend_amount", "split_coefficient"],
                            filters=[("date", ">=", "2019-01-01"), ("date", "<=", "2019-08-30")])
    frame["date"] = pd.to_datetime(frame.date)
    frame = unique_index(frame, "date").sort_index()
    if (not frame.symbol.eq("SPY").all() or not frame.split_coefficient.eq(1).all()
            or not np.isfinite(frame[["close", "dividend_amount"]]).all().all()
            or not frame.close.gt(0).all() or not frame.dividend_amount.ge(0).all()):
        raise ValueError("Invalid SPY price, dividend or split in estimation history")
    return frame.rename(columns={"dividend_amount": "dividend"})


def rolling_variance(history, dates):
    variance = (history.close.diff() + history.dividend).rolling(40, min_periods=40).var(ddof=1)
    values = variance.reindex(dates)
    if not np.isfinite(values).all() or not values.gt(0).all():
        raise ValueError("Each signal needs 40 preceding daily dollar changes through its own close")
    return values


def plan_episodes(spy, chains):
    """Freeze contracts on preceding closes and account for each complete planned block."""
    schedule, decision_contract = [], {}
    days = spy.index
    for i in range(1, len(days) - 5, 6):
        decision, entry = days[i - 1], days[i]
        selection = chains[decision]
        reason, contract, missing = "included", "", []
        if eligible(selection).empty:
            reason = "no eligible put on selection date"
        else:
            contract = select_put(selection)
            marks = days[i:i + 6]
            active_decisions = days[i - 1:i + 4]
            missing = [d for d in marks if contract not in chains[d].index]
            if missing:
                reason = "missing selected mark"
            else:
                missing = [d for d in active_decisions if not bool(chains[d].at[contract, "valid"])]
                if missing:
                    reason = "missing live decision Greek"
                else:
                    decision_contract.update({d: contract for d in active_decisions})
        schedule.append(dict(episode=entry, selection=decision, exit=days[i + 5],
                             contract=contract, reason=reason,
                             missing_dates="|".join(str(d.date()) for d in missing)))
    return pd.DataFrame(schedule), decision_contract


def gamma_step(put, spy_close, variance):
    return 100 * abs(put.gamma) * (put.underlying_close / spy_close)**2 * np.sqrt(variance)


def terminal_cash(book, spy):
    """Sum order-level cash flows from a flat opening to a flat close."""
    entry, exit_row = book.iloc[0], book.iloc[-1]
    if entry.step != 0 or exit_row.step != 5 or book.trade.sum() != 0:
        raise ValueError("Book must begin and end flat")
    price = spy.close.reindex(book.date).to_numpy()
    spy_cash = -np.dot(book.trade, price)
    dividend_cash = np.dot(book.shares_before, spy.dividend.reindex(book.date))
    option_cash = 100 * (entry.option_fill - exit_row.option_fill)
    fees = np.dot(book.trade.abs(), price) * COST_BPS / 10000
    return option_cash + spy_cash + dividend_cash - fees


def run(spy, chains, history, output):
    if not spy.index.equals(SESSIONS) or list(chains) != list(spy.index):
        raise ValueError("Expected all 22 August SPY and SPX dates")
    aligned = history.reindex(spy.index)
    if aligned.close.isna().any() or not np.array_equal(spy.dividend, aligned.dividend):
        raise ValueError("SPY history calendar or carried dividends disagree")
    signals = rolling_variance(history, spy.index).to_frame("variance")
    schedule, selected = plan_episodes(spy, chains)
    output.mkdir(parents=True, exist_ok=True)
    schedule.to_csv(output / "schedule.csv", index=False)
    included = schedule.loc[schedule.reason == "included", "episode"]
    if included.empty:
        raise ValueError("No complete cases; see schedule.csv")

    def one_step(target, previous, variance, cost, risk, nights, day):
        return cost_aware(target, previous, variance, cost, risk)

    def five_night(target, previous, variance, cost, risk, nights, day):
        step = gamma_step(chains[day].loc[selected[day]], spy.at[day, "close"], variance)
        return dynamic_hedge(target, previous, variance, cost, risk, nights, step)

    policies = [("unhedged", "unhedged", None), ("daily-delta", "delta", None),
                ("one-step", "delta", one_step), ("five-night", "delta", five_night)]
    rows, summaries = [], []
    for label, policy, rule in policies:
        ledger = simulate(spy, chains, signals, policy, COST_BPS, RISK_AVERSION,
                          first_entry=spy.index[1], share_rule=rule, entry_dates=included)
        summary = summarize(ledger)
        summary["risk_cost_per_day"] = risk_cost(summary["daily_error"]**2,
                                                 summary["spy_cost"] / summary["intervals"])
        summaries.append(dict(policy=label, **summary))
        for entry, episode in ledger.groupby("episode"):
            cash = terminal_cash(episode, spy)
            net = episode.net.sum()
            if not np.isclose(cash, net, rtol=0, atol=1e-6):
                raise ArithmeticError(f"Unreconciled {label} cash ledger for {entry}")
            rows.append(dict(policy=label, episode=entry, **summarize(episode),
                             terminal_cash=cash, reconciliation_residual=net - cash))
    # Per-episode option spread costs would expose single vendor quote spreads; summary.csv keeps the total.
    episodes = pd.DataFrame(rows).drop(columns="option_cost")
    episodes.to_csv(output / "episodes.csv", index=False, float_format="%.12g")
    pd.DataFrame(summaries).to_csv(output / "summary.csv", index=False, float_format="%.12g")
    print(f"Completed {len(included)}/{len(schedule)} episodes. Largest difference in August "
          f"raw SPY closes across sources: {(spy.close-aligned.close).abs().max():.4f} dollars.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=Path("data/august2019") / ARCHIVE)
    parser.add_argument("--history", type=Path, default=Path("data/spy-panel"))
    parser.add_argument("--output", type=Path, default=Path("work/august2019"))
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    spy, chains = read_august_2019(args.archive, args.download)
    run(spy, chains, read_spy_history(args.history, args.download), args.output)


if __name__ == "__main__":
    main()
