"""Profile historical SPY consolidated quote bars from the official LEAN data sample."""
import argparse
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

from .data import fetch_verified


REVISION = "58c3d0e53eae4e39b51afab36c58bba6a5fdd680"
BASE_URL = f"https://raw.githubusercontent.com/QuantConnect/Lean/{REVISION}/Data/equity/usa"
HASHES = {
    "20131004": "3ca617ce36c17dc1581748d69e7afd697df51d164bbb1fc8681f097dde8c5f05",
    "20131007": "79bedca5cdc5fd6f48b66f8f8cfb1832dfb9ac98f69a246824b3c64a311eb3b3",
    "20131008": "8c9b18c67a3cb3109186898603f52781b4c3c2bacdaa6a439d27765fb1233c89",
    "20131009": "74c5f5aa899c1ff2b37e736585595bc30244d7a8262c3fbdcb989ec054d61494",
    "20131010": "7a07dbd4f6372a66dfe27b5ab1f270594e464ca7a8ceef1d0a53c45813f6289a",
    "20131011": "d9c42e80df2ab1acd503bf20e950b6f2f8a67461619ab78d0bdee74be97c6445",
    "20230803": "dc0b006ef4f1fa53dfe783279a260925a86c53d1485e79d0df3573abc63ca563",
}
SECOND_HASHES = {
    "20131007": "99a3f09e38770da9b595b25093f5b76e2eea726e65776b6cae5c8d1fadd297ef",
    "20131008": "45d574cdc684b3d409a30267c4bbc811cb60f934b67935c729e68556184540a0",
    "20131009": "18f623e262b6b7f38ae56d93d66cac9ffe78f5effdb236a3ec81efd8b31eada5",
    "20131010": "c0f32391738c5c00b1d2a7351271df99c91870d853df3e0d9c1af844c334d489",
    "20131011": "3a5eb0f3e852e62db7412038b901c905bff889c947b9715588ecf2b12c2c7334",
}
TICK_HASHES = {
    "20131007": "e3186f734f51b27fbe75632c54bc6d30e00ff742d4dd15949a86d40e0bab62fc",
    "20131008": "c62b4d04f117b07be59a98a4697f7bf17b18cb4b1d2d477c83f4d5817c1903ea",
    "20131009": "e0b66b919e4f414f6f9a6a2c7e96d5107ed95b59a2879455008c2a951a31f140",
    "20131010": "40ba3a154ac17e1c26898099164abb69340e40cf92e2879068698d07a2acddba",
    "20131011": "d3550383e212cd2b6781151bc8a96de1f29a3bdcc018b042362eb7aae396a1d9",
}
FIELDS = ["start_ms", "bid_open", "bid_high", "bid_low", "bid", "bid_shares",
          "ask_open", "ask_high", "ask_low", "ask", "ask_shares"]
MINUTE = 60_000
OPEN = (9 * 60 + 30) * MINUTE
CLOSE = 16 * 60 * MINUTE


def read_archive(directory, date, resolution, digest, download):
    path = Path(directory) / f"{date}_quote.zip"
    return fetch_verified(path, f"{BASE_URL}/{resolution}/spy/{path.name}", digest, download)


def read_bars(directory, date, download=False, *, resolution="minute"):
    if resolution == "minute":
        digest, period_ms = HASHES[date], MINUTE
    elif resolution == "second":
        directory = Path(directory) / "second"
        digest, period_ms = SECOND_HASHES[date], 1000
    else:
        raise ValueError("Expected minute or second quote bars")
    path = read_archive(directory, date, resolution, digest, download)
    with ZipFile(path) as z:
        with z.open(f"{date}_spy_{resolution}_quote.csv") as file:
            return parse_regular_session(file, period_ms)


def parse_regular_session(file, period_ms=MINUTE):
    bars = pd.read_csv(file, header=None)
    if bars.shape[1] != len(FIELDS):
        raise ValueError("Unexpected SPY quote-bar schema")
    bars.columns = FIELDS
    bars = bars.loc[bars.start_ms.between(OPEN, CLOSE - period_ms)].copy()
    if (not bars.start_ms.is_unique or not bars.start_ms.is_monotonic_increasing
            or not bars.start_ms.mod(period_ms).eq(0).all()):
        raise ValueError("Unexpected regular-session quote clock")
    prices = ["bid_open", "bid_high", "bid_low", "bid", "ask_open", "ask_high", "ask_low", "ask"]
    bars[prices] = bars[prices] / 10_000
    bars["usable"] = (np.isfinite(bars[["bid", "ask", "bid_shares", "ask_shares"]]).all(axis=1)
                      & bars.bid.gt(0) & bars.ask.ge(bars.bid)
                      & bars.bid_shares.gt(0) & bars.ask_shares.gt(0))
    bars["half_spread_bp"] = 10_000 * (bars.ask - bars.bid) / (bars.bid + bars.ask)
    return bars


