"""Across-year tests of the nine-year SPY panel, computed from committed results only.

Each comparator's nine annual score differences (five-night minus comparator,
dollars per held interval) are tested with a paired t-test (8 degrees of
freedom), an exact two-sided sign test and an exact Wilcoxon signed-rank
test. Holm's step-down adjustment is applied to the t-test p-values across
all seven comparators. All of these tests were chosen after the panel was
scored; the written plan asked only for year counts, the range and
leave-one-year-out means. The script also
lists, for each year five-night scored worse than one-step, how many shares
one-step traded and how the unhedged book scored.

Outside the Holm family it also tests one-step against daily delta, reports
each policy's equal-year mean score (with the unhedged book for scale), and
converts the score differences into dollars per year of holding one contract
next to that year's option spread cost.

    python tools/across_year_tests.py

reads results/spy-panel/annual.csv, unhedged.csv and contrasts.csv and writes
across-year-tests.csv, other-tests.csv, mean-scores.csv, annual-dollars.csv
and one-step-loss-years.csv in the same folder.
"""
from math import atan, comb, cos, sin, sqrt
from pathlib import Path
import sys

import pandas as pd

PANEL = Path(__file__).resolve().parents[1] / "results" / "spy-panel"
COMPARATORS = ["one-step", "final-night", "daily-delta", "daily-full",
               "full-entry-then-one-step", "matched-entry-then-one-step",
               "whalley-wilmott"]


def t_two_sided(t, df):
    """Two-sided Student-t p-value. Closed form for an even number of degrees of freedom."""
    if df % 2:
        raise ValueError("Closed form implemented for even degrees of freedom only")
    theta = atan(abs(t) / sqrt(df))
    term, total = 1.0, 1.0
    for k in range(1, df // 2):
        term *= (2 * k - 1) / (2 * k) * cos(theta) ** 2
        total += term
    return 1 - sin(theta) * total


def sign_test(wins, n):
    """Exact two-sided sign test with p = 1/2."""
    tail = sum(comb(n, k) for k in range(min(wins, n - wins) + 1)) / 2 ** n
    return min(1.0, 2 * tail)


def signed_rank(diff):
    """Exact two-sided Wilcoxon signed-rank p-value (no zero or tied absolute differences)."""
    ranks = diff.abs().rank()
    if (diff == 0).any() or ranks.duplicated().any():
        raise ValueError("Exact signed-rank test implemented without zeros or ties")
    n, positive = len(diff), int(ranks[diff > 0].sum())
    counts = [1] + [0] * (n * (n + 1) // 2)
    for r in range(1, n + 1):
        for total in range(len(counts) - 1, r - 1, -1):
            counts[total] += counts[total - r]
    lower, upper = sum(counts[:positive + 1]), sum(counts[positive:])
    return min(1.0, 2 * min(lower, upper) / 2 ** n)


def holm(pvalues):
    order = sorted(range(len(pvalues)), key=lambda i: pvalues[i])
    adjusted, running = [0.0] * len(pvalues), 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (len(pvalues) - rank) * pvalues[i]))
        adjusted[i] = running
    return adjusted


def paired(score, candidate, reference):
    """Year count, mean difference, paired t-test and sign test for candidate minus reference."""
    diff = score[candidate] - score[reference]
    n, mean, sd = len(diff), diff.mean(), diff.std(ddof=1)
    t = mean / (sd / sqrt(n))
    wins = int((diff < 0).sum())
    return dict(reference=reference, years=n, lower_years=wins, mean_difference=mean,
                t_statistic=t, t_p_value=t_two_sided(t, n - 1),
                sign_test_p_value=sign_test(wins, n), signed_rank_p_value=signed_rank(diff),
                candidate_mean_score=score[candidate].mean(),
                reference_mean_score=score[reference].mean())


def tests(annual):
    score = annual.pivot(index="year", columns="policy", values="risk_cost_per_day")
    frame = pd.DataFrame([paired(score, "five-night", reference) for reference in COMPARATORS])
    frame.insert(6, "holm_t_p_value", holm(frame.t_p_value.tolist()))
    return frame


