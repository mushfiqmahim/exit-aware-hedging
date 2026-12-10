"""Compare one-step and liquidation-aware policies on identical option inventory."""
import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from .backtest import intervals, simulate, summarize
from .data import read_market
from .horizon import continuation_check, dynamic_hedge, final_night
from .model import NEAR_MONEY, cost_aware, eligible, estimate_signals, share_targets


RISK_AVERSION = 0.0001
COST_BPS = 1.0


def target_step_history(spy, chains, signals):
    """Rolling RMS of daily median absolute, contract-matched target changes."""
    history = {}
    prior = None
    for date, chain in chains.items():
        _, today = share_targets(chain, spy.at[date, "close"], signals.at[date, "beta"])
        today = today.where(chain.valid)
        if prior is not None:
            changes = (today.reindex(prior.index) - prior).dropna()
            history[date] = changes.abs().median() if len(changes) else np.nan
        pool = eligible(chain)
        prior = today.loc[pool.index[pool.distance <= NEAR_MONEY]]
    moves = pd.Series(history, dtype=float).reindex(spy.index)
    return np.sqrt(moves.pow(2).rolling(20, min_periods=10).mean())


def risk_cost(daily_variance, cost_per_interval, risk_aversion=RISK_AVERSION):
    """Realized dollars per day for risk and total SPY trading cost."""
    return 0.5 * risk_aversion * daily_variance + cost_per_interval


def paired_metrics(candidate, reference, risk_aversion=RISK_AVERSION):
    """Pair complete episodes to preserve the dependence of their five nights."""
    def panels(ledger):
        gross = intervals(ledger).pivot(index="episode", columns="step", values="gross")
        cost = ledger.groupby("episode").spy_cost.sum().reindex(gross.index)
        return gross, cost

    left, left_cost = panels(candidate)
    right, right_cost = panels(reference)
    if (not left.index.equals(right.index) or not left.columns.equals(right.columns)
            or left.shape[1] != 5 or left.isna().any().any() or right.isna().any().any()):
        raise ValueError("Expected identical complete five-night episodes")
    count = len(left)
    resamples = np.random.default_rng(2022).integers(count, size=(5000, count))
    draws = np.vstack((np.arange(count), resamples))

    def statistics(frame, costs):
        pnl = frame.to_numpy()[draws].reshape(len(draws), -1)
        variance = pnl.var(axis=1, ddof=1)
        cost = costs.to_numpy()[draws].sum(axis=1) / pnl.shape[1]
        return np.column_stack((np.sqrt(variance), cost, risk_cost(variance, cost, risk_aversion)))

    diffs = statistics(left, left_cost) - statistics(right, right_cost)
    lo, hi = np.quantile(diffs[1:], [0.025, 0.975], axis=0)
    return pd.DataFrame({"metric": ["daily_error_usd", "spy_cost_per_day_usd",
                                   "risk_cost_per_day_usd"], "difference": diffs[0],
                         "lower95": lo, "upper95": hi})


def trade_directions(ledger):
    """Separate opening/closing the book from interim trades on existing inventory."""
    rows = []
    for step, group in ledger.groupby("step"):
        before, after = group.shares_before, group.shares_after
        # Closing and opening components also sum correctly across a sign change.
        overlap = np.minimum(before.abs(), after.abs()).where(before * after > 0, 0)
        toward = before.abs() - overlap
        away = after.abs() - overlap
        rows.append(dict(nights_left=5 - step, decisions=len(group),
                         phase={0: "entry", 5: "exit"}.get(step, "rebalance"),
                         holds=int(((toward == 0) & (away == 0)).sum()),
                         toward_zero=int(((toward > 0) & (away == 0)).sum()),
                         away_from_zero=int(((away > 0) & (toward == 0)).sum()),
                         crosses_zero=int(((toward > 0) & (away > 0)).sum()),
                         shares_toward_zero=int(toward.sum()),
                         shares_away_from_zero=int(away.sum()),
                         spy_cost_usd=group.spy_cost.sum()))
    return pd.DataFrame(rows)


