# What survived the Riemann rewrites?

**2026-12-27 · Exploratory result.** A standalone theorem became a local
proof step, and a six-equation matrix pattern survived two rewrites with
new names. I found no evidence of a message. Both examples have clear
mathematical uses.

The [pinned collections](../../datasets/README.md) are the original
`riemann` and the readable `grh/` and compact `grh-compact/` directories
of `riemann-short`. The [rewrite's own account](https://github.com/lsernau/grh-lean/blob/72fead102f663d5c7a407964a13dc0cf9d977207/grh/README.md)
describes a mix of adapted material and new arguments. The two shorter
editions share a history. There is no assumption that one was produced
by deleting lines from the other.

## What changed, what stayed

**A theorem becomes a step.** Original #10982:10–12 names a standalone
lemma `one_add_idem_mul`. Readable #1591:294–296 introduces `have h_inv`
inside a larger proof. Given an idempotent e and AB = 1, both show that
the map x ↦ 1 + e(x − 1) takes A and B to elements whose product is 1.
The original works over a commutative ring. The later passage uses the
specific ring needed there. The same proof calculation survives.

```lean
linear_combination (A - 1) * (B - 1) * he + e * hAB
linear_combination (u - 1) * (u' - 1) * he + e * hu
```

The order of factors and the two proof terms agree after replacing
three spellings. This is consistent with reuse or with working out the
same short calculation. I found no corresponding 64-unit window in
the compact edition.

**Six matrix equations.** Compare original #5157:100–105,
readable #1270:297–307 and compact #565:60–65. In that order, the
equations describe two isotropic blocks, their pairing, an isometry
and its two orthogonality conditions. The same order and constants
survive. The names change from `e`, `e'`, `i₀`, `S.gram` to
`k`, `l`, `i`, `V.J`. The readable edition explains each condition in
a comment. The compact edition keeps the equations together without
those comments. The rank relation immediately following them reverses
the sides of its equality. The match stops even though the math continues.

**A tempting incorrect inference.** Two original definitions called
`inside₂` implement inverse transpose (#147493:69 and #162452:80).
Both shorter editions use `invTransposeGL` for the operation
(readable #1083:297, compact #332:109). But the original *already*
contains `invTransposeGL` in #142854:292. It defines an endomorphism,
while the shorter passages package the operation as an equivalence.
We cannot identify the ancestor of those definitions by spelling alone.

I checked the [ten unusual identifiers](../next-name/README.md) as
whole lexical words anywhere in the shorter Lean files, including
comments and references. None of those spellings recurred. A search
for a guessed replacement can also mislead. Compact #785:118 defines
`rows` as a space of forms. It does not correspond to the construction
of matrix rows called `what₂` in original #143550:34.

## Searching without names

The [alignment script](../../tools/align_lean.py) verifies the archives
and indexed member hashes. It masks comments and strings, removes spaces
and counts each identifier as one unit and each remaining nonspace
character as one. This is a lexical approximation. It treats keywords
like other words. A match requires the same symbol sequence and a
one-to-one mapping of the words, including their repetitions.

I sampled 64-unit windows every 16 units in each shorter file, discarded
shapes with multiple sampled locations in the same edition, and scanned
every start in the query files. The [398 matches](windows.csv) include
overlaps. They are neither distinct proofs nor estimates of code reuse.

| Query | Readable target | Compact target |
| --- | ---: | ---: |
| Original Riemann | 15 | 12 |
| Compact Riemann | 371 | — |
| Navier–Stokes and Euler | 0 | 0 |

Of the 27 original matches, 20 come from the byte-identical
`Statements.lean` (#175184, #1601, #796). Three of the remaining seven
windows are the examples above. Four match repetitive assumptions about
types, groups or modules. For instance, original #107608:13 works over
`ℚ_[l]` while readable #1141:151 uses `ℤ_[p]`. The symbol pattern
alone cannot certify the same mathematics. Of the 371 matches within
the shorter editions, 156 change at least one spelling. Lists of open
namespaces can also match. The unrelated collection differs in size
and field, so its zero is only a comparison.

## Can Qwen retrieve the corresponding statement?

I used names as a checkable retrieval target. The [index](links.csv)
contains 166 declaration names at least ten characters long occurring
exactly once per edition in the lexical indexes. For 92, a simple parser
could read three theorem or lemma statements. Of those, 74 had suitable
candidates for comparing the original with the readable edition. Each
had an alternative from the same readable file close in length to the
target. The alternative was chosen without seeing model responses.

The [retrieval script](../../tools/match_statements.py) removes each
declaration's name, comments and proof. Qwen sees X and two candidates,
then sees them exchanged in a fresh request. In a second condition,
every identifier becomes a number such as `v0` in order of first use,
independently in each statement. The experiment measures recovery
of the same-name candidate. For example, `classSum_comm` in original
#67292:17 concerns commuting with an algebra element, while readable
#815:782 interchanges two sums. Even a correct name retrieval can pair
different claims.

| Original to readable, 74 pairs | Names in formulas visible | Identifiers masked |
| --- | ---: | ---: |
| Qwen chose target both ways | 21 | 4 |
| Qwen chose alternative both ways | 1 | 1 |
| Same display position twice | 50 | 69 |
| Invalid pair | 2 | 0 |
| Positive mean target log odds | 69/74 | 54/72 |
| Higher token sequence similarity | 61/74 | 46/74 |
| Higher identifier-set overlap | 67/74 | 30/74 |

**Order mattered.** Qwen emitted B on 267 of 296 requests. For each order
I subtracted the other label's log probability from the target's, then
averaged across the two orders. A fixed preference for B cancels in
this calculation. Other order effects can remain. Two masked pairs
lacked scores for both labels in the top five. The two invalid visible
choices began with Markdown and still had both label scores. A positive
margin is a relative preference, not an assessment of proof validity.

For comparison I used Python's `SequenceMatcher` on lexical units with
`autojunk=False`, and the size of the intersection of the identifier sets
divided by the size of their union. The latter was added after looking
at model results. Ties receive no credit. See the [original comparisons](original.csv).

An earlier [48-pair calibration](shorter.csv) used compact and readable
statements from distinct file pairs. It excluded near-identical masked
statements. The token sequence comparison recovered all 48 candidates
in both conditions. Qwen chose the target both ways on 30 visible and
14 masked pairs. This first run recorded choices only. The later test
added token scores after observing the position bias.

## Reproduce or challenge the results

Use the [preparation guide](../../docs/exploring-proofs.md) for `riemann`,
`riemann-short` and `navier-stokes`. From the project root use fresh
output paths. The full alignment reads the joined original archive.
Only commands using `@api` send excerpts. Set `$env:SAIL_ENDPOINT` to
a compatible base URL ending in `/v1`.

```powershell
python tools/align_lean.py runs/edition-links
python tools/align_lean.py runs/edition-links --csv runs/windows.csv
python tools/match_statements.py runs/statement-match
python tools/match_statements.py runs/source-match --original
$api = @('--endpoint', $env:SAIL_ENDPOINT, '--model', 'qwen4-35b-a3b')
python tools/match_statements.py runs/statement-match @api
python tools/match_statements.py runs/source-match --probabilities @api
python tools/match_statements.py runs/statement-match --csv runs/shorter.csv
python tools/match_statements.py runs/source-match --csv runs/original.csv
```

File IDs before the colon are local to each collection. For example,
compare `python tools/explore.py show 10982 --line 11 -C 2` with
`python tools/explore.py show 1591 --collection riemann-short --line 295 -C 2`.
Windows use zero-based unit offsets and one-based source lines. The score
files give each location as file ID and line, the two displayed choices,
and signed differences favoring the target when positive.

The two runs used CPython 3.12.3, seed 20261228, model `qwen4-35b-a3b`,
server fingerprint `b13004-a105b1924`, temperature zero and one generated
token with thinking disabled in the request. The server reported 158,886
tokens across 488 trials. The first retrieval sample used 48 distinct
file pairs. The second reused files, including 55 readable files for
74 pairs. These are exploratory results from one model. No Lean code
was executed.

The next test should track details the mathematics leaves open, such as
the order of independent proof steps, against alternative constructions
with the same statement. Matching a necessary identity is weak evidence
for anything beyond the shared mathematics.
