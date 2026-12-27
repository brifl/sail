"""Static name extraction on synthetic text. No Lean installation required."""

import unittest

from tools.lean_names import scan_names


class LeanNamesTests(unittest.TestCase):
    def test_declarations_groups_and_nested_quantifiers(self):
        source = """variable {α : Type} [Inhabited α]
private theorem A.lemma₁.{u} (x x' : α)
    (h : ∀ z, P z) [inst : C x] : ∃! y, P y := by
  exact proof (x : α)
instance (priority := 90) myInst [D α] : E α := e
example (a : α) : α := a
"""
        self.assertEqual(list(scan_names(source)), [
            (1, "binder", "α"),
            (2, "decl", "A.lemma₁"), (2, "binder", "x"), (2, "binder", "x'"),
            (3, "binder", "h"), (3, "binder", "z"), (3, "binder", "inst"),
            (3, "binder", "y"),
            (5, "decl", "myInst"),
            (6, "binder", "a"),
        ])

    def test_locals_patterns_and_lambda(self):
        source = """intro a _ b
obtain ⟨c, ⟨_, h⟩, rfl⟩ := hc
let f := fun x _ (y : T) => g x y
have h' : P := by exact p
have : Q := q
let rec aux (n : Nat) := n
"""
        self.assertEqual(list(scan_names(source)), [
            (1, "local", "a"), (1, "local", "b"),
            (2, "local", "c"), (2, "local", "h"),
            (3, "local", "f"), (3, "binder", "x"), (3, "binder", "y"),
            (4, "local", "h'"),
            (6, "local", "aux"), (6, "binder", "n"),
        ])

    def test_comments_literals_and_quoted_names(self):
        source = r'''/- def fake /- let hidden -/
fun wrong => wrong -/
def «fun -- /-» := "intro \" bad" -- lemma fake
#check r#"raw " have ignored"#
#check '"'
theorem /- split
  across lines -/ actual : P := proof
-- intro bad'''
        self.assertEqual(list(scan_names(source)), [
            (3, "decl", "«fun -- /-»"), (7, "decl", "actual"),
        ])

    def test_do_not_collect_tactics_witnesses_or_ascriptions(self):
        source = """intro
  exact foo
intro -- no name
  simp only [lemma_one]
exists witness
exists f x, g y
exact Foo.intro (x : Nat)
#check (f (a : α) : β)
"""
        self.assertEqual(list(scan_names(source)), [])

    def test_same_name_repeated_across_scopes(self):
        source = "def id₁ := fun x => x\ndef id₂ := fun x => x"
        self.assertEqual(list(scan_names(source)), [
            (1, "decl", "id₁"), (1, "binder", "x"),
            (2, "decl", "id₂"), (2, "binder", "x"),
        ])

    def test_suffices_distinguishes_named_hypotheses_from_goals(self):
        source = "suffices P x from h\nsuffices (Q x) from h\nsuffices h : P x by exact h"
        self.assertEqual(list(scan_names(source)), [(3, "local", "h")])

    def test_unclosed_comment_does_not_invent_bindings(self):
        self.assertEqual(list(scan_names("def foo := 1 /- intro fake")), [(1, "decl", "foo")])