def decisions_by_horizon(candidate, reference):
    """Compare actual post-trade positions, retaining the final forced close separately."""
    keys = ["episode", "date", "step", "contract"]
    holdings = candidate[keys + ["shares_after"]].merge(
        reference[keys + ["shares_after"]], on=keys, suffixes=("_left", "_right"),
        how="outer", validate="one_to_one")
    if holdings.isna().any().any():
        raise ValueError("Both policies must trade the same dated contracts")
    move = holdings.shares_after_left - holdings.shares_after_right
    return (holdings.assign(nights_left=5 - holdings.step, changed=move.ne(0),
                            share_difference=move, abs_difference=move.abs())
            .groupby("nights_left", sort=False)
            .agg(decisions=("changed", "size"), different_positions=("changed", "sum"),
                 mean_share_difference=("share_difference", "mean"),
                 max_abs_share_difference=("abs_difference", "max")).reset_index())


def continuation_diagnostics(ledger, signals, spy, risk_aversion):
    """Check the one-step optimum on the five-night policy's observed states."""
    rows = []
    for event in ledger.loc[ledger.step < 4].itertuples():
        nights = 5 - event.step
        check = continuation_check(
            event.target, event.shares_before, signals.at[event.decision, "variance"],
            spy.at[event.decision, "close"] * COST_BPS / 10000,
            risk_aversion, nights, event.target_step)
        rows.append(dict(nights_left=nights, same_action=event.shares_after == check["candidate"],
                         **check))
    return (pd.DataFrame(rows).groupby("nights_left", sort=False)
            .agg(decisions=("candidate", "size"), same_action=("same_action", "sum"),
                 shock_certificate=("shock_certificate", "sum"), flat=("flat", "sum"),
                 strict_optimum=("strict_optimum", "sum"),
                 largest_neighbor_change_usd=("max_continuation_change", "max"),
                 smallest_neighbor_margin_usd=("min_total_margin", "min"),
                 largest_roundoff_tolerance_usd=("roundoff_tolerance", "max"))
            .reset_index())


def penultimate_example(ledgers):
    """Report the first episode where the two policies choose different last-night trades."""
    original, aware = ledgers["one-step"], ledgers["final-night"]
    events = original.loc[(original.step == 4) & (original.trade != aware.trade)]
    if events.empty:
        return pd.DataFrame()
    event = events.iloc[0]
    rows = []
    for policy, ledger in ledgers.items():
        episode = ledger.loc[ledger.episode == event.episode].set_index("step")
        last, exit_row = episode.loc[4], episode.loc[5]
        cost = last.spy_cost + exit_row.spy_cost
        rows.append(dict(policy=policy, episode=event.episode, decision=last.decision,
                         rebalance_date=last.date, exit_date=exit_row.date,
                         contract=last.contract, previous_shares=last.shares_before,
                         target=last.target, trade=last.trade, held=last.shares_after,
                         final_interval_gross=exit_row.gross, two_trade_spy_cost=cost,
                         pnl_after_rebalance_and_exit_costs=exit_row.gross - cost - exit_row.option_cost))
    return pd.DataFrame(rows)


def decision_chart(output):
    """Plot the next-close order against the desired position for 1, 2 and 5 nights left."""
    previous, variance, cost, jump = -500, 16, 0.04, 40
    targets = np.arange(-620, -379, 2)
    one_step = np.array([cost_aware(t, previous, variance, cost, RISK_AVERSION)
                         for t in targets]) - previous
    fig, axes = plt.subplots(1, 2, figsize=(10.6, 4.6), layout="constrained")
    color = {1: "#9a4616", 2: "#247366", 5: "#364a8c"}
    style = {1: "-", 2: "--", 5: ":"}
    axes[0].plot(targets, one_step, color="#777777", label="One-step", lw=1.8)
    for nights in [1, 2, 5]:
        trades = np.array([dynamic_hedge(t, previous, variance, cost, RISK_AVERSION, nights, jump)
                           for t in targets]) - previous
        for ax, values in zip(axes, (trades, trades - one_step)):
            ax.plot(targets, values, linestyle=style[nights], color=color[nights],
                    linewidth=2, label=f"{nights} " + ("night" if nights == 1 else "nights"))
    for ax in axes:
        ax.axvline(previous, color="#777777", lw=0.8, alpha=0.65)
        ax.axhline(0, color="#777777", lw=0.8, alpha=0.65)
        ax.spines[["top", "right"]].set_visible(False)
        ax.set_xlabel("Desired SPY position (shares)")
        ax.grid(axis="y", alpha=0.18)
    axes[0].set_ylabel("Shares to buy (+) or sell (−)")
    axes[0].set_title("Order for the next close")
    axes[0].legend(frameon=False)
    axes[1].set_ylabel("Additional shares bought vs. one-step")
    axes[1].set_title("Effect of the scheduled exit")
    fig.suptitle("Starting short 500 shares", fontsize=16)
    fig.savefig(output / "horizon-decisions.png", dpi=160)
    plt.close(fig)


