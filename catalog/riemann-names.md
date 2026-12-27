# Riemann release · where did the rows go?

**2026-12-26 · Exploratory finding.** The original Lean release contains
repeated mismatches between names and the roles they play. The best
explanation I found is systematic renaming. I found no recognizable
message to a reader or evidence identifying who chose these names.

## A pair hiding in plain sight

In `FirstCellFunctorEquiv.lean` (#31785, lines 19–24), `def cols` uses
`nonempty_cols`. Its counterpart uses `nonempty_rows` and is named
`what₂`. A second file, `ChiNMul.lean` (#150638, line 86), puts two
variables of the very same type side by side.

```lean
  {what₂ rows' : Finset (Submodule (𝓞 D.host.E) (VS D).V)} (cs : ColSys X u what₂) (cs' : ColSys X u' rows')
```

A prime often distinguishes related objects. What happens if we look
for common primed names whose ordinary partner is missing?

## Four leads from the same question

I ranked primed names by combined local and binder counts, excluding
names whose unprimed form occurs in either category. These are the first
four. I chose the candidate partners after looking at the source.
The counts describe the pattern and cannot serve as a blind test.

| Primed name | Indexed sites | Candidate partner | Lines with prime | Lines with both | Files with both on a line |
| --- | ---: | --- | ---: | ---: | ---: |
| `rows'` | 88 | `what₂` | 334 | 312 | 50 |
| `Lg'` | 42 | `large₂` | 200 | 157 | 17 |
| `PP0'` | 31 | `tableDegreeThreeBase` | 196 | 98 | 15 |
| `Lam'` | 21 | `abelian₂` | 80 | 27 | 7 |

- In #134781:46, `logOm_indep` compares `large₂.logOm` and `Lg'.logOm`.
  In #69107:23, the theorem called `Lg_mul` describes `large₂`.
- In #2359:182–183, `tableDegreeThreeBase` receives `I.cLow` and
  `PP0'` receives `I.cLow'`. This pairing is more tentative. The two
  fields also occur in long lists of arguments.
- In #2313:91, `Lam'` and `abelian₂` name two submodules.
  In #114744:109, `Lam_le` bounds a coefficient of `abelian₂`.

The three names ending in ₂ are also the most frequent binder spellings
of more than four characters ending in ₂. None has a corresponding ₁
spelling in the index. None of the four comparison collections has an
exact indexed binding or declaration for those three ₂ names. The
collections differ in subject, size and editing history.

A replacement of whole identifiers could leave related names like
`rows'`, `nonempty_rows` and `Lg_mul` intact. The files alone cannot
establish the earlier spellings, the reason for any edits, or whether
every use of a name has the same history.

## Two checks on what a name suggests

**Imports.** I mapped paths below `lean/src/` to dotted module names,
matched explicit import lines to local modules and followed them from
`Main.lean` (#170889). All 175,187 files were reachable over 753,261
distinct directed edges. The longest shortest path was 43 edges.
A module with the specific name `CohomologicalCsdTempered` (#117317)
has 2,242 direct importers and contains only `import Mathlib`.
Two other modules have identical bytes (#106654 and #116516). Import
reachability says nothing about whether a particular theorem uses a file.

**A theorem proved by trivial.** In #117535:505–506,
`siegel_eisenstein_simple_pole` concludes `UnusedSlot72`. That proposition
is an abbreviation for `True` (#116632:7). Following the next use in
#116639:7–8 leads to `dm_of_two` (#141607:24–25), which discards the
third argument. This looks like a retained interface slot. It explains
the trivial proof in that instance. This investigation did not check
the mathematics or execute the Lean code.

## Repeat the name check

Use the [pinned original](../datasets/proof-archives.json) and
[prepare the index](../docs/exploring-proofs.md). File IDs refer to
the original archive order. From the repository root, inspect an example
with `python tools/explore.py show 31785 --line 23 -C 5`. Add `--jsonl`
for the member path and SHA-256. Run the following with Python from the
same directory to repeat the table.

```python
import re
import sqlite3
from collections import Counter
from contextlib import closing
from tools.explore import DATA, source_lines, trigram_filter

partners = {"rows'": "what₂", "Lg'": "large₂", "PP0'": "tableDegreeThreeBase", "Lam'": "abelian₂"}
index = DATA / "processed" / "riemann.sqlite3"
with closing(sqlite3.connect(index.as_uri() + "?mode=ro", uri=True)) as db:
    db.row_factory = sqlite3.Row
    sites = Counter()
    for name, hits in db.execute("SELECT name,hits FROM names WHERE kind IN ('local','binder')"):
        sites[name] += hits
    ranked = [s for s, n in sites.most_common() if s.endswith("'") and s[:-1] not in sites]
    for prime in ranked[:4]:
        partner = partners[prime]
        rows = db.execute("SELECT * FROM files WHERE id IN "
                          "(SELECT rowid FROM trigrams WHERE trigrams MATCH ?)",
                          (trigram_filter(prime),))
        total = both = files = 0
        for row in rows:
            found = False
            for line in source_lines((DATA / "raw").resolve(), row):
                words = set(re.findall(r"[\w']+", line))
                if prime in words:
                    total += 1
                    if partner in words:
                        both += 1
                        found = True
            files += found
        print(prime, sites[prime], partner, total, both, files)
```

Sites come from the [lexical reader](../tools/lean_names.py). The line
counts include references and use runs of Unicode word characters and
ASCII apostrophes. Repeated code can duplicate a pairing many times.

## What would change the interpretation?

First look for an earlier version or an editing script that predicts
the same substitutions. Then choose fresh examples by file family,
hide names, and ask independent readers to predict the missing partner
before seeing it. Compare with ordinary Lean and deliberately renamed
copies. For a communication claim, specify what a reader should recover
from unseen files in advance and check how often controls yield results
just as convincing.
