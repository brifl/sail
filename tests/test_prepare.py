"""Integration tests for extracting, indexing, and reading a tiny local corpus."""

import contextlib
import hashlib
import io
import json
import sqlite3
import tarfile
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import explore, prepare


class PrepareTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.downloads = self.root / "downloads"
        self.raw = self.root / "raw"
        self.output = self.root / "processed"
        self.db_path = self.output / "test.sqlite3"
        folder = self.downloads / "test"
        folder.mkdir(parents=True)
        self.archive = folder / "tiny.tar.gz"
        with tarfile.open(self.archive, "w:gz") as tar:
            for name, text in [
                ("README", "metadata"),
                ("a.lean", "-- hello\n\ndef one (x : ℕ) := x\n"),
                ("b.lean", "def two (x : ℕ) := x + 1"),
            ]:
                data = text.encode("utf-8")
                entry = tarfile.TarInfo(name)
                entry.size = len(data)
                tar.addfile(entry, io.BytesIO(data))
        data = self.archive.read_bytes()
        self.item = {"name": self.archive.name, "bytes": len(data),
                     "sha256": hashlib.sha256(data).hexdigest()}
        self.manifest = {"test": {"files": [self.item]}}

    def run_prepare(self, *, workers=1, rebuild=False):
        with contextlib.redirect_stdout(io.StringIO()):
            prepare.prepare("test", self.manifest, self.downloads, self.raw, self.output,
                            workers, rebuild)

    def test_index_to_explorer(self):
        self.run_prepare(workers=2)
        with prepare.read_only(self.db_path) as db:
            self.assertEqual(db.execute("PRAGMA integrity_check").fetchone()[0], "ok")
            self.assertEqual(db.execute(
                "SELECT hits, files, example_id, example_line FROM names "
                "WHERE kind='binder' AND name='x'").fetchone(), (2, 2, 1, 3))
            db.row_factory = sqlite3.Row
            args = explore.options(["find", "x : ℕ", "--raw", str(self.raw)])
            matches = list(explore.results(db, args))
            self.assertEqual([(r["id"], r["line"]) for r in matches], [(1, 3), (2, 1)])
        report = json.loads((self.output / "test.summary.json").read_text())
        self.assertEqual(report["files"], 2)
        self.assertEqual(report["per_file"]["lines"]["total"], 4)
        self.assertEqual(report["per_file"]["blank"]["total"], 1)
        self.assertEqual(report["identifiers"]["binder"]["common"], {"x": 2})
        with patch.object(prepare, "build", side_effect=AssertionError("unexpected rebuild")):
            self.run_prepare()

    def test_mismatch_keeps_working_index(self):
        self.run_prepare()
        prior = self.db_path.read_bytes()
        (self.raw / "test/tiny/b.lean").write_text("altered")
        with self.assertRaises(ValueError):
            self.run_prepare(rebuild=True)
        self.assertEqual(self.db_path.read_bytes(), prior)
        self.assertFalse(list(self.output.glob("*.building")))

    def test_old_map_cannot_be_relabelled(self):
        self.run_prepare()
        self.item["sha256"] = "0" * 64
        with self.assertRaises(ValueError):
            self.run_prepare()

    def test_join_local_parts_without_downloading(self):
        data = self.archive.read_bytes()
        self.archive.unlink()
        for n, part in enumerate((data[:32], data[32:])):
            (self.archive.parent / f"p{n}").write_bytes(part)
        self.manifest = {"test": {"joined": {**self.item, "parts": ["p0", "p1"]}}}
        with patch.object(prepare.sources, "urlopen", side_effect=AssertionError("network")):
            self.run_prepare()
        self.assertEqual(self.archive.read_bytes(), data)

    def test_invalid_local_paths_and_nul(self):
        for path in ("../escape", "contains-nul.lean"):
            data = b"def x := 0\x00"
            item = {"path": path, "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
            if path.endswith(".lean"):
                (self.root / path).write_bytes(data)
            with self.assertRaises(ValueError):
                prepare.analyze((self.root, [(1, "tiny.tar.gz", item)]))