def run_study(spy, chains, first_entry, output, *, skip_empty_entries=False,
              risk_aversion=RISK_AVERSION):
    """Run on a chronological market panel. Write raw ledgers only to the local output."""
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    if not spy.index.is_unique or not spy.index.is_monotonic_increasing or list(chains) != list(spy.index):
        raise ValueError("Expected unique aligned ascending market sessions")
    start = spy.index.get_loc(pd.Timestamp(first_entry))
    if start < 1 or start + 5 >= len(spy):
        raise ValueError("Need a prior decision close and six test sessions")
    schedule = []
    for idx in range(start, len(spy) - 5, 6):
        decision = spy.index[idx - 1]
        count = len(eligible(chains[decision]))
        schedule.append(dict(entry=spy.index[idx], decision=decision,
                             eligible_contracts=count, included=bool(count)))
    schedule = pd.DataFrame(schedule)
    if not skip_empty_entries and not schedule.included.all():
        raise ValueError("No eligible put on at least one scheduled signal date")
    entries = schedule.loc[schedule.included, "entry"]
    signals = estimate_signals(spy, chains)
    step_size = target_step_history(spy, chains, signals)

    def last_only(target, previous, variance, cost, risk, nights, date):
        rule = final_night if nights == 1 else cost_aware
        return rule(target, previous, variance, cost, risk)

    def dynamic(target, previous, variance, cost, risk, nights, date):
        jump = step_size.at[date]
        if not np.isfinite(jump):
            raise ValueError(f"Insufficient target-change history as of {date}")
        return dynamic_hedge(target, previous, variance, cost, risk, nights, jump)

    rules = {"one-step": None, "final-night": last_only, "five-night": dynamic}
    ledgers = {}
    stats, directions, paired, differences = [], [], [], []
    for policy, rule in rules.items():
        ledger = simulate(spy, chains, signals, policy if rule else "cost-aware",
                          COST_BPS, risk_aversion, first_entry=first_entry, share_rule=rule,
                          entry_dates=entries)
        ledger["policy"] = policy
        ledger["target_step"] = ledger.decision.map(step_size)
        ledgers[policy] = ledger
        row = summarize(ledger)
        row["spy_cost_per_day"] = row["spy_cost"] / row["intervals"]
        row["risk_cost_per_day"] = risk_cost(row["daily_error"] ** 2, row["spy_cost_per_day"],
                                           risk_aversion)
        stats.append(dict(policy=policy, **row))
        directions.append(trade_directions(ledger).assign(policy=policy))

    for candidate, reference in (("final-night", "one-step"), ("five-night", "one-step"),
                                 ("five-night", "final-night")):
        differences.append(decisions_by_horizon(ledgers[candidate], ledgers[reference])
                           .assign(candidate=candidate, reference=reference))
        paired.append(paired_metrics(ledgers[candidate], ledgers[reference], risk_aversion)
                      .assign(candidate=candidate, reference=reference))
    reports = {"summary": pd.DataFrame(stats), "direction": pd.concat(directions),
               "paired": pd.concat(paired), "example": penultimate_example(ledgers),
               "decisions": pd.concat(differences), "schedule": schedule,
               "continuation": continuation_diagnostics(ledgers["five-night"], signals, spy, risk_aversion),
               "ledger": pd.concat(ledgers.values())}
    for name, frame in reports.items():
        frame.to_csv(output / f"horizon-{name}.csv", index=False, float_format="%.12g")
    decision_chart(output)
    return reports


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("work/horizon"))
    args = parser.parse_args()
    spy, chains = read_market(args.data, args.download)
    reports = run_study(spy, chains, "2022-09-01", args.output)
    print(reports["summary"].to_string(index=False, float_format=lambda n: f"{n:,.3f}"))


if __name__ == "__main__":
    main()
