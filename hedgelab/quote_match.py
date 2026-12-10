"""Replay fixed ETF hedge orders at dated quotes. Raw ledgers and quotes stay local."""
import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .backtest import simulate
from .etf_replication import HASHES, inputs, read_year
from .horizon import dynamic_hedge
from .horizon_study import COST_BPS, RISK_AVERSION, target_step_history
from .model import eligible, estimate_signals
from .multiyear import expiration_codes
from .spx_snapshot import SESSION, read_sample


def freeze(year, directory, download):
    import exchange_calendars as xcals

    hashes = json.loads(Path(__file__).with_name("spy_year_hashes.json").read_text())
    options = f"options_{year}.parquet"
    inputs(directory, download, {options: hashes[options],
                                "underlying_prices.parquet": HASHES["underlying_prices.parquet"]})
    calendar = xcals.get_calendar("XNYS", start="2012-12-01", end="2024-04-30").sessions
    spy, chains = read_year(directory, year, len(calendar[calendar.year == year]),
                            expiration_codes(year, calendar))
    if not spy.index.equals(calendar[calendar.year == year]):
        raise ValueError("Options replay calendar differs from XNYS")
    if year == 2013:
        first = pd.Timestamp("2013-10-04")
        entries = [first] if not eligible(chains[spy.index[spy.index.get_loc(first) - 1]]).empty else []
    else:
        first = spy.index[spy.index.month == 3][0]
        entries = [spy.index[i] for i in range(spy.index.get_loc(first), len(spy) - 5, 6)
                   if not eligible(chains[spy.index[i - 1]]).empty]
    if not entries:
        raise ValueError(f"No eligible put at the planned entry ({first.date()})")
    signals = estimate_signals(spy, chains)
    steps = target_step_history(spy, chains, signals)

    def five(target, previous, variance, cost, risk, nights, date):
        return dynamic_hedge(target, previous, variance, cost, risk, nights, steps.at[date])

    rows = []
    for policy, tag, rule in [("daily-delta", "delta", None), ("five-night", "custom", five)]:
        ledger = simulate(spy, chains, signals, tag, COST_BPS, RISK_AVERSION, first_entry=first,
                          entry_dates=entries, share_rule=rule)
        ledger["policy"] = policy
        ledger["reference_close"] = ledger.date.map(spy.close)
        ledger["dividend"] = ledger.date.map(spy.dividend)
        rows.append(ledger)
    return pd.concat(rows, ignore_index=True)


def digest_orders(ledger):
    columns = ["policy", "date", "decision", "episode", "step", "contract", "shares_before", "trade", "shares_after"]
    frame = ledger[columns].copy()
    for col in ["date", "decision", "episode"]:
        frame[col] = pd.to_datetime(frame[col]).dt.strftime("%Y-%m-%d")
    payload = frame.sort_values(["policy", "date"]).to_csv(index=False, lineterminator="\n")
    return hashlib.sha256(payload.encode()).hexdigest()


def cboe_quote(path, download):
    sample = read_sample(path, download)
    etf = sample.loc[(sample.underlying_symbol == "SPY") & (sample.root == "SPY")]
    quotes = etf[["underlying_bid_1545", "underlying_ask_1545"]].drop_duplicates()
    if len(quotes) != 1 or not etf.quote_date.eq(SESSION).all():
        raise ValueError("Inconsistent cash SPY reference in the Cboe 15:45 sample")
    bid, ask = quotes.iloc[0]
    return pd.DataFrame([dict(date=SESSION, source="Cboe DataShop underlying 15:45",
                              bar_start_et="15:45:00", bar_end_et="15:45:00",
                              bid=bid, ask=ask, bid_shares=np.nan, ask_shares=np.nan)])


def match_orders(ledger, quotes):
    """Positive costs are adverse for the position. Size determines coverage status."""
    if quotes.duplicated(["source", "date", "bar_end_et"]).any():
        raise ValueError("Nonunique quote by source, date and timestamp")
    if (not np.isfinite(quotes[["bid", "ask"]]).all().all() or quotes.bid.le(0).any()
            or quotes.bid.gt(quotes.ask).any() or quotes[["bid_shares", "ask_shares"]].lt(0).any().any()
            or np.isinf(quotes[["bid_shares", "ask_shares"]]).any().any()):
        raise ValueError("Missing, crossed or otherwise invalid underlying quote")
    output = []
    for policy, book in ledger.groupby("policy", sort=False):
        if (book.date.duplicated().any() or not (book.decision < book.date).all()
                or not book.trade.eq(book.shares_after - book.shares_before).all()):
            raise ValueError("Invalid signal clock, share order or overlapping inventory")
        table = quotes.merge(book, on="date", how="left", validate="many_to_one").assign(policy=policy)
        table["scheduled"] = table.step.notna()
        table["trade"] = table.trade.fillna(0).astype(int)
        buy, sell = table.trade.gt(0), table.trade.lt(0)
        active = buy | sell
        display = table.ask_shares.where(buy, table.bid_shares)
        table["capacity"] = np.select(
            [~table.scheduled, ~active, display.isna(), table.trade.abs().le(display)],
            ["off schedule", "hold", "unknown", "size covers order"], default="insufficient size")
        mid = (table.bid + table.ask) / 2
        table["timing_usd"] = (table.trade * (mid - table.reference_close)).where(active, 0)
        table["halfspread_usd"] = table.trade.abs() * (table.ask - table.bid) / 2
        table["modeled_spy_cost"] = table.spy_cost.fillna(0)
        table["net_change_usd"] = table.modeled_spy_cost - table.timing_usd - table.halfspread_usd
        # With too few displayed shares the whole-order two-sided reference is unavailable.
        table.loc[table.capacity.eq("insufficient size"), "net_change_usd"] = np.nan
        table["side_reference"] = table.ask.where(buy, table.bid).where(active)
        output.append(table)
    return pd.concat(output, ignore_index=True)


