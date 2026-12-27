"""Read-only CLI checks against a tiny temporary corpus."""

import contextlib
import hashlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from tools import explore


class ExplorerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.db = self.root / "demo.sqlite3"
        with contextlib.closing(sqlite3.connect(self.db)) as db:
            db.executescript("""
                CREATE TABLE files(id INTEGER PRIMARY KEY, path, member, archive, sha256,
                    bytes, lines, max_width, blank, nonascii, decls, binders, locals);
                CREATE TABLE occurrences(file_id, line, kind, name);
                CREATE TABLE names(kind, name, hits, files, example_id, example_line);
                CREATE VIRTUAL TABLE trigrams USING
                    fts5(body, content='', tokenize='trigram case_sensitive 1', detail=none);
            """)
            texts = [
                'import Mathlib\n\ndef f (x : ℕ) := x + 1\n-- %_"hello"\n',
                'def g (x : ℕ) := x + 11\n-- _"hello" and %_\n',
            ]
            for i, text in enumerate(texts, 1):
                data = text.encode("utf-8")
                sha = hashlib.sha256(data).hexdigest()
                (self.root / f"{i}.lean").write_bytes(data)
                db.execute("INSERT INTO files VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                           (i, f"{i}.lean", f"Part{i}/Main.lean", "demo", sha, len(data),
                            text.count("\n"), 30, 2 - i, 1, 1, 1, 0))
                db.execute("INSERT INTO trigrams(rowid, body) VALUES (?, ?)", (i, text))
            db.executemany("INSERT INTO names VALUES (?,?,?,?,?,?)",
                           [("binder", "x", 2, 2, 1, 3), ("decl", "f", 1, 1, 1, 3)])
            db.executemany("INSERT INTO occurrences VALUES (?,?,?,?)",
                           [(1, 3, "binder", "x"), (2, 1, "binder", "x"), (1, 3, "decl", "f")])
            db.commit()

    def query(self, *args, expected=0):
        output, errors = io.StringIO(), io.StringIO()
        argv = [*args, "--collection", "demo", "--jsonl", "--processed", str(self.root),
                "--raw", str(self.root)]
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            status = explore.main(argv)
        self.assertEqual(status, expected, errors.getvalue())
        return [json.loads(row) for row in output.getvalue().splitlines()]

    def test_literal_not_query_syntax(self):
        # All trigrams also exist in the second file, in the wrong order.
        item, = self.query("find", '%_"hello"')
        self.assertEqual((item["id"], item["line"]), (1, 4))
        self.assertEqual(self.query("find", "MathLib"), [])
        self.assertEqual(self.query("find", "x : ℕ", "--path", "Part2")[0]["id"], 2)
        self.assertEqual(self.query("find", "ℕ", "--limit", "1")[0]["line"], 3)
        self.assertEqual(self.query("find", '") OR ('), [])

    def test_stats_sort_and_excerpts(self):
        self.assertEqual(self.query("stats")[0]["lines"], 6)
        self.assertEqual(self.query("stats", "--path", "2.lean")[0]["files"], 1)
        self.assertEqual(self.query("files", "--sort", "lines")[0]["id"], 1)
        row, = self.query("show", "1", "--line", "3", "-C", "1")
        self.assertEqual(row["start"], 2)
        self.assertEqual(row["text"].split("\n"), ["", "def f (x : ℕ) := x + 1", '-- %_"hello"'])
        self.query("show", "1", "--line", "20", expected=1)

    def test_names_and_bindings(self):
        self.assertEqual(self.query("names", "--sort", "rare")[0]["name"], "f")
        self.assertEqual(self.query("names", "x", "--kind", "binder")[0]["files"], 2)
        self.assertEqual(self.query("where", "x", "--path", "Part2")[0]["line"], 1)
        self.assertEqual(self.query("where", "x", "--kind", "decl"), [])

    def test_sample_reproducible(self):
        for args in ([], ["--text", "def"]):
            rows = self.query("sample", "--seed", "42", *args)
            self.assertEqual(rows, self.query("sample", "--seed", "42", *args))
            self.assertEqual({r["id"] for r in rows}, {1, 2})
            if args:
                self.assertEqual({r["line"] for r in rows}, {1, 3})
                self.assertEqual(len(self.query("sample", *args, "--limit", "1")), 1)

    def test_tampered_file_and_path_escape(self):
        (self.root / "1.lean").write_bytes(b"altered")
        self.query("show", "1", expected=1)
        with self.assertRaises(ValueError):
            explore.source_lines(self.root, {"path": "../elsewhere"})
        self.assertEqual(explore.safe("a\x1b\u202eb"), r"a\x1b\u202eb")
