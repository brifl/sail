"""Offline extraction checks using synthetic, non-executable test data."""

import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from tools import extract_proofs as extract


class ExtractArchiveTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name).resolve()
        self.archive = self.base / "proof.tar.gz"
        self.raw = self.base / "raw"
        self.mapping = self.raw / "toy" / "proof.jsonl"

    def pack(self, *entries):
        with tarfile.open(self.archive, "w:gz") as tar:
            for entry in entries:
                if isinstance(entry, tarfile.TarInfo):
                    tar.addfile(entry)
                else:
                    name, data = entry
                    info = tarfile.TarInfo(name)
                    info.size = len(data)
                    info.mode = 0o777
                    tar.addfile(info, io.BytesIO(data))
        data = self.archive.read_bytes()
        self.item = {
            "name": self.archive.name, "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        }

    def unpack(self):
        result = extract.extract_archive(self.archive, self.raw, "toy", self.item)
        self.assertEqual(result, self.mapping)
        return [json.loads(line) for line in result.read_text(encoding="utf-8").splitlines()]

    def test_select_archives(self):
        joined = {"name": "all.tar.gz"}
        standalone = {"name": "proof.tar.gz"}
        manifest = {
            "split": {"joined": joined, "files": [{"name": "all.tar.gz.part01"}]},
            "other": {"files": [{"name": "note.pdf"}, standalone]},
        }
        selected = extract.archive_items(manifest, ["other", "split", "other"])
        self.assertEqual(list(selected), [("other", standalone), ("split", joined)])

    def test_extracts_regular_files_and_reuses_exact_copies(self):
        data = b"\x00\xff\r\n"
        special = []
        for typ in [tarfile.SYMTYPE, tarfile.LNKTYPE, tarfile.FIFOTYPE, tarfile.DIRTYPE]:
            info = tarfile.TarInfo("skip" + str(len(special)))
            info.type = typ
            if info.islnk() or info.issym():
                info.linkname = "src/A.lean"
            special.append(info)
        self.pack(("./src/A.lean", data), *special, ("README.md", b""))
        rows = self.unpack()
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0], {
            "member": "./src/A.lean", "path": "toy/proof/src/A.lean",
            "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
        })
        path = self.raw / rows[0]["path"]
        self.assertEqual(path.read_bytes(), data)
        self.assertEqual((self.raw / rows[1]["path"]).read_bytes(), b"")
        self.assertFalse(list(self.raw.rglob("skip*")))
        if os.name != "nt":
            self.assertFalse(path.stat().st_mode & stat.S_IXUSR)
        stamp = path.stat().st_mtime_ns
        self.assertEqual(self.unpack(), rows)
        self.assertEqual(path.stat().st_mtime_ns, stamp)

    def test_case_duplicates_device_paths_and_long_names_stay_distinct(self):
        names = [
            "A.lean", "a.lean", "A.lean", "A.lean/x", "src/a", "src", "SRC/b",
            "NUL.lean", "sub/COM¹.txt", "data:stream", "end. ", "__sail__/x",
            "e\u0301.lean", "é.lean", "n" * 300 + ".lean",
        ]
        entries = [(name, str(i).encode()) for i, name in enumerate(names)]
        self.pack(*entries)
        rows = self.unpack()
        self.assertEqual([row["member"] for row in rows], names)
        self.assertEqual(len({row["path"].casefold() for row in rows}), len(names))
        for (_, data), row in zip(entries, rows):
            path = self.raw / row["path"]
            self.assertTrue(path.resolve().is_relative_to(self.raw / "toy/proof"))
            self.assertEqual(path.read_bytes(), data)
        self.assertTrue(rows[-1]["path"].endswith(".lean"))
        self.assertIn("/__sail__/", rows[-1]["path"])

    def test_bad_pins_produce_no_output(self):
        self.pack(("file", b"a"))
        for key, value in (("sha256", "0" * 64), ("bytes", 1), ("name", "../file.tar.gz")):
            with self.subTest(key=key), patch.dict(self.item, {key: value}):
                with self.assertRaises(ValueError):
                    self.unpack()
                self.assertFalse(self.raw.exists())

    def test_rejects_traversal_without_publishing_partial_map(self):
        for name in ("../escaped", "ok/../../escaped", "/escaped", "C:/escaped", r"..\escaped"):
            with self.subTest(name=name):
                self.pack(("first", b"safe"), (name, b"x"))
                with self.assertRaises(ValueError):
                    self.unpack()
                self.assertFalse(self.mapping.exists())
                self.assertFalse(list(self.base.rglob("escaped")))
                self.assertFalse(list(self.raw.rglob("*.partial")))

    def test_does_not_overwrite_different_content_or_map(self):
        self.pack(("test", b"abc"))
        row, = self.unpack()
        path = self.raw / row["path"]
        for altered in [b"def", b"abcX", b"ab"]:
            path.write_bytes(altered)
            with self.assertRaises(FileExistsError):
                self.unpack()
            self.assertEqual(path.read_bytes(), altered)
        path.write_bytes(b"abc")
        self.mapping.write_bytes(b"previous map")
        with self.assertRaises(FileExistsError):
            self.unpack()
        self.assertEqual(self.mapping.read_bytes(), b"previous map")
        self.assertFalse(list(self.raw.rglob("*.partial")))

    def test_preexisting_directory_link(self):
        dest = self.raw / "toy" / "proof"
        dest.mkdir(parents=True)
        if os.name == "nt":
            # Windows often denies symlink creation to unprivileged users.
            # A junction may report directory mode together with REPARSE_POINT.
            (dest / "dir").mkdir()
            lstat = os.lstat

            def with_junction(path, *args, **kwargs):
                if path == dest / "dir":
                    return SimpleNamespace(
                        st_mode=stat.S_IFDIR, st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT
                    )
                return lstat(path, *args, **kwargs)

            stub = patch.object(os, "lstat", with_junction)
            stub.start()
            self.addCleanup(stub.stop)
        else:
            (dest / "dir").symlink_to(self.base, target_is_directory=True)
        self.pack(("dir/escaped", b"x"))
        with self.assertRaises(ValueError):
            self.unpack()
        self.assertFalse(list(self.base.rglob("escaped")))
        self.assertFalse(self.mapping.exists())


if __name__ == "__main__":
    unittest.main()
