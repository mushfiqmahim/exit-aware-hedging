"""Acquire checksum-pinned CSV members of the public ThetaData tick sample."""
import argparse
import gzip
import hashlib
import io
import struct
import time
import zlib
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.client import IncompleteRead
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZIP_DEFLATED, ZipFile

URL = "https://thetadata.net/docs/sample_data.zip"
ARCHIVE_BYTES = 3_771_994_492
DIRECTORY_START = 3_771_968_622
# The directory and end-of-central-directory record together identify this version.
DIRECTORY_SHA = "b90c48d8cb137a51ef4cd059b17ca02a2ee70c936965ae001f5976520d577e8a"
CHUNK = 2_000_000
LOCAL_HEADER = struct.Struct("<4s5H3I2H")
GZIP_HEADER = bytes.fromhex("1f8b08000000000000ff")

# Keys identify vendor members. The stock tick CSV has no ticker in its header or rows.
MEMBERS = {
    "spx": ("td_sample/OPTION/SPX/quote_ticks/SPX_20250919_quotes_tick.csv",
            "da66c6719da8b775a2e462d2fb3daf68811b878ef186b1b1d03b1ba6ff2b6175"),
    "stock": ("td_sample/STOCK/quote_tick.csv",
              "19464661666b66222622b72b9a9fb1b6d5264986132a95d5579f857c56d0e85a"),
    "spx_eod": ("td_sample/OPTION/SPX/SPX_eod.csv",
                "7e6c036e38bed6e2bd5ba7df950b7f52e748f0a0d587a2c28ec5a54295a02175"),
    "stock_eod": ("td_sample/STOCK/eod.csv",
                  "78b3c680214d593f348c1142976eaff56c75bf72a053176b91eabd1940e79b85"),
    "stock_1m": ("td_sample/STOCK/quote_1m.csv",
                 "3144fd0609b929d80f1ac97ee26577d78c47cd79636ffbdbe335e99d24d8d32e"),
    "spx_ohlc": ("td_sample/OPTION/SPX/ohlc/20250919_ohlc.csv",
                 "4530afd5fa6cc1176f7433469e011c00bab211de45d9b37750a46ba7131c3748"),
    "stock_ohlc": ("td_sample/STOCK/ohlc.csv",
                   "c284cc6687ef417556eb71694449dcc5bbad95db6a16a429eb65263d5a861595"),
    "spy_0dte_ohlc": ("td_sample/OPTION/SPY/ohlc/20250819_ohlc.csv",
                      "67dd8f3b70d5d22e81542138516c83fae8d18b49941e4c242afdd8e573b31cf4"),
}


def http_range(start, stop):
    """Fetch [start, stop). Reject ignored/shifted ranges before reading a large body."""
    request = Request(URL, headers={"Range": f"bytes={start}-{stop-1}", "Accept-Encoding": "identity"})
    expected = f"bytes {start}-{stop-1}/{ARCHIVE_BYTES}"
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:
                if (response.status != 206 or response.headers.get("Content-Range") != expected
                        or response.headers.get("Content-Encoding", "identity") != "identity"):
                    raise ValueError("Server returned a different archive or byte range")
                block = response.read(stop - start + 1)
            if len(block) > stop - start:
                raise ValueError("Range response is longer than requested")
            if len(block) < stop - start:
                raise IncompleteRead(block, stop - start - len(block))
            return block
        except (URLError, IncompleteRead, TimeoutError, ConnectionError) as error:
            if isinstance(error, HTTPError) and error.code not in (408, 429, 500, 502, 503, 504):
                raise
            if attempt == 2:
                raise
            time.sleep(1 + attempt)


def local_range(path, start, stop):
    with path.open("rb") as file:
        file.seek(start)
        block = file.read(stop - start)
    if len(block) != stop - start:
        raise ValueError("Truncated local ZIP archive")
    return block


def members_from_directory(read):
    tail = read(DIRECTORY_START, ARCHIVE_BYTES)
    if hashlib.sha256(tail).hexdigest() != DIRECTORY_SHA:
        raise ValueError("Unexpected ThetaData sample ZIP central directory")
    # In the tail-only view, ZipFile reports local offsets relative to DIRECTORY_START.
    with ZipFile(io.BytesIO(tail)) as directory:
        return {name: directory.getinfo(member) for name, (member, _) in MEMBERS.items()}


