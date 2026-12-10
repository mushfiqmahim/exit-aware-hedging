import hashlib
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from hedgelab.data import fetch_verified, unique_index, verify


class VerifiedDownloadTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.source = root / "source.bin"
        self.source.write_bytes(b"pinned archive bytes")
        self.digest = hashlib.sha256(b"pinned archive bytes").hexdigest()
        self.cache = root / "cache"

    def test_good_digest_is_cached_without_staging_files(self):
        path = fetch_verified(self.cache / "a.bin", self.source.as_uri(), self.digest, download=True)
        self.assertEqual(path.read_bytes(), b"pinned archive bytes")
        self.assertEqual([p.name for p in self.cache.iterdir()], ["a.bin"])
        self.source.unlink()  # a cached file is verified, not fetched again
        self.assertEqual(fetch_verified(path, self.source.as_uri(), self.digest), path)

    def test_bad_digest_leaves_nothing_behind(self):
        with self.assertRaisesRegex(ValueError, "Unexpected SHA-256"):
            fetch_verified(self.cache / "a.bin", self.source.as_uri(), "0" * 64, download=True)
        self.assertEqual(list(self.cache.iterdir()), [])

    def test_missing_file_is_not_downloaded_by_default(self):
        with self.assertRaises(FileNotFoundError):
            fetch_verified(self.cache / "a.bin", self.source.as_uri(), self.digest)

    def test_verify_detects_changed_bytes(self):
        verify(self.source, self.digest)
        self.source.write_bytes(b"tampered")
        with self.assertRaisesRegex(ValueError, "Unexpected SHA-256"):
            verify(self.source, self.digest)


class UniqueIndexTests(unittest.TestCase):
    def test_matches_set_index_and_rejects_duplicates(self):
        frame = pd.DataFrame({"key": ["a", "b"], "value": [1, 2]})
        pd.testing.assert_frame_equal(unique_index(frame, "key"), frame.set_index("key"))
        with self.assertRaisesRegex(ValueError, "duplicate keys.*'a'"):
            unique_index(pd.concat([frame, frame.iloc[:1]]), "key")


if __name__ == "__main__":
    unittest.main()
