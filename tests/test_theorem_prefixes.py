"""Checks for the raw continuation experiment, with synthetic Lean text."""

import json
import math
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import MagicMock, patch

from tools import predict_heads as predict, theorem_prefixes as prefixes


class SelectionTests(unittest.TestCase):
    def test_uses_conclusion_after_nested_binders(self):
        s = "@[simp] theorem NS.aB_mul (h : (f (a : T)) = b) : gamma₂ x = x := by"
        self.assertEqual(list(prefixes.parse(s)), [("aB", "gamma₂", s.split(" gamma₂")[0])])

    def test_exclusions(self):
        for line in ("def aa_b : gamma₂ := 1", "theorem aa_b : NS.gamma₂ x",
                     "theorem a_b : gamma₂ x", "theorem aa_b (x : y : gamma₂ x",
                     'theorem aa_b : "str"', "theorem aa_b : (gamma₂ x) = x"):
            self.assertEqual(list(prefixes.parse(line)), [])

    def test_pairing_preserves_exposure_and_deduplicates_headers(self):
        case = dict(file_id=1, line=2, stem="old", head="fresh₂", prefix="theorem old_eq :", prior=1)
        normal = dict(file_id=2, line=2, stem="val", head="val", prefix="theorem val_eq :", prior=1)
        pool = [dict(normal, prior=0, file_id=3), normal]
        pairs = list(prefixes.select({("old", "fresh₂"): [case] * 3}, pool))
        self.assertEqual([p["file_id"] for p in pairs], [1, 2])
        self.assertEqual(list(prefixes.select({("old", "fresh₂"): [case] * 2}, pool)), [])

    def test_peer_matches_frequency_and_avoids_header_names(self):
        header = "theorem old_mul (xx : X) :"
        item = dict(head="new₂", stem="old", prior=2, prefix=header,
                    prompt="zz yy new₂ zz new₂ yy xx xx aa\n" + header)
        self.assertEqual(prefixes.peer(item, {"xx", "yy", "aa"}), "yy")
        self.assertIsNone(prefixes.peer(item, {"xx", "aa", "new₂"}))

    def test_edit_only_earlier_whole_words(self):
        lines = ["def fresh₂ := 1", "def fresh₂_mul := 1", "theorem old_eq : fresh₂ = 1 := rfl"]
        case = dict(file_id=1, line=3, stem="old", head="fresh₂", prefix="theorem old_eq :", prior=1)
        with patch.object(prefixes.explore, "source_lines", return_value=lines):
            jobs = list(prefixes.trials(MagicMock(), [case]))
        self.assertEqual([j["arm"] for j in jobs], ["header", "source", "plant"])
        self.assertEqual(jobs[-1]["prompt"], "def amberFinch := 1\ndef fresh₂_mul := 1\ntheorem old_eq :")


class PredictionTests(unittest.TestCase):
    @staticmethod
    def tokens(*parts):
        return [dict(bytes=list(b), logprob=math.log(0.5)) for b in parts]

    def test_split_codepoint_and_boundary_in_probability(self):
        sub = "₂".encode()
        data = self.tokens(b"\n", b" what", sub[:1], sub[1:], b" (", b"x")
        self.assertEqual(predict.initial_name(data), ("what₂", 0.5**5))

    def test_prefix_is_not_a_complete_name(self):
        for raw in (b" rows", b" (rows x)", b" rows.def ", b" + rows "):
            self.assertEqual(predict.initial_name(self.tokens(raw)), ("", None))
        self.assertEqual(predict.initial_name(self.tokens(b" rows", b"' "))[0], "rows'")

    def test_later_foil_does_not_count_as_initial(self):
        job = dict(id=1, target="amberFinch", foil="cedarWren", prompt="amberFinch cedarWren",
                   group="mismatch", file_id=2, line=3, stem="old", head="new₂", prior=1,
                   arm="swap", pair=1, peer="someName")
        reply = dict(id=1, run="test", tokens=self.tokens(b" amberFinch", b" * cedarWren"))
        with patch.object(predict, "records", side_effect=[[job], [reply]]):
            row, = predict.scores(Path("."))
        self.assertEqual((row["result"], row["foil_any"], row["target_last"]), ("target", 1, 0))

    def test_incomplete_data_rejected(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            (folder / "prompts.jsonl").write_text(json.dumps(dict(id=1)), encoding="utf-8")
            (folder / "responses.jsonl").touch()
            with self.assertRaises(ValueError):
                list(predict.scores(folder))


if __name__ == "__main__":
    unittest.main()
