"""Offline checks for the proof archive downloader."""

import hashlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import download_proofs as dp


class FetchTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.directory = Path(temporary.name)
        self.payload = b"proof archive"
        self.item = {
            "name": "proof.tar.gz",
            "url": "https://example.invalid/proof.tar.gz",
            "bytes": len(self.payload),
            "sha256": hashlib.sha256(self.payload).hexdigest(),
        }
        self.path = self.directory / self.item["name"]
        network = patch.object(dp, "urlopen", side_effect=AssertionError("unexpected download"))
        self.urlopen = network.start()
        self.addCleanup(network.stop)

    def serve(self, data):
        def respond(request, timeout):
            response = io.BytesIO(data)
            response.headers = {"Content-Length": str(len(data))}
            return response

        self.urlopen.side_effect = respond

    def test_download(self):
        self.serve(self.payload)
        self.assertEqual(dp.fetch(self.item, self.directory), self.path)
        self.assertEqual(self.path.read_bytes(), self.payload)

    def test_valid_cache_never_needs_network(self):
        self.path.write_bytes(self.payload)
        for verify_only in (False, True):
            with self.subTest(verify_only=verify_only):
                result = dp.fetch(self.item, self.directory, verify_only=verify_only)
                self.assertEqual(result, self.path)
        self.urlopen.assert_not_called()

    def test_invalid_download_is_not_published(self):
        for data in (self.payload[:-1], self.payload.upper(), self.payload + b"x"):
            with self.subTest(data=data):
                self.serve(data)
                with self.assertRaises((ValueError, OSError)):
                    dp.fetch(self.item, self.directory)
                self.assertEqual(list(self.directory.iterdir()), [])

    def test_invalid_cache_is_preserved(self):
        original = self.payload.upper()
        self.path.write_bytes(original)
        for verify_only in (False, True):
            with self.subTest(verify_only=verify_only):
                with self.assertRaises((ValueError, OSError)):
                    dp.fetch(self.item, self.directory, verify_only=verify_only)
                self.assertEqual(self.path.read_bytes(), original)
        self.urlopen.assert_not_called()

    def test_verify_missing_file_offline(self):
        with self.assertRaises((ValueError, OSError)):
            dp.fetch(self.item, self.directory, verify_only=True)
        self.urlopen.assert_not_called()
        self.assertFalse(self.path.exists())

    def test_retry_after_network_failure(self):
        self.urlopen.side_effect = [TimeoutError(), io.BytesIO(self.payload)]
        with patch.object(dp.time, "sleep"), patch("sys.stderr", io.StringIO()):
            dp.fetch(self.item, self.directory)
        self.assertEqual(self.path.read_bytes(), self.payload)

    def test_manifest_name_cannot_escape_directory(self):
        with self.assertRaises(ValueError):
            dp.fetch(dict(self.item, name="../elsewhere"), self.directory)
        self.urlopen.assert_not_called()

    def test_join_uses_manifest_order_and_keeps_originals(self):
        (self.directory / "b").write_bytes(b"proof ")
        (self.directory / "a").write_bytes(b"archive")
        joined = dict(self.item, parts=["b", "a"])
        dp.check_joined(joined, self.directory, join=False, verify_only=True)
        self.assertFalse(self.path.exists())
        with self.assertRaises(FileNotFoundError):
            dp.check_joined(joined, self.directory, join=True, verify_only=True)
        dp.check_joined(joined, self.directory, join=True, verify_only=False)
        self.assertEqual(self.path.read_bytes(), self.payload)
        self.assertEqual((self.directory / "b").read_bytes(), b"proof ")
        self.path.write_bytes(self.payload.upper())
        with self.assertRaises(ValueError):
            dp.check_joined(joined, self.directory, join=True, verify_only=True)

    def test_incorrect_concatenation_rejected_before_publish(self):
        (self.directory / "one").write_bytes(b"archive")
        (self.directory / "two").write_bytes(b"proof ")
        joined = dict(self.item, parts=["one", "two"])
        with self.assertRaises(ValueError):
            dp.check_joined(joined, self.directory, join=True, verify_only=False)
        self.assertFalse(self.path.exists())