def payload_offset(read, info, directory_start):
    offset = directory_start + info.header_offset
    header = LOCAL_HEADER.unpack(read(offset, offset + LOCAL_HEADER.size))
    signature, _, flags, method = header[:4]
    if (signature != b"PK\x03\x04" or flags != info.flag_bits or flags & 1
            or method != ZIP_DEFLATED or method != info.compress_type):
        raise ValueError("Local ZIP member header disagrees with the central directory")
    name_length, extra_length = header[-2:]
    name_start = offset + LOCAL_HEADER.size
    if read(name_start, name_start + name_length) != info.filename.encode("ascii"):
        raise ValueError("Unexpected name in local ZIP member header")
    return name_start + name_length + extra_length


def verify_csv(path, digest, expected_size=None):
    """Reading to EOF also validates the gzip CRC and its uncompressed size trailer."""
    hasher = hashlib.sha256()
    size = 0
    with gzip.open(path, "rb") as file:
        for chunk in iter(lambda: file.read(1 << 20), b""):
            hasher.update(chunk)
            size += len(chunk)
    if (expected_size is not None and size != expected_size) or hasher.hexdigest() != digest:
        raise ValueError(f"Uncompressed vendor CSV checksum or length mismatch: {path.name}")


def extract_member(read, info, directory_start, output, digest):
    start = payload_offset(read, info, directory_start)
    end = start + info.compress_size
    if end > directory_start:
        raise ValueError("Compressed member overlaps the central directory")
    with NamedTemporaryFile(dir=output.parent, delete=False) as tmp:
        staged = Path(tmp.name)
    try:
        # ZIP and gzip use the same raw DEFLATE representation. Reframe the original
        # compressed payload, retaining the vendor's CRC, without expanding a 1 GB CSV.
        with staged.open("wb") as dest, ThreadPoolExecutor(max_workers=4) as pool:
            dest.write(GZIP_HEADER)
            segments = range(start, end, CHUNK)
            for block in pool.map(lambda pos: read(pos, min(pos + CHUNK, end)), segments):
                dest.write(block)
            dest.write(struct.pack("<II", info.CRC, info.file_size % (1 << 32)))
        verify_csv(staged, digest, info.file_size)
        staged.replace(output)
    finally:
        staged.unlink(missing_ok=True)


def source_files(cache, archive=None, download=False, *, keys=None):
    """Return verified gzip paths for the requested CSV members (all by default)."""
    cache = Path(cache)
    requested = MEMBERS if keys is None else keys
    paths = {key: cache / (key + ".csv.gz") for key in requested}
    if paths.keys() - MEMBERS.keys():
        raise ValueError("Unknown ThetaData sample member")
    missing = []
    for key, path in paths.items():
        if path.is_file():
            try:
                verify_csv(path, MEMBERS[key][1])
            except (gzip.BadGzipFile, EOFError, zlib.error, ValueError):
                if archive is None and not download:
                    raise
            else:
                continue
        missing.append(key)
    if not missing:
        return paths
    if archive is None and not download:
        raise FileNotFoundError("Missing sample members. Supply --archive PATH or pass --download.")
    if archive is None:
        read = http_range
    else:
        archive = Path(archive)
        if archive.stat().st_size != ARCHIVE_BYTES:
            raise ValueError("Wrong size for ThetaData sample ZIP")
        read = partial(local_range, archive)
    infos = members_from_directory(read)
    cache.mkdir(parents=True, exist_ok=True)
    for key in missing:
        extract_member(read, infos[key], DIRECTORY_START, paths[key], MEMBERS[key][1])
    return paths


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=Path("data/theta-sample"))
    parser.add_argument("--archive", type=Path, help="Local original sample_data.zip")
    parser.add_argument("--download", action="store_true", help="Fetch only the selected ZIP members")
    args = parser.parse_args()
    for key, path in source_files(args.cache, args.archive, args.download).items():
        print(f"{key} {path}")


if __name__ == "__main__":
    main()
