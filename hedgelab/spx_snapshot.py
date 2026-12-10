"""One-session demonstration of quoted SPX and SPY crossing costs at 15:45 ET."""

import argparse
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from .data import fetch_verified
from .model import select_put

URL = "https://datashop.cboe.com/download/sample/217"
SHA256 = "981be1aafe6970e798d5be42f049e6c5b6e507f01cb1509ab513e9bc2e08da24"
MEMBER = "UnderlyingOptionsEODCalcs_2023-08-25_cgi_or_historical.csv"
SESSION = "2023-08-25"
COLUMNS = [
    "quote_date", "underlying_symbol", "root", "expiration", "strike", "option_type",
    "bid_1545", "ask_1545", "bid_size_1545", "ask_size_1545", "underlying_bid_1545",
    "underlying_ask_1545", "active_underlying_price_1545", "implied_volatility_1545",
    "delta_1545", "vega_1545",
]


def read_sample(path, download=False):
    path = fetch_verified(path, URL, SHA256, download,
                          headers={"User-Agent": "exit-aware-hedging research sample reader"})
    with ZipFile(path) as z, z.open(MEMBER) as csv:
        return pd.read_csv(csv, usecols=COLUMNS)


def snapshot_costs(frame):
    if frame.empty or not frame.quote_date.eq(SESSION).all():
        raise ValueError("Expected a single 2023-08-25 snapshot")

    # SPY option rows repeat the cash ETF quote. Require agreement across all rows.
    etf = frame.loc[(frame.underlying_symbol == "SPY") & (frame.root == "SPY")]
    quotes = etf[["underlying_bid_1545", "underlying_ask_1545"]].drop_duplicates()
    if len(quotes) != 1:
        raise ValueError("Missing or inconsistent underlying SPY quote at 15:45")
    bid, ask = quotes.iloc[0]
    if not (np.isfinite([bid, ask]).all() and 0 < bid <= ask):
        raise ValueError("Invalid underlying SPY quote")
    etf_mid = (bid + ask) / 2
    etf_half_spread = (ask - bid) / 2

    puts = frame.loc[(frame.underlying_symbol == "^SPX") & (frame.root == "SPX")
                     & (frame.option_type == "P")].copy()
    if puts.duplicated(["expiration", "strike"]).any():
        raise ValueError("Expected unique standard SPX put contracts")
    puts["dte"] = (pd.to_datetime(puts.expiration) - pd.Timestamp(SESSION)).dt.days
    puts = puts.loc[puts.dte.between(30, 60)].copy()
    count_before = len(puts)
    spot = puts.active_underlying_price_1545.drop_duplicates()
    if len(spot) != 1 or not np.isfinite(spot.iloc[0]) or spot.iloc[0] <= 0:
        raise ValueError("Missing or inconsistent 15:45 active SPX price")
    numeric = ["strike", "bid_1545", "ask_1545", "bid_size_1545", "ask_size_1545",
               "delta_1545", "vega_1545", "implied_volatility_1545"]
    usable = (np.isfinite(puts[numeric]).all(axis=1) & puts.strike.gt(0)
              & puts.bid_1545.gt(0) & puts.ask_1545.ge(puts.bid_1545)
              & puts.bid_size_1545.ge(1) & puts.ask_size_1545.ge(1)
              & puts.delta_1545.between(-1, 0) & puts.vega_1545.ge(0)
              & puts.implied_volatility_1545.gt(0))
    puts = puts.loc[usable].copy()
    puts["valid"] = True
    puts["distance"] = (puts.strike / spot.iloc[0] - 1).abs()
    # Short one put at its bid and short |delta| * 100 * index-to-ETF ratio shares.
    # Input delta is used solely for a same-snapshot sizing illustration.
    puts["hedge_shares"] = (100 * puts.delta_1545 * spot.iloc[0] / etf_mid).round().abs()
    puts["option_cost"] = 50 * (puts.ask_1545 - puts.bid_1545)
    puts["option_cost_bps"] = 10000 * (puts.ask_1545 - puts.bid_1545) / (puts.ask_1545 + puts.bid_1545)
    puts["etf_cost"] = puts.hedge_shares * etf_half_spread
    puts["combined_cost"] = puts.option_cost + puts.etf_cost
    puts["proxy_cost"] = puts.hedge_shares * etf_mid / 10000

    records = []
    selected = select_put(puts)
    groups = [("all_30_60d", puts), ("within_3pct", puts.loc[puts.distance <= 0.03]),
              ("selection_rule", puts.loc[[selected]])]
    for group, subset in groups:
        records.append(dict(
            session=SESSION, snapshot_et="15:45", group=group,
            source_spy_rows=len(etf), unique_spy_snapshots=1,
            spx_puts_before_price_and_size_screen=count_before,
            contracts=len(subset), expirations=subset.expiration.nunique(),
            spy_one_way_half_spread_bps=10000 * etf_half_spread / etf_mid,
            median_spy_shares=subset.hedge_shares.median(),
            median_spx_one_way_usd=subset.option_cost.median(),
            median_spx_one_way_premium_bps=subset.option_cost_bps.median(),
            median_spy_one_way_usd=subset.etf_cost.median(),
            median_joint_one_way_usd=subset.combined_cost.median(),
            median_spy_one_bp_proxy_usd=subset.proxy_cost.median(),
        ))
    return pd.DataFrame(records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=Path("data/cboe_option_eod_sample_217.zip"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("work/spx-snapshot.csv"))
    args = parser.parse_args()
    results = snapshot_costs(read_sample(args.archive, args.download))
    args.output.parent.mkdir(exist_ok=True, parents=True)
    results.to_csv(args.output, index=False, float_format="%.6f")
    print(results.to_string(index=False))


if __name__ == "__main__":
    main()
