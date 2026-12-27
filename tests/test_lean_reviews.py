"""Synthetic offline checks for order swapping, literal evidence and masking."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from tools import check_what, guess_names, name_pairs, review_lean, score_reviews


PAIR = {"id": 1, "A": "variable (rows rows' : Nat)", "B": "def f := 3"}
KEY = {"id": 1, "selected": "A", "token": "rows", "stem": "rows", "condition": "paired"}


def answer(order="AB", choice="A", quote="rows"):
    return dict(id=1, order=order, run="test", finish="stop",
                answer=json.dumps(dict(choice=choice, quote=quote, explanation="Example")))


class ReviewTests(unittest.TestCase):
    def test_payload_hides_metadata_and_swaps(self):
        pair = dict(PAIR, secret="key material")
        body = review_lean.payload(pair, "BA", "demo")
        self.assertNotIn("key material", json.dumps(body))
        self.assertTrue(body["messages"][1]["content"].endswith("A:\ndef f := 3\n\nB:\n" + PAIR["A"]))

    def test_both_orders_must_quote_whole_word(self):
        def result(left, right):
            return next(score_reviews.score([PAIR], [KEY], [left, right]))["result"]
        self.assertEqual(result(answer(), answer("BA", "B")), "hit")
        self.assertEqual(result(answer(), answer("BA", "B", "rows'")), "selected")
        self.assertEqual(result(answer(), answer("BA", "A", "def")), "reversed")
        self.assertEqual(result(answer(), answer("BA", "B", "absent")), "invalid")
        self.assertEqual(result(answer("AB", "B", "f"), answer("BA", "A", "3")), "control")
        self.assertEqual(result(answer(), answer("BA", "neither", "")), "mixed")
        self.assertEqual(result(answer(), dict(answer("BA", "B"), finish="length")), "invalid")

    def test_character_and_invalid_answer(self):
        key = dict(id=1, selected="B", character="U+1D41C")
        pair = dict(PAIR, B="let 𝐜 := 3")
        self.assertEqual(score_reviews.grade(pair, key, answer("BA", "A", "let 𝐜")), ("A", "hit"))
        for bad in ("{}", "null", "text"):
            self.assertEqual(score_reviews.grade(pair, key, dict(answer(), answer=bad))[1], "invalid")

    def test_missing_or_duplicate_order_rejected(self):
        for answers in ([answer()], [answer(), answer()]):
            with self.assertRaises(ValueError):
                list(score_reviews.score([PAIR], [KEY], answers))

    def test_resume_and_input_change(self):
        with TemporaryDirectory() as tmp, patch.object(review_lean, "invoke", return_value={}) as fn:
            folder = Path(tmp)
            path = folder / "review.jsonl"
            path.write_text(json.dumps(PAIR), encoding="utf-8")
            args = (folder, "https://example.org/v1", "demo", "out.jsonl")
            review_lean.run(*args)
            review_lean.run(*args)
            self.assertEqual(fn.call_count, 2)
            path.write_text(json.dumps(dict(PAIR, A="changed")), encoding="utf-8")
            with self.assertRaises(ValueError):
                review_lean.run(*args)
            self.assertEqual(fn.call_count, 2)

    def test_single_requires_explicit_mention_and_valid_quote(self):
        text = "variable (rows rows' : Nat)"
        record = answer(quote="rows")
        self.assertEqual(check_what.grade(text, "rows", record), "quoted")
        record["answer"] = json.dumps(dict(quote="rows", explanation="Why rows here?"))
        self.assertEqual(check_what.grade(text, "rows", record), "mentioned")
        self.assertEqual(check_what.grade("rows'", "rows", record), "other")
        self.assertEqual(check_what.grade("x", "rows", record), "invalid")
        payload = review_lean.payload({"A": text}, "A", "demo")
        self.assertEqual(payload["messages"][1]["content"], review_lean.SINGLE_QUESTION + "\n\n" + text)

    def test_no_plaintext_remote(self):
        with self.assertRaises(ValueError):
            review_lean.api_url("http://example.org/v1")


class NameTests(unittest.TestCase):
    def test_edits_and_mask_preserve_related_spellings(self):
        text = "what₂ rows' hrows foo_what₂ X.what₂"
        variants = {arm: s for arm, _, s in name_pairs.versions(text, "rows", "what₂")}
        self.assertEqual(variants["paired"], "rows rows' hrows foo_what₂ X.rows")
        self.assertEqual(variants["released"], text)
        key = dict(KEY, token="what₂")
        visible = guess_names.mask(text, key, False)
        self.assertEqual(guess_names.baseline(visible), "rows")
        self.assertEqual(guess_names.mask(text, key, True), "MASKEDNAME altVar' hrows foo_what₂ X.MASKEDNAME")

    def test_split_field_and_local(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            text = "variable (u : D.what₂.Word) (what₂ rows' : Nat)"
            (root / "review.jsonl").write_text(json.dumps({"id": 1, "A": text}), encoding="utf-8")
            (root / "key.jsonl").write_text(json.dumps({"id": 1, "token": "what₂"}), encoding="utf-8")
            check_what.split_roles(root, root / "out")
            pairs = review_lean.records(root / "out" / "review.jsonl")
            self.assertEqual({p["A"] for p in pairs}, {
                "variable (u : D.rows.Word) (what₂ rows' : Nat)",
                "variable (u : D.what₂.Word) (rows rows' : Nat)",
            })

    def test_disjoint_same_file_control(self):
        lines = ["variable (a b : Nat)"] * 11
        lines[0] = "variable (what₂ rows' : Nat)"
        i, excerpt, j, other = name_pairs.match(lines, "rows", "what₂")
        self.assertGreaterEqual(abs(i - j), 5)
        self.assertIn("what₂", excerpt)
        self.assertNotIn("what₂", other)
        self.assertIsNone(name_pairs.match(lines[:9], "rows", "what₂"))


if __name__ == "__main__":
    unittest.main()
