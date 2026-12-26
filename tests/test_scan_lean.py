"""Offline tests using small, synthetic Lean archives."""

import io
import tarfile
import tempfile
import unittest
from pathlib import Path

from tools import scan_lean as scan


class ScanArchiveTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "sample.tar.gz"

    def write_archive(self, files):
        with tarfile.open(self.path, "w:gz") as archive:
            for name, data in files.items():
                member = tarfile.TarInfo(name)
                member.size = len(data)
                archive.addfile(member, io.BytesIO(data))
            link = tarfile.TarInfo("Alias.lean")
            link.type = tarfile.SYMTYPE
            link.linkname = "A.lean"
            archive.addfile(link)

    def test_only_regular_lean_files_contribute(self):
        files = {
            "A.lean": '-- AGENT agent Gemini GEMINI\u200b\n#check ("a", "b")\n'.encode(),
            "src/B.lean": "/- Agent \u200b\u202e -/\n#check ∀ x : ℕ, x ≥ 0\n".encode(),
            "src/C.lean": b"#check diagEntries\n#check BaseChangeMinimal\n",
        }
        self.write_archive({**files, "README.md": b'-- agent gemini "extra"\n'})
        result = scan.scan_archive(self.path)

        self.assertEqual(result["files"], 3)
        self.assertEqual(result["bytes"], sum(map(len, files.values())))
        self.assertEqual(result["comment_marker_files"], 2)
        self.assertEqual(result["term_files"]["agent"], 2)
        self.assertEqual(result["term_files"]["gemini"], 1)
        self.assertEqual(result["word_spellings"]["AGENT"], 1)
        self.assertEqual(result["nonprinting"], {"U+200B": 2, "U+202E": 1})
        self.assertEqual(result["quoted_spans"], 2)

    def test_invalid_utf8_raises(self):
        self.write_archive({"A.lean": b"-- \xff\n"})
        with self.assertRaises(UnicodeDecodeError):
            scan.scan_archive(self.path)

    def test_masked_excerpts_are_reproducible_and_disjoint(self):
        source = ("example : True := by trivial\n" * 6
                  + "variable (x : ℕ)\n" + "example : True := by trivial\n" * 6)
        # Give the surrounding syntax a normal document frequency.
        common = {f"Background{i}.lean": b"example : True := by trivial\n" for i in range(4)}
        self.write_archive({"src/A.lean": source.encode(), **common})
        examples = {}
        result = scan.scan_archive(self.path, examples=examples)
        pairs = list(scan.review_pairs(examples, result["character_files"]))
        self.assertEqual(pairs, list(scan.review_pairs(examples, result["character_files"])))
        (task, key), = pairs
        self.assertEqual(set(task), {"id", "A", "B"})
        self.assertEqual(task["id"], key["id"])
        self.assertIn("ℕ", task[key["selected"]])
        self.assertGreaterEqual(abs(key["first_line_A"] - key["first_line_B"]), 5)
        for label in ("A", "B"):
            start = key["first_line_" + label] - 1
            self.assertEqual(task[label], "\n".join(source.split("\n")[start:start + 5]))

    def test_no_pair_for_short_or_common_cases(self):
        self.assertIsNone(scan.comparison("tiny ℕ", "ℕ"))
        examples = {"ℕ": ("A.lean", ((1, "ℕ"), (6, "N")))}
        self.assertEqual(list(scan.review_pairs(examples, {"ℕ": 4})), [])

    def test_no_pair_if_both_sides_are_rare_or_lengths_differ_too_much(self):
        for other in ("ℤ", "ABCDE"):
            examples = {"ℕ": ("A.lean", ((1, "ℕ"), (6, other)))}
            self.assertEqual(list(scan.review_pairs(examples, {"ℕ": 1, "ℤ": 2})), [])
