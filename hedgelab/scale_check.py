"""Post-hoc sensitivity to the dollar risk preference on the same 2024 ETF panel."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from .etf_replication import read_etf_market
from .horizon_study import RISK_AVERSION, run_study


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/spy2024"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("work/spy2024-risk-scale.csv"))
    args = parser.parse_args()
    spy, chains = read_etf_market(args.data, args.download)
    rows = []
    with TemporaryDirectory() as temp:
        for multiple in (0.1, 1, 10):
            risk = multiple * RISK_AVERSION
            result = run_study(spy, chains, "2024-03-01", Path(temp) / str(multiple),
                               skip_empty_entries=True, risk_aversion=risk)
            row = result["summary"].copy()
            row["risk_multiplier"] = multiple
            row["risk_aversion_per_usd"] = risk
            rows.append(row)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    pd.concat(rows).to_csv(args.output, index=False, float_format="%.8f")


if __name__ == "__main__":
    main()
