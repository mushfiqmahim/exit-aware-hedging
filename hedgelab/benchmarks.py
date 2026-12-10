"""Compare horizon-aware policies to simple hedges with the same target and clock."""
import argparse
import math
from pathlib import Path

import pandas as pd

from .backtest import simulate, summarize
from .data import read_market
from .etf_replication import read_etf_market
from .horizon import dynamic_hedge, final_night
from .horizon_study import COST_BPS, RISK_AVERSION, paired_metrics, risk_cost, target_step_history
from .model import cost_aware, eligible, estimate_signals, gamma_shares, select_put


def full_entry(target, previous, variance, cost, risk, nights, date):
    """Trade the full rounded target at entry, then follow the one-step optimizer."""
    if nights == 5:
        return round(target)
    return cost_aware(target, previous, variance, cost, risk)


def ww_half_width(gamma, cost, risk_aversion):
    """Whalley-Wilmott (1997) asymptotic no-trade half-width in shares.

    H = (3 kappa S Gamma^2 / (2 gamma_CARA))^(1/3); kappa*S is the one-way dollar
    cost per share (``cost``) and the CARA coefficient equals the score's lambda.
    """
    return (1.5 * cost * gamma ** 2 / risk_aversion) ** (1 / 3)


def band_move(target, previous, half):
    """Hold inside [target-half, target+half]; otherwise trade to the nearer edge."""
    if abs(previous - target) <= half:
        return previous
    return math.floor(target + half) if previous > target else math.ceil(target - half)


def gamma_by_decision(spy, chains, entries):
    """Held contract's share gamma on every non-exit decision date."""
    calendar, out = spy.index, {}
    for entry in entries:
        i = calendar.get_loc(entry)
        contract = select_put(chains[calendar[i - 1]])
        for k in range(5):
            day = calendar[i + k - 1]
            out[day] = gamma_shares(chains[day].loc[contract], spy.at[day, "close"])
    return out


def compare(spy, chains, first_entry, *, entry_dates=None, risk_aversion=RISK_AVERSION):
    """Run seven hedging policies on the same contracts and sessions.

    Entries follow the six-close grid from ``first_entry``, skipping dates with
    no eligible put at the prior close; ``entry_dates`` restricts them further.
    Returns ``(summary, paired)``: one ``summarize`` row per policy plus its
    risk-and-cost score and position sizes, and paired-bootstrap differences of
    ``five-night`` against every other policy.
    """
    signals = estimate_signals(spy, chains)
    steps = target_step_history(spy, chains, signals)
    start = spy.index.get_loc(pd.Timestamp(first_entry))
    entries = [spy.index[i] for i in range(start, len(spy) - 5, 6)
               if not eligible(chains[spy.index[i - 1]]).empty]

    if entry_dates is not None:
        selected = pd.DatetimeIndex(entry_dates)
        if selected.empty or selected.has_duplicates or not selected.isin(entries).all():
            raise ValueError("Restricted dates must be a nonempty subset of eligible entries")
        entries = selected

    gammas = gamma_by_decision(spy, chains, entries)

    def whalley_wilmott(target, previous, variance, cost, risk, nights, date):
        return band_move(target, previous, ww_half_width(gammas[date], cost, risk))

    def last_night(target, previous, variance, cost, risk, nights, date):
        rule = final_night if nights == 1 else cost_aware
        return rule(target, previous, variance, cost, risk)

    def five_nights(target, previous, variance, cost, risk, nights, date):
        return dynamic_hedge(target, previous, variance, cost, risk, nights, steps.at[date])

    def matched_entry(target, previous, variance, cost, risk, nights, date):
        if nights == 5:
            return five_nights(target, previous, variance, cost, risk, nights, date)
        return cost_aware(target, previous, variance, cost, risk)

    # Standard engine policies already implement full daily statistical hedging and one-step.
    policies = [("one-step", "cost-aware", None), ("daily-full", "statistical", None),
                ("daily-delta", "delta", None), ("final-night", "custom", last_night),
                ("full-entry-then-one-step", "custom", full_entry),
                ("matched-entry-then-one-step", "custom", matched_entry),
                ("whalley-wilmott", "custom", whalley_wilmott),
                ("five-night", "custom", five_nights)]
    ledgers = {}
    rows = []
    for label, policy, rule in policies:
        ledger = simulate(spy, chains, signals, policy, COST_BPS, risk_aversion,
                          first_entry=first_entry, entry_dates=entries, share_rule=rule)
        ledgers[label] = ledger
        row = summarize(ledger)
        row["risk_cost_per_day"] = risk_cost(row["daily_error"] ** 2,
                                             row["spy_cost"] / row["intervals"], risk_aversion)
        active = ledger.loc[ledger.step < 5]
        row["median_entry_shares"] = ledger.loc[ledger.step == 0, "shares_after"].median()
        row["mean_abs_held_shares"] = active.shares_after.abs().mean()
        rows.append(dict(policy=label, **row))

    reference = ledgers["five-night"]
    paired = []
    keys = ["date", "episode", "step", "contract"]
    for label, ledger in ledgers.items():
        if label == "five-night":
            continue
        if not ledger[keys].equals(reference[keys]):
            raise ValueError("Benchmark contracts or sessions differ")
        if label == "matched-entry-then-one-step":
            entry = ledger.step == 0
            if not ledger.loc[entry, "shares_after"].equals(reference.loc[entry, "shares_after"]):
                raise ValueError("Mismatched entry inventory in entry ablation")
        table = paired_metrics(reference, ledger, risk_aversion)
        paired.append(table.assign(candidate="five-night", reference=label))
    return pd.DataFrame(rows), pd.concat(paired, ignore_index=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spx-data", type=Path, default=Path("data"))
    parser.add_argument("--etf-data", type=Path, default=Path("data/spy2024"))
    parser.add_argument("--output", type=Path, default=Path("work/benchmarks"))
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    summaries, paired = [], []
    for name, loader, directory, start in [("SPX-2022", read_market, args.spx_data, "2022-09-01"),
                                           ("SPY-2024", read_etf_market, args.etf_data, "2024-03-01")]:
        spy, chains = loader(directory, args.download)
        summary, diffs = compare(spy, chains, start)
        summaries.append(summary.assign(sample=name))
        paired.append(diffs.assign(sample=name))
    pd.concat(summaries).to_csv(args.output / "summary.csv", index=False, float_format="%.12g")
    pd.concat(paired).to_csv(args.output / "paired.csv", index=False, float_format="%.12g")


if __name__ == "__main__":
    main()