def full_episode(matched, source):
    out = []
    target = matched.loc[matched.episode.eq(pd.Timestamp("2013-10-04")) & matched.source.eq(source)]
    if target.empty:
        raise ValueError("No observations from the six-session reference source")
    for policy, group in target.groupby("policy"):
        group = group.sort_values("date")
        if (group.step.tolist() != list(range(6)) or group.contract.nunique() != 1
                or group.shares_before.iloc[0] != 0 or group.shares_after.iloc[-1] != 0
                or list(group.shares_before.iloc[1:]) != list(group.shares_after.iloc[:-1])
                or not group.capacity.isin(["size covers order", "hold"]).all()):
            raise ValueError("A full episode needs all six dated records and adequate reference sizes")
        # Independent end-to-end cash ledger: premium received, buyback, SPY flows and distributions.
        option_cash = 100 * (group.option_fill.iloc[0] - group.option_fill.iloc[-1])
        dividend_cash = (group.shares_before * group.dividend).sum()
        net_direct = option_cash + dividend_cash - (group.trade * group.side_reference.fillna(0)).sum()
        net_bridge = group.net.sum() + group.net_change_usd.sum()
        if not np.isclose(net_direct, net_bridge, atol=1e-7, rtol=0):
            raise ValueError("Flat-to-flat cash does not reconcile with marked ledger")
        out.append(dict(policy=policy, date_start=group.date.min().date(), date_end=group.date.max().date(),
                        contract=group.contract.iloc[0], sessions=len(group), orders=int(group.trade.ne(0).sum()),
                        shares_traded=group.trade.abs().sum(), proxy_cost=group.spy_cost.sum(),
                        timing_usd=group.timing_usd.sum(), halfspread_usd=group.halfspread_usd.sum(),
                        baseline_net=group.net.sum(), quote_reference_net=net_direct,
                        net_change_usd=net_bridge - group.net.sum()))
    return pd.DataFrame(out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=["freeze", "replay"])
    parser.add_argument("--data-2013", type=Path, default=Path("data/spy-panel"))
    parser.add_argument("--data-2023", type=Path, default=Path("data/spy-panel"))
    parser.add_argument("--output", type=Path, default=Path("work/quote-match"))
    parser.add_argument("--quote-dir", type=Path, default=Path("data/spy-quotes"))
    parser.add_argument("--cboe", type=Path, default=Path("data/cboe_option_eod_sample_217.zip"))
    parser.add_argument("--supplement", type=Path, help="Prepared independent venue quote CSV")
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    args.output.mkdir(exist_ok=True, parents=True)
    order_path = args.output / "local-ledger.csv"
    digest_path = args.output / "order-digest.txt"
    if args.phase == "freeze":
        ledger = pd.concat([freeze(y, d, args.download) for y, d in
                            [(2013, args.data_2013), (2023, args.data_2023)]], ignore_index=True)
        ledger.to_csv(order_path, index=False)
        digest_path.write_text(digest_orders(ledger) + "\n")
        return
    from .spy_quotes import read_close_quotes

    ledger = pd.read_csv(order_path, parse_dates=["date", "decision", "episode"])
    if digest_orders(ledger) != digest_path.read_text().strip():
        raise ValueError("Frozen order list changed")
    minute_quotes = read_close_quotes(args.quote_dir, args.download)
    minute_sources = minute_quotes.source.unique()
    if len(minute_sources) != 1:
        raise ValueError("Expected a single LEAN quote source")
    quotes = [minute_quotes, cboe_quote(args.cboe, args.download)]
    if args.supplement:
        supplemental = pd.read_csv(args.supplement)
        if "time_et" in supplemental:
            supplemental["bar_start_et"] = supplemental.time_et
            supplemental["bar_end_et"] = supplemental.time_et
        quotes.append(supplemental)
    quotes = pd.concat(quotes, ignore_index=True)
    quotes["date"] = pd.to_datetime(quotes.date)
    matched = match_orders(ledger, quotes)
    columns = ["date", "source", "bar_start_et", "bar_end_et", "policy", "episode", "decision",
               "contract", "step", "shares_before", "trade", "shares_after",
               "capacity", "timing_usd", "halfspread_usd", "modeled_spy_cost", "net_change_usd"]
    if "age_ns" in matched:
        matched["age_ns"] = matched.age_ns.astype("Int64")
        columns.append("age_ns")
    matched[columns].sort_values(["date", "source", "policy"]).to_csv(
        args.output / "dated-orders.csv", index=False, float_format="%.8f")
    full_episode(matched, minute_sources[0]).to_csv(args.output / "episode-2013.csv", index=False, float_format="%.8f")


if __name__ == "__main__":
    main()