def other_tests(annual):
    """Comparisons outside the Holm family: does one-step alone beat daily delta?"""
    score = annual.pivot(index="year", columns="policy", values="risk_cost_per_day")
    row = paired(score, "one-step", "daily-delta")
    return pd.DataFrame([dict(candidate="one-step", **row)])


def mean_scores(annual, unhedged):
    """Equal-year mean score of every policy and of the unhedged book."""
    score = annual.pivot(index="year", columns="policy", values="risk_cost_per_day")
    bare = unhedged.loc[unhedged["sample"].eq("panel")].groupby("year").unhedged_score.first()
    means = score.mean().to_dict() | {"unhedged": bare.loc[score.index].mean()}
    return pd.DataFrame(dict(policy=list(means), mean_score=list(means.values())))


def annual_dollars(annual):
    """Score differences in dollars per year of holding one contract, beside the option spread cost."""
    frame = annual.set_index(["year", "policy"])
    five = frame.xs("five-night", level="policy")
    table = pd.DataFrame(dict(
        intervals=five.intervals, option_spread_usd=five.option_cost,
        five_night_minus_daily_delta_usd=(five.risk_cost_per_day - frame.xs(
            "daily-delta", level="policy").risk_cost_per_day) * five.intervals,
        five_night_minus_one_step_usd=(five.risk_cost_per_day - frame.xs(
            "one-step", level="policy").risk_cost_per_day) * five.intervals))
    table.index = table.index.astype(str)
    table.loc["mean"] = table.mean()
    return table


def loss_years(annual, unhedged):
    score = annual.pivot(index="year", columns="policy", values="risk_cost_per_day")
    shares = annual.pivot(index="year", columns="policy", values="shares_traded")
    bare = unhedged.loc[unhedged["sample"].eq("panel")].groupby("year").unhedged_score.first()
    hedges = score[["five-night", "one-step", "daily-delta", "daily-full"]]
    worse = score.index[score["five-night"] > score["one-step"]]
    return pd.DataFrame(dict(
        one_step_shares_traded=shares.loc[worse, "one-step"],
        five_night_minus_one_step=(score["five-night"] - score["one-step"]).loc[worse],
        unhedged_score=bare.loc[worse], best_hedge_score=hedges.loc[worse].min(axis=1),
        unhedged_at_least_as_good=bare.loc[worse] <= hedges.loc[worse].min(axis=1) + 1e-12))


def main():
    annual = pd.read_csv(PANEL / "annual.csv")
    unhedged = pd.read_csv(PANEL / "unhedged.csv")
    if sorted(annual.year.unique()) != [2010, 2011, 2012, 2013, 2014, 2015, 2016, 2022, 2023]:
        sys.exit("Unexpected panel years")
    result = tests(annual)
    contrasts = pd.read_csv(PANEL / "contrasts.csv").set_index("reference")
    check = result.set_index("reference")
    if not (check.lower_years.eq(contrasts.improved_years.loc[check.index]).all()
            and (check.mean_difference - contrasts.mean_difference.loc[check.index]).abs().max() < 1e-9):
        sys.exit("Recomputed differences disagree with contrasts.csv")
    result.to_csv(PANEL / "across-year-tests.csv", index=False, float_format="%.6g")
    print(result.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    others = other_tests(annual)
    others.to_csv(PANEL / "other-tests.csv", index=False, float_format="%.6g")
    means = mean_scores(annual, unhedged)
    means.to_csv(PANEL / "mean-scores.csv", index=False, float_format="%.6g")
    dollars = annual_dollars(annual)
    dollars.to_csv(PANEL / "annual-dollars.csv", float_format="%.6g")
    print()
    print(others.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    print()
    print(means.to_string(index=False, float_format=lambda v: f"{v:.4f}"))
    print()
    print(dollars.to_string(float_format=lambda v: f"{v:.2f}"))
    losses = loss_years(annual, unhedged)
    losses.to_csv(PANEL / "one-step-loss-years.csv", float_format="%.6g")
    print()
    print(losses.to_string(float_format=lambda v: f"{v:.6f}"))


if __name__ == "__main__":
    main()
