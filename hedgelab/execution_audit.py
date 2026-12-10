"""Reconstruct cash directly from fills and stress end-of-day option marks."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import pandas as pd

from .data import read_market
from .etf_replication import read_etf_market
from .horizon_study import COST_BPS, RISK_AVERSION, run_study


def audit_panel(spy, chains, ledger):
    """Reconcile every cash-flow row and keep positions fixed for all mark conventions."""
    rows = []
    for (policy, episode), group in ledger.groupby(["policy", "episode"], sort=True):
        group = group.sort_values("step")
        start = spy.index.get_loc(episode)
        dates = pd.DatetimeIndex(group.date)
        if not (list(dates) == list(spy.index[start:start + 6])
                and list(group.decision) == list(spy.index[start - 1:start + 5])
                and group.contract.nunique() == 1 and group.step.tolist() == list(range(6))):
            raise ValueError("Contract, decision or execution calendar changed within an episode")
        contract = group.contract.iloc[0]
        quotes = pd.DataFrame([chains[date].loc[contract] for date in dates])
        close = spy.loc[dates, "close"].to_numpy()
        dividend = spy.loc[dates, "dividend"].to_numpy()
        shares = group.shares_after.to_numpy()
        previous = np.r_[0, shares[:-1]]
        trades = shares - previous
        if shares[-1] != 0 or not np.array_equal(group.trade, trades):
            raise ValueError("Hedge did not reconcile from a flat entry to a flat exit")
        np.testing.assert_array_equal(group.shares_before, previous)

        # A separate balance sheet buys/sells actual share quantities at raw closes.
        # The option marks below affect intraperiod reporting, never these cash flows.
        commissions = abs(trades) * close * COST_BPS / 10000
        changes = -trades * close + previous * dividend - commissions
        changes[0] += 100 * quotes.bid.iloc[0]
        changes[-1] -= 100 * quotes.ask.iloc[-1]
        cash = np.cumsum(changes)
        bid, ask = quotes.bid.to_numpy(), quotes.ask.to_numpy()
        for convention, mark in [("bid", bid), ("mid", (bid + ask) / 2), ("ask", ask)]:
            liability = 100 * mark.copy()
            liability[-1] = 0
            wealth = cash + shares * close - liability
            daily_net = np.diff(wealth, prepend=0.0)
            gross = previous[1:] * (np.diff(close) + dividend[1:]) - 100 * np.diff(mark)
            option_cost = np.zeros(6)
            option_cost[0] = 100 * (mark[0] - bid[0])
            option_cost[-1] = 100 * (ask[-1] - mark[-1])
            np.testing.assert_allclose(daily_net, np.r_[0, gross] - commissions - option_cost,
                                       rtol=0, atol=1e-8)
            np.testing.assert_allclose(wealth[-1], group.net.sum(), rtol=0, atol=1e-8)
            if convention == "mid":
                np.testing.assert_allclose(daily_net, group.net, rtol=0, atol=1e-8)
            for day, gross_pnl in enumerate(gross, start=1):
                rows.append(dict(policy=policy, mark=convention, gross=gross_pnl,
                                 net=daily_net[day] + (daily_net[0] if day == 1 else 0),
                                 spy_cost=commissions[day] + (commissions[0] if day == 1 else 0)))
    daily = pd.DataFrame(rows)
    result = (daily.groupby(["mark", "policy"]).agg(
        intervals=("gross", "size"), daily_error_usd=("gross", "std"),
        net_pnl_usd=("net", "sum"), worst_net_day_usd=("net", "min"),
        spy_cost_per_day_usd=("spy_cost", "mean")).reset_index())
    result["risk_cost_per_day_usd"] = (result.spy_cost_per_day_usd
                                        + RISK_AVERSION * result.daily_error_usd ** 2 / 2)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spx-data", type=Path, default=Path("data"))
    parser.add_argument("--etf-data", type=Path, default=Path("data/spy2024"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("work/execution-audit.csv"))
    args = parser.parse_args()
    panels = [("SPX 2022", read_market, args.spx_data, "2022-09-01", False),
              ("SPY 2024", read_etf_market, args.etf_data, "2024-03-01", True)]
    results = []
    with TemporaryDirectory() as staging:
        for name, reader, directory, first_entry, skip in panels:
            spy, chains = reader(directory, args.download)
            study = run_study(spy, chains, first_entry, staging, skip_empty_entries=skip)
            results.append(audit_panel(spy, chains, study["ledger"]).assign(panel=name))
    args.output.parent.mkdir(exist_ok=True, parents=True)
    pd.concat(results).to_csv(args.output, index=False, float_format="%.10g")


if __name__ == "__main__":
    main()
