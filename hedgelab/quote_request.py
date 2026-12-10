"""Write the exchange-session and instrument keys for a licensed SPX/SPY quote export."""
import argparse
import re
from pathlib import Path

import pandas as pd

from .paired_quotes import POLICIES, check_book_clock, exchange_schedule, frozen_books, preclose_cutoff


def utc_text(stamp):
    if stamp.tzinfo is None:
        raise ValueError("Exchange schedule must contain timezone-aware timestamps")
    return stamp.tz_convert("UTC").isoformat().replace("+00:00", "Z")


def request_rows(books, schedule):
    if (set(books.policy) != set(POLICIES)
            or books.duplicated(["policy", "date"]).any()):
        raise ValueError("Expected all frozen policies with unique policy-session keys")
    output = []
    for episode, group in books.groupby("episode", sort=True):
        reference = group.loc[group.policy == "five-night"].sort_values("date")
        check_book_clock(reference, schedule)
        if (reference.step.tolist() != list(range(6)) or reference.date.iloc[0] != episode
                or reference.contract.nunique() != 1):
            raise ValueError("Required six-session episode with one entry-selected contract")
        keys = ["date", "decision", "step", "contract"]
        expected = reference[keys].reset_index(drop=True)
        for policy in POLICIES:
            actual = group.loc[group.policy == policy, keys].sort_values("date").reset_index(drop=True)
            if not actual.equals(expected):
                raise ValueError("Alternative policies must use identical session and contract keys")

        contract = reference.contract.iloc[0]
        if not re.fullmatch(r"SPX\d{6}P\d{8}", contract):
            raise ValueError("Expected standard compact SPX put ID")
        selected = reference.decision.iloc[0].date()
        by_session = group.groupby("date").trade.agg(["min", "max"])
        for day in reference.itertuples():
            session = schedule.loc[day.date]
            orders = by_session.loc[day.date]
            output.append(dict(episode=episode.date(), step=day.step, session=day.date.date(),
                               selected_on=selected, signal_on=day.decision.date(),
                               option_compact=contract, option_osi=contract[:3].ljust(6) + contract[3:],
                               equity_symbol="SPY", session_open_utc=utc_text(session.open),
                               cutoff_utc=utc_text(preclose_cutoff(session, 1)),
                               option_order_contracts={0: -1, 5: 1}.get(day.step, 0),
                               max_spy_sell_shares=int(max(0, -orders["min"])),
                               max_spy_buy_shares=int(max(0, orders["max"]))))
    return pd.DataFrame(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=Path("work/ledger.csv"))
    parser.add_argument("--horizons", type=Path, default=Path("work/horizon/horizon-ledger.csv"))
    parser.add_argument("--output", type=Path, default=Path("work/quote-request.csv"))
    args = parser.parse_args()
    books = frozen_books(args.baseline, args.horizons)
    rows = request_rows(books, exchange_schedule())
    args.output.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(args.output, index=False, lineterminator="\n")


if __name__ == "__main__":
    main()
