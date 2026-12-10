"""Read the two pinned market-data archives. Keep raw inputs outside Git."""
import hashlib
from pathlib import Path
from urllib.request import Request, urlopen
from zipfile import ZipFile
import shutil
import tempfile

import numpy as np
import pandas as pd

HASHES = {
    "options": "8517b069f4d41e44f950dc79a3cdab694359b0fae91664190011e39dd8e48b76",
    "stocks": "3640e34b8de32d86a3e1fd83e68e99013e5c130f72ed3a93287a2b651b24f843",
}
COLUMNS = """contract underlying expiration type strike style quote_date bid bid_size
ask ask_size underlying_close settlement_time iv iv_flag delta vega""".split()


def fetch_verified(path, url, digest, download=False, headers=None):
    """Return ``path`` after checking its SHA-256, downloading it first if allowed.

    A download is staged in a temporary file beside ``path`` and only moved into
    place once its digest matches, so an interrupted transfer never leaves a
    partial file in the cache.
    """
    path = Path(path)
    if download and not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            staged = Path(tmp.name)
        try:
            request = Request(url, headers=headers) if headers else url
            with urlopen(request, timeout=120) as src, staged.open("wb") as dst:
                shutil.copyfileobj(src, dst)
            verify(staged, digest)
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)
    verify(path, digest)
    return path


def archive(directory, kind, download=False):
    """Path to the verified 2022H2 ``kind`` ("options" or "stocks") sample archive."""
    path = Path(directory) / f"{kind}_sample_2022H2.zip"
    return fetch_verified(path, f"https://historicaldata.net/file/{path.name}", HASHES[kind], download)


def verify(path, expected):
    """Raise ``ValueError`` unless the file at ``path`` has SHA-256 ``expected``."""
    with path.open("rb") as f:
        if hashlib.file_digest(f, "sha256").hexdigest() != expected:
            raise ValueError(f"Unexpected SHA-256 for {path}")


def unique_index(frame, column):
    """``frame.set_index(column)``, raising ``ValueError`` on duplicate keys.

    Equivalent to ``set_index(..., verify_integrity=True)``, which pandas 3
    deprecates.
    """
    indexed = frame.set_index(column)
    if not indexed.index.is_unique:
        duplicates = indexed.index[indexed.index.duplicated()].unique()
        raise ValueError(f"Index has duplicate keys: {duplicates}")
    return indexed


def read_market(directory, download=False):
    """Load the 2022H2 SPY daily bars and filtered SPX put chains keyed by session."""
    with ZipFile(archive(directory, "stocks", download)) as z:
        spy = pd.read_csv(z.open("day_by_symbol/SPY_day.csv"), parse_dates=["date"])
    spy = spy.set_index("date").sort_index()
    spy["dividend"] = spy.dividend.fillna(0)
    if spy.index.has_duplicates or not spy["close"].gt(0).all():
        raise ValueError("Invalid SPY calendar or price")
    chains = {}
    with ZipFile(archive(directory, "options", download)) as z:
        for name in sorted(z.namelist()):
            if not name.startswith("day_by_date/") or not name.endswith("_options.csv"):
                continue
            frame = pd.read_csv(z.open(name), usecols=COLUMNS)
            date = pd.Timestamp(Path(name).name[:10])
            if not frame.quote_date.eq(str(date.date())).all():
                raise ValueError(f"Unexpected quote date in {name}")
            keep = ((frame.underlying == "SPX") & (frame.type == "put")
                    & (frame.settlement_time == "AM") & (frame["style"] == "E")
                    & (frame.bid > 0) & (frame.ask >= frame.bid)
                    & (frame.bid_size >= 1) & (frame.ask_size >= 1))
            frame = frame.loc[keep].copy()
            frame["dte"] = (pd.to_datetime(frame.expiration) - date).dt.days
            frame = frame.loc[frame.dte.between(15, 65)].copy()
            frame["mid"] = (frame.ask + frame.bid) / 2
            frame["distance"] = (frame.strike / frame.underlying_close - 1).abs()
            frame["valid"] = (frame.iv_flag.le(1) & frame.iv.gt(0)
                              & frame.delta.between(-1, 0) & frame.vega.ge(0))
            if frame.underlying_close.nunique() != 1 or not np.isfinite(frame.mid).all():
                raise ValueError(f"Invalid SPX chain on {date}")
            chains[date] = unique_index(frame, "contract")
    if list(chains) != list(spy.index) or len(spy) != 127:
        raise ValueError("Options and SPY must cover the same 127 sessions")
    return spy, chains
