"""Offline checks for text alignment and cross-edition retrieval."""

import json
import tempfile
import unittest
from pathlib import Path

from tools import align_lean as align, match_statements as match


class AlignTests(unittest.TestCase):
    def test_repeated_occurrences_and_injective_mapping(self):
        self.assertEqual(align.mapping("aba", "xyx"), {"a": "x", "b": "y"})
        self.assertIsNone(align.mapping("aba", "xyz"))
        self.assertIsNone(align.mapping("abc", "xyx"))

    def test_handles_multiline_comments_and_quoted_identifiers(self):
        source = 'def «two words» /- nested /- x -/\n -/ := "abc"\n  f a a + 2'
        masked = align.lean_names._mask(source)
        tokens, lines = align.tokenize(source, masked)
        self.assertEqual(len(align.shape(masked)), len(tokens))
        self.assertIn("«two words»", tokens)
        self.assertEqual(lines[tokens.index("f")], 3)
        self.assertNotIn("abc", tokens)
        self.assertNotEqual(align.shape("f a + 2"), align.shape("g b + 3"))

    def test_recover_renamed_run_and_reject_inconsistent_edit(self):
        original = "f x x + " * 16
        other = "g y y + " * 16
        texts = {3: align.tokenize(other, other)}
        index = {align.shape(other): [("readable", 3, 0)]}
        hit, = align.matches("-- heading\n" + original, index, texts)
        self.assertEqual(hit["line"], 2)
        self.assertEqual(hit["changes"], {"f": "g", "x": "y"})
        self.assertEqual(list(align.matches(original.replace("x", "z", 1), index, texts)), [])
        self.assertEqual(list(align.matches(original, index, texts, "compact")), [])


class RetrievalTests(unittest.TestCase):
    def test_mine_statement_without_name_or_proof(self):
        src = "/- proof -/\n@[simp] lemma ab_x (a : A) : f (x := a) = a := by simp"
        self.assertEqual(list(match.statements(src)), [("ab_x", 2, "(a : A) : f (x := a) = a")])

    def test_blinding_and_independent_masking(self):
        row = dict(id=1, x=dict(text="(n : Nat) : n = n"), target=dict(text="(x : Int) : x = x"),
                   foil=dict(text="(x : Int) : x = 0"))
        self.assertEqual(match.hide(row["x"]["text"]), match.hide(row["target"]["text"]))
        jobs = match.jobs([row])
        self.assertEqual(len(jobs), 4)
        self.assertEqual({j["correct"] for j in jobs}, {"A", "B"})
        self.assertTrue(all("Nat" not in j["prompt"] for j in jobs if j["condition"] == "masked"))

    def test_log_odds_balance_the_orders_and_preserve_missing_values(self):
        item = dict(file=1, line=7, text="f α")
        row = dict(id=1, x=item, target=item, foil=dict(item, text="g β"))
        replies = []
        for job in match.jobs([row]):
            # Model favors B in both orders, but favors it more when B is the target.
            scores = {"A": -2, "B": -1} if job["correct"] == "A" else {"A": -4, "B": -1}
            if job["condition"] == "masked":
                scores.pop("A")
            replies.append(dict(job, run="test", answer="B", scores=scores))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            (path / "pairs.jsonl").write_text(json.dumps(row), encoding="utf-8")
            (path / "answers.jsonl").write_text("\n".join(map(json.dumps, replies)), encoding="utf-8")
            named, masked = match.score(path)
            self.assertEqual(named["stable"], "position")
            self.assertEqual(named["mean_log_odds"], 1)
            self.assertEqual(masked["mean_log_odds"], "")

    def test_two_orders(self):
        self.assertEqual(match.verdict("A", "B"), "target")
        self.assertEqual(match.verdict("B", "A"), "foil")
        self.assertEqual(match.verdict("B", "B"), "position")
        self.assertEqual(match.verdict("", "A"), "invalid")
        with tempfile.TemporaryDirectory() as tmp:
            for filename in ("pairs.jsonl", "answers.jsonl"):
                (Path(tmp) / filename).touch()
            with self.assertRaises(ValueError):
                list(match.score(Path(tmp)))


if __name__ == "__main__":
    unittest.main()
