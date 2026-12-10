"""Paired episode-deletion and adjacent-block sensitivity for both historical pilots."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .horizon_study import RISK_AVERSION

POLICIES = ("one-step", "final-night", "five-night")
COMPARISONS = ((1, 0), (2, 0), (2, 1))
METRICS = ("error_change_usd", "cost_change_usd_per_day", "score_change_usd_per_day")
DRAWS = 50_000
SEED = 2022


def episode_moments(ledger):
    """Record gross-P&L sums, sums of squares and all six closes' share costs."""
    keys = ["episode", "step", "date", "contract"]
    panel = ledger.pivot(index=keys, columns="policy", values=["gross", "spy_cost"]).sort_index()
    if set(panel.columns.get_level_values("policy")) != set(POLICIES):
        raise ValueError("Expected all three policies")
    if not np.isfinite(panel.to_numpy()).all():
        raise ValueError("Each policy must have a finite observation on every common date and contract")
    episodes = []
    moments = []
    for date, group in panel.groupby(level="episode", sort=True):
        if group.index.get_level_values("step").tolist() != list(range(6)):
            raise ValueError(f"Incomplete six-close episode beginning {date}")
        gross = group["gross"].loc[:, POLICIES].to_numpy()
        costs = group["spy_cost"].loc[:, POLICIES].to_numpy()
        if np.any(gross[0] != 0) or np.any(costs < 0):
            raise ValueError("Expected zero opening gross P&L and nonnegative fees")
        pnl = gross[1:]
        episodes.append(date)
        moments.append([pnl.sum(axis=0), (pnl ** 2).sum(axis=0), costs.sum(axis=0)])
    return episodes, np.asarray(moments)


def statistics(moments, indices):
    """Rows are sample replicates; preserve cross-policy pairing in every draw."""
    totals = moments[indices].sum(axis=1)
    n = 5 * indices.shape[1]
    variance = (totals[:, 1] - totals[:, 0] ** 2 / n) / (n - 1)
    cost = totals[:, 2] / n
    return np.stack([np.sqrt(np.maximum(variance, 0)), cost,
                     0.5 * RISK_AVERSION * variance + cost], axis=-1)


def circular_blocks(count, length, draws, rng):
    starts = rng.integers(0, count, size=(draws, (count + length - 1) // length))
    blocks = (starts[..., None] + np.arange(length)) % count
    return blocks.reshape(draws, -1)[:, :count]


def analyze(ledger, sample):
    episodes, moments = episode_moments(ledger)
    n = len(episodes)
    if n < 5:
        raise ValueError("Need at least five episodes for the four-episode sensitivity")
    order = np.arange(n)
    full = statistics(moments, order[None, :])[0]
    leave_out = np.vstack([order[order != j] for j in order])
    omitted = statistics(moments, leave_out)
    boot, influence = [], []
    for j in order:
        for a, b in COMPARISONS:
            diff = omitted[j, a] - omitted[j, b]
            influence.append(dict(sample=sample, excluded_episode=episodes[j],
                                  candidate=POLICIES[a], reference=POLICIES[b],
                                  **dict(zip(METRICS, diff))))
    for length in (1, 2, 4):
        indices = circular_blocks(n, length, DRAWS, np.random.default_rng(SEED))
        values = statistics(moments, indices)
        for a, b in COMPARISONS:
            lower, upper = np.quantile(values[:, a] - values[:, b], [0.025, 0.975], axis=0)
            for i, metric in enumerate(METRICS):
                boot.append(dict(sample=sample, candidate=POLICIES[a], reference=POLICIES[b],
                                 block_episodes=length, metric=metric, estimate=full[a, i]-full[b, i],
                                 lower95=lower[i], upper95=upper[i]))
    return boot, influence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spx", type=Path, default=Path("work/horizon/horizon-ledger.csv"))
    parser.add_argument("--spy", type=Path, default=Path("work/spy2024/horizon-ledger.csv"))
    parser.add_argument("--output", type=Path, default=Path("work/inference"))
    args = parser.parse_args()
    all_boot, all_influence = [], []
    for sample, path in (("SPX 2022", args.spx), ("SPY 2024", args.spy)):
        boot, influence = analyze(pd.read_csv(path), sample)
        all_boot.extend(boot)
        all_influence.extend(influence)
    args.output.mkdir(parents=True, exist_ok=True)
    for filename, rows in [("blocks", all_boot), ("leave-one-out", all_influence)]:
        pd.DataFrame(rows).to_csv(args.output / f"{filename}.csv", index=False, float_format="%.8f")


if __name__ == "__main__":
    main()