def closing_snapshot(bars, date):
    end = bars.loc[bars.start_ms.eq(CLOSE - MINUTE) & bars.usable]
    if len(end) != 1:
        raise ValueError(f"Missing usable 15:59 bar on {date}")
    row = end.iloc[0]
    return dict(date=pd.to_datetime(date, format="%Y%m%d").date().isoformat(),
                bar_start_et="15:59:00", bar_end_et="16:00:00", bid=row.bid, ask=row.ask,
                bid_shares=int(row.bid_shares), ask_shares=int(row.ask_shares),
                source="LEAN consolidated SPY minute quote")


def read_close_quotes(directory, download=False):
    return pd.DataFrame([closing_snapshot(read_bars(directory, date, download), date)
                         for date in HASHES])


def latest_side_ticks(file):
    columns = ["ms", "bid", "bid_shares", "ask", "ask_shares", "venue", "condition", "suspicious"]
    last = {}
    previous_ms = -1
    for chunk in pd.read_csv(file, header=None, names=columns, dtype={"condition": str}, chunksize=200_000):
        if not chunk.ms.is_monotonic_increasing or chunk.ms.iloc[0] < previous_ms:
            raise ValueError("Unexpected tick clock")
        previous_ms = chunk.ms.iloc[-1]
        eligible = chunk.loc[chunk.ms.ge(OPEN) & chunk.ms.lt(CLOSE) & chunk.suspicious.eq(0)]
        for side in ("bid", "ask"):
            updated = eligible.loc[eligible[side].gt(0)]
            if not updated.empty:
                last[side] = updated.iloc[-1]
    if set(last) != {"bid", "ask"}:
        raise ValueError("Missing final regular-session side update")
    return last


def tick_profile(directory, download=False):
    rows = []
    for date, digest in TICK_HASHES.items():
        close = closing_snapshot(read_bars(directory, date, download), date)
        path = read_archive(Path(directory) / "tick", date, "tick", digest, download)
        with ZipFile(path) as archive, archive.open(f"{date}_spy_Quote_Tick.csv") as file:
            final = latest_side_ticks(file)
        row = {"date": close["date"]}
        for side, event in final.items():
            if event[side] / 10_000 != close[side] or event[f"{side}_shares"] != close[f"{side}_shares"]:
                raise ValueError(f"Tick and final-minute {side} differ on {date}")
            row[f"{side}_ms_before_close"] = CLOSE - event.ms
            row[f"{side}_venue_code"] = event.venue
            row[f"{side}_condition_code"] = event.condition
        rows.append(row)
    return pd.DataFrame(rows)


def profile(directory, download=False):
    rows = []
    for date in HASHES:
        bars = read_bars(directory, date, download)
        last = closing_snapshot(bars, date)
        valid = bars.loc[bars.usable]
        near_close = valid.loc[valid.start_ms.ge(CLOSE - 15 * MINUTE)]
        final_second_activity = None
        if date in SECOND_HASHES:
            second = read_bars(directory, date, download, resolution="second")
            last_second = second.loc[second.start_ms.eq(CLOSE - 1000) & second.usable]
            if len(last_second) != 1:
                raise ValueError(f"Missing final second of regular session on {date}")
            quote = last_second.iloc[0]
            if any(quote[field] != last[field] for field in ("bid", "ask", "bid_shares", "ask_shares")):
                raise ValueError(f"Final second and minute quote disagree on {date}")
            final_second_activity = quote.bid_high > quote.bid_low and quote.ask_high > quote.ask_low
        rows.append(dict(date=last["date"], both_sides_changed_final_second=final_second_activity, expected_rth_bars=390, observed_bars=len(bars),
                         usable_bars=len(valid), locked_bars=int(valid.bid.eq(valid.ask).sum()),
                         median_rth_half_spread_bp=valid.half_spread_bp.median(),
                         p95_rth_half_spread_bp=valid.half_spread_bp.quantile(0.95),
                         usable_last_15m_bars=len(near_close),
                         median_last_15m_half_spread_bp=near_close.half_spread_bp.median(),
                         final_bar_half_spread_bp=near_close.half_spread_bp.iloc[-1]))
    return pd.DataFrame(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("data/spy-quotes"))
    parser.add_argument("--download", action="store_true")
    parser.add_argument("--output", type=Path, default=Path("work/spy-quote-profile.csv"))
    parser.add_argument("--tick-output", type=Path, help="Also verify last per-side updates in available tick archives")
    args = parser.parse_args()
    args.output.parent.mkdir(parents=True, exist_ok=True)
    profile(args.data, args.download).to_csv(args.output, index=False, float_format="%.9f")
    if args.tick_output:
        args.tick_output.parent.mkdir(parents=True, exist_ok=True)
        tick_profile(args.data, args.download).to_csv(args.tick_output, index=False)


if __name__ == "__main__":
    main()
