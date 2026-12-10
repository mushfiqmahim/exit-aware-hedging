import gzip
import hashlib
import io
from pathlib import Path
import tempfile
import unittest
import zlib
from unittest.mock import patch
from zipfile import ZipFile, ZIP_DEFLATED

from hedgelab import theta_sample as sample


class Response(io.BytesIO):
    def __init__(self, data, status=206, content_range=None):
        super().__init__(data)
        self.status = status
        self.headers = {"Content-Range": content_range or f"bytes 10-12/{sample.ARCHIVE_BYTES}"}


class ThetaSampleTests(unittest.TestCase):
    def test_cached_subset_does_not_request_unrelated_members(self):
        contents = b"symbol,close\nSPY,640.00\n"
        digest = hashlib.sha256(contents).hexdigest()
        manifest = {"wanted": ("stock.csv", digest), "unused": ("option.csv", digest)}
        with tempfile.TemporaryDirectory() as tmp, patch.object(sample, "MEMBERS", manifest), \
                patch.object(sample, "http_range", side_effect=AssertionError):
            target = Path(tmp) / "wanted.csv.gz"
            target.write_bytes(gzip.compress(contents))
            self.assertEqual(sample.source_files(tmp, download=True, keys=("wanted",)), {"wanted": target})
            with self.assertRaisesRegex(ValueError, "Unknown"):
                sample.source_files(tmp, keys=("other",))

    def test_range_rejects_entire_archive_wrong_offset_and_length(self):
        with patch.object(sample, "urlopen", return_value=Response(b"abc")) as opened:
            self.assertEqual(sample.http_range(10, 13), b"abc")
            self.assertEqual(opened.call_args.args[0].get_header("Range"), "bytes=10-12")
        for response in (Response(b"abc", status=200), Response(b"abc", content_range="bytes 0-2/30"),
                         Response(b"abcd")):
            with self.subTest(headers=response.headers, status=response.status):
                with patch.object(sample, "urlopen", return_value=response), self.assertRaises(ValueError):
                    sample.http_range(10, 13)

    def test_retry_truncated_response(self):
        with patch.object(sample, "urlopen", side_effect=[Response(b"ab"), Response(b"abc")]), \
                patch.object(sample.time, "sleep"):
            self.assertEqual(sample.http_range(10, 13), b"abc")

    def test_local_and_remote_readers_preserve_original_csv_and_reject_corruption(self):
        contents = b"timestamp,bid,ask\r\n2025-08-19T15:45:00,1.0,1.1\r\n" * 20
        stream = io.BytesIO()
        name = "td_sample/OPTION/SPX/test.csv"
        with ZipFile(stream, "w", compression=ZIP_DEFLATED) as z:
            z.writestr(name, contents)
        data = stream.getvalue()
        with ZipFile(stream) as z:
            offset = z.start_dir
            payload = sample.payload_offset(lambda a, b: data[a:b], z.getinfo(name), 0)
        manifest = {"spx": (name, hashlib.sha256(contents).hexdigest())}

        with tempfile.TemporaryDirectory() as tmp, \
                patch.multiple(sample, MEMBERS=manifest, DIRECTORY_START=offset, ARCHIVE_BYTES=len(data),
                               DIRECTORY_SHA=hashlib.sha256(data[offset:]).hexdigest(), CHUNK=12):
            directory = Path(tmp)
            src = directory / "sample.zip"
            src.write_bytes(data)
            dest = directory / "local"
            path = sample.source_files(dest, archive=src)["spx"]
            self.assertEqual(gzip.decompress(path.read_bytes()), contents)
            with patch.object(sample, "http_range", side_effect=lambda a, b: data[a:b]) as read:
                remote = sample.source_files(directory / "remote", download=True)["spx"]
                self.assertEqual(remote.read_bytes(), path.read_bytes())
                self.assertGreater(read.call_count, 3)
            with patch.object(sample, "http_range", side_effect=AssertionError):
                self.assertEqual(sample.source_files(dest, download=True)["spx"], path)
            # Damaged central directory, local name, and compressed bytes all fail closed.
            for changed in (offset + 5, sample.LOCAL_HEADER.size, payload):
                with self.subTest(changed=changed):
                    damaged = bytearray(data)
                    damaged[changed] ^= 1
                    src.write_bytes(damaged)
                    stage = directory / "rejected"
                    with self.assertRaises((ValueError, OSError, EOFError, zlib.error)):
                        sample.source_files(stage, archive=src)
                    self.assertFalse((stage / "spx.csv.gz").exists())
            damaged = bytearray(path.read_bytes())
            damaged[-8] ^= 1  # change gzip CRC only
            path.write_bytes(damaged)
            with self.assertRaises(gzip.BadGzipFile):
                sample.source_files(dest)
            src.write_bytes(data)
            self.assertEqual(sample.source_files(dest, archive=src)["spx"], path)
            self.assertEqual(gzip.decompress(path.read_bytes()), contents)
