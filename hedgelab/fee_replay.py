"""Reprice already simulated share orders at alternative one-way fees."""
import argparse
from pathlib import Path

import pandas as pd

from .data import unique_index
from .horizon_study import RISK_AVERSION


def crossings(summary):
    records = []
    for sample, group in summary.groupby("sample", sort=False):
        policies = unique_index(group, "policy")
        candidate = policies.loc["five-night"]
        for label, other in policies.drop("five-night").iterrows():
            if candidate.intervals != other.intervals:
                raise ValueError("Fee comparisons require the same interval count")
            risk = RISK_AVERSION * (candidate.daily_error ** 2 - other.daily_error ** 2) / 2
            slope = (candidate.turnover_usd - other.turnover_usd) / (10000 * candidate.intervals)
            threshold = -risk / slope if slope else None
            records.append(dict(sample=sample, reference=label, risk_difference_usd=risk,
                                cost_difference_usd_per_bp=slope,
                                difference_at_one_bp=risk + slope,
                                positive_crossing_bp=threshold if threshold and threshold > 0 else None))
    return pd.DataFrame(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary", type=Path, default=Path("results/benchmarks/summary.csv"))
    parser.add_argument("--output", type=Path, default=Path("work/fee-crossings.csv"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    crossings(pd.read_csv(args.summary)).to_csv(args.output, index=False, float_format="%.10g")


if __name__ == "__main__":
    main()
