"""Compare anonymously labeled stock bars with an explicitly labeled SPY call-put price proxy."""
import argparse
from pathlib import Path

import pandas as pd

from .data import unique_index
from .theta_sample import source_files


DATE = "2025-08-19"
STRIKE = 640.0


def parity_profile(stock, options):
    """Compare last trades in the same minute, using only bars with positive trading volume."""
    opening, closing = f"{DATE}T09:30:00", f"{DATE}T16:00:00"
    stock = stock.loc[stock.timestamp.ge(opening) & stock.timestamp.lt(closing) & stock.volume.gt(0)]
    stock_close = unique_index(stock, "timestamp").close.rename("stock")
    selected = options.loc[
        options.symbol.eq("SPY") & options.expiration.eq(DATE) & options.strike.eq(STRIKE)
        & options.right.isin(["CALL", "PUT"]) & options.volume.gt(0)
    ]
    sides = selected.pivot(index="timestamp", columns="right", values="close").reindex(columns=["CALL", "PUT"])
    matched = sides.join(stock_close, how="inner").dropna()
    if matched.empty or not matched.gt(0).all().all():
        raise ValueError("Expected positive stock, call and put closes in matched minutes")
    gap = (STRIKE + matched.CALL - matched.PUT - matched.stock).abs()
    return pd.DataFrame([dict(date=DATE, strike=STRIKE, stock_minutes=len(stock_close),
                              matched_minutes=len(matched), median_abs_gap_usd=gap.median(),
                              p95_abs_gap_usd=gap.quantile(0.95), max_abs_gap_usd=gap.max())])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("data/theta-sample"))
    parser.add_argument("--archive", type=Path, help="Local original sample_data.zip")
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--out", type=Path, default=Path("work/public-tick/spy-identity.csv"))
    args = parser.parse_args()
    files = source_files(args.cache, args.archive, args.download, keys=("stock_ohlc", "spy_0dte_ohlc"))
    summary = parity_profile(pd.read_csv(files["stock_ohlc"]), pd.read_csv(files["spy_0dte_ohlc"]))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    summary.to_csv(args.out, index=False, float_format="%.6f")


if __name__ == "__main__":
    main()
