"""Secondary 2024 SPY-option replication using Dubach's pinned research archive."""
import argparse
from pathlib import Path

import numpy as np
import pandas as pd

from .data import fetch_verified, unique_index

ARCHIVE = (
    "https://raw.githubusercontent.com/anahatsingh-ui/options-dataset-hist/"
    "37f6c456fe1a4775c875673fb8ef907d5cd2fd66/spy"
)
HASHES = {
    "options_2024.parquet": "d9bf7c14b5bfb01cf03bc413773d30eee14026afc377e2daf3d0691a92a0b38d",
    "underlying_prices.parquet": "847e60a441eb10969d87cd4a6da604257b782d9076168f68d5730b84096c79db",
}
OPTION_COLUMNS = [
    "date", "contract_id", "expiration", "symbol", "strike", "bid", "ask",
    "bid_size", "ask_size", "delta", "vega", "implied_volatility",
]


def inputs(directory, download, hashes=None):
    """Verify (and with ``download``, fetch) the named archive files; default ``HASHES``."""
    directory = Path(directory)
    for name, digest in (HASHES if hashes is None else hashes).items():
        fetch_verified(directory / name, f"{ARCHIVE}/{name}", digest, download)


def read_etf_market(directory, download=False):
    """SPY daily bars and SPY put chains for the 252 sessions of 2024; see ``read_year``."""
    directory = Path(directory)
    inputs(directory, download)
    return read_year(directory, 2024, 252)


def read_year(directory, year, session_count, monthly_codes=None):
    """Read verified stock/option files, with calendar-specific monthly expiry codes."""
    stock = pd.read_parquet(directory / "underlying_prices.parquet",
                            columns=["date", "symbol", "close", "dividend_amount", "split_coefficient"],
                            filters=[("date", ">=", f"{year}-01-01"), ("date", "<=", f"{year}-12-31")])
    stock["date"] = pd.to_datetime(stock.date, format="%Y-%m-%d")
    spy = unique_index(stock, "date").sort_index()
    spy = spy.rename(columns={"dividend_amount": "dividend"})
    if (len(spy) != session_count or not spy.symbol.eq("SPY").all() or not spy.split_coefficient.eq(1).all()
            or not np.isfinite(spy[["close", "dividend"]]).all().all()
            or (spy.close <= 0).any() or (spy.dividend < 0).any()):
        raise ValueError(f"Invalid raw {year} SPY price or corporate-action record")

    opt = pd.read_parquet(directory / f"options_{year}.parquet", columns=OPTION_COLUMNS,
                          filters=[("type", "=", "put")])
    opt["date"] = pd.to_datetime(opt.date, format="%Y-%m-%d")
    opt["expiration"] = pd.to_datetime(opt.expiration, format="%Y-%m-%d")
    opt["dte"] = (opt.expiration - opt.date).dt.days
    # All third Fridays relevant to 2024 entries were trading days.
    if monthly_codes is None:
        monthly = (opt.expiration.dt.dayofweek == 4) & opt.expiration.dt.day.between(15, 21)
    else:
        monthly = opt.expiration.isin(monthly_codes)
    keep = (monthly & opt.dte.between(15, 65) & opt.symbol.eq("SPY")
            & opt.contract_id.str.fullmatch(r"SPY\d{6}P\d{8}") & opt.bid.gt(0)
            & opt.ask.ge(opt.bid) & opt.bid_size.ge(1) & opt.ask_size.ge(1))
    frame = opt.loc[keep].copy().rename(columns={"implied_volatility": "iv"})
    frame["underlying_close"] = frame.date.map(spy.close)
    frame["distance"] = (frame.strike / frame.underlying_close - 1).abs()
    frame["mid"] = (frame.bid + frame.ask) / 2
    # Source Greek is per 1 percentage point of volatility; the model expects per 1.0.
    frame["vega"] *= 100
    frame["valid"] = (np.isfinite(frame[["iv", "delta", "vega"]]).all(axis=1)
                      & frame.iv.gt(0) & frame.delta.between(-1, 0) & frame.vega.ge(0))
    if not np.isfinite(frame[["mid", "underlying_close", "strike"]]).all().all():
        raise ValueError("Invalid SPY option marks or underlying price")
    chains = {day: unique_index(quotes, "contract_id").sort_index()
              for day, quotes in frame.groupby("date", sort=True)}
    if list(chains) != list(spy.index):
        raise ValueError("SPY underlying and option sessions disagree")
    return spy, chains


def main():
    from .horizon_study import run_study
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/spy2024"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("work/spy2024"))
    args = parser.parse_args()
    spy, chains = read_etf_market(args.data, args.download)
    run_study(spy, chains, "2024-03-01", args.output, skip_empty_entries=True)


if __name__ == "__main__":
    main()
