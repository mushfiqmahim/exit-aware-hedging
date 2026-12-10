"""Extract the final regular-session SPY quote from the NYSE National venue BBO sample."""
import argparse
import gzip
from io import BufferedReader
from pathlib import Path

import pandas as pd

from .data import fetch_verified

BASE = "https://ftp.nyse.com/Historical%20Data%20Samples/TAQ%20NYSE%20NATIONAL%20BBO"
HASHES = {
    "20231002": "aa6afc7abc5bcb52ebee941599ef0f694ff5c04535346caa1402890df65ae949",
    "20231003": "f5c8d775be45819ae34280bb4536bc1fed49c832c73a3595d84a2b5343608a5c",
}
CLOSE = b"16:00:00.000000000"


def clock_ns(clock):
    hour, minute, seconds = clock.split(b":")
    second, fraction = seconds.split(b".")
    if len(fraction) != 9:
        raise ValueError("Expected a NYSE nanosecond timestamp")
    return ((int(hour) * 60 + int(minute)) * 60 + int(second)) * 10**9 + int(fraction)


def venue_snapshot(messages, date):
    last = following = status = None
    previous_clock = b""
    previous_symbol_seq = previous_channel_seq = count = 0
    for line in messages:
        if b",SPY," not in line:
            continue
        fields = line.rstrip(b"\r\n").split(b",")
        if len(fields) < 4 or fields[3] != b"SPY":
            continue
        msg = fields[0]
        if msg not in (b"34", b"140") or len(fields) != (14 if msg == b"34" else 11):
            raise ValueError("Unexpected SPY message schema in venue BBO feed")
        clock = fields[2]
        sequence, symbol_seq = int(fields[1]), int(fields[4])
        if symbol_seq != previous_symbol_seq + 1 or sequence <= previous_channel_seq or clock < previous_clock:
            raise ValueError("NYSE SPY message stream lost sequence or clock ordering")
        previous_symbol_seq, previous_channel_seq, previous_clock = symbol_seq, sequence, clock
        if msg == b"34":
            if clock < CLOSE:
                status = fields
            continue
        count += 1
        if clock < CLOSE:
            last = fields
        elif following is None:
            following = fields
    if last is None or following is None:
        raise ValueError("NYSE quotes must bracket the decision time")
    if status is None or status[13] != b"O" or status[6] != b"~":
        raise ValueError("NYSE symbol lacked open core-session, non-halted status")
    fields = last
    clock = fields[2]
    ask, ask_size = float(fields[5]), int(fields[6])
    bid, bid_size = float(fields[7]), int(fields[8])
    if (clock < b"09:30:00.000000000" or fields[9] != b"R" or
            not 0 < bid <= ask or min(bid_size, ask_size) <= 0):
        raise ValueError("Final pre-close NYSE quote was unavailable")
    timestamp = clock.decode("ascii")
    return dict(date=pd.to_datetime(date, format="%Y%m%d").date().isoformat(),
                source="NYSE National venue BBO", bar_start_et=timestamp, bar_end_et=timestamp,
                age_ns=clock_ns(CLOSE) - clock_ns(clock), bid=bid, ask=ask,
                bid_shares=bid_size, ask_shares=ask_size, quote_condition=fields[9].decode("ascii"),
                channel_sequence=int(fields[1]), symbol_sequence=int(fields[4]), updates=count,
                next_update_et=following[2].decode("ascii"), market_state=status[13].decode("ascii"),
                halt_condition=status[6].decode("ascii"), status_time_et=status[2].decode("ascii"),
                status_messages=previous_symbol_seq - count)


def read_quotes(directory, download=False):
    rows = []
    for date, digest in HASHES.items():
        path = Path(directory) / f"EQY_US_TAQ_NATIONAL_BBO_2_{date}.gz"
        fetch_verified(path, f"{BASE}/{path.name}", digest, download)
        with gzip.open(path, "rb") as raw, BufferedReader(raw) as messages:
            rows.append(venue_snapshot(messages, date))
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/nyse-national"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("work/nyse-national-spy.csv"))
    parser.add_argument("--profile", type=Path, default=Path("work/nyse-national-spy-profile.csv"))
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    quotes = read_quotes(args.data, args.download)
    quotes.to_csv(args.output, index=False)
    summary = quotes[["date", "age_ns", "updates", "status_messages"]].rename(columns={"updates": "quote_messages"})
    summary["half_spread_bp"] = 10_000 * (quotes.ask - quotes.bid) / (quotes.ask + quotes.bid)
    summary["quoted_spread_cents"] = 100 * (quotes.ask - quotes.bid)
    args.profile.parent.mkdir(parents=True, exist_ok=True)
    summary.to_csv(args.profile, index=False, float_format="%.9f")


if __name__ == "__main__":
    main()
