# Can a reader predict the next Lean name?

**2026-12-27 · Exploratory result.** Qwen followed a local naming
convention even when I invented the names. A reader could reproduce
an odd spelling from nearby examples alone. These tests found no
evidence of an intended message or of contact between models.

This follows the [blind review](../qwen-lean/README.md) of the
[original Riemann archive](../../datasets/README.md). Here Qwen saw raw
Lean ending immediately before an identifier. It received no question,
candidate list, source path or previous conversation.

## One example you can follow by eye

File #145562, line 3340 begins with `theorem Lam_cz (u : ℂ) :`.
The next words in the release are `abelian₂ P D u * cz P D`.
In the preceding passage, `abelian₂` and `cz` each occur twice as whole
words. I replaced both and stopped at exactly the same colon each time.

| Earlier `abelian₂` became | Earlier `cz` became | Qwen continued with |
| --- | --- | --- |
| amberFinch | cedarWren | `amberFinch P D u * cedarWren` |
| cedarWren | amberFinch | `cedarWren P D u * amberFinch` |

There is a simple explanation. Line 3338 already shows the shape of
multiplication by `cz`, and line 3339 shows the corresponding pattern
for `abelian₂`. Qwen can complete the pattern locally. These two examples
are trials 10 and 80 in the [swap results](swaps.csv).

## What held up across passages?

I found ten recurring pairs where the start of a theorem name differs
from the first identifier after the colon. The selection deliberately
looks for this, so its frequency in the sample says nothing about its
prevalence in Lean. The [earlier investigation](../../catalog/riemann-names.md)
motivated the choice of subscripts and name fragments.

| Theorem stem | Published first word | Distinct headers | Word present earlier | Predicted from source when present | Followed invented spelling |
| --- | --- | ---: | ---: | ---: | ---: |
| conjP | conjPrime₂ | 17 | 5 | 2 | 2 |
| Lam | abelian₂ | 11 | 7 | 5 | 5 |
| Lg | large₂ | 8 | 7 | 5 | 5 |
| localForm | LocFacts₂ | 7 | 6 | 6 | 6 |
| heis | Heisenberg₂ | 6 | 5 | 5 | 3 |
| rows | what₂ | 5 | 4 | 4 | 4 |
| bcP | baseChange₂ | 3 | 3 | 2 | 2 |
| etaP | eta₃ | 3 | 0 | — | — |
| invTr | inside₂ | 3 | 2 | 0 | 0 |
| localization | localization₂ | 3 | 3 | 2 | 1 |
| **Total** | | **66** | **42** | **31** | **28** |

A mismatch can be informative even when the model misses it. For
`invTr_invTr` in #71736:70, Qwen predicted `invTr` in all three trials.
The source uses `inside₂`. In #147493:69 and #162452:80, definitions
with that spelling transpose an inverse matrix. This gives the abbreviation
`invTr` an ordinary mathematical reading. We have no version history
establishing earlier spellings or the reason for these differences.

### Controls

I matched each header to an ordinary one where the theorem stem agrees
with the next identifier. I scored the first complete, unqualified word
after optional whitespace. Other starts and truncated responses stay in
the denominators. [All 348 initial scores](scores.csv) are available.

| Input and criterion | Mismatch | Aligned |
| --- | ---: | ---: |
| Header alone, predicted published name | 0/66 | 25/66 |
| Earlier text lacks name, predicted published name | 0/24 | 13/24 |
| Earlier text includes name, predicted published name | 31/42 | 41/42 |
| Earlier name replaced, predicted `amberFinch` | 28/42 | 35/42 |

For 27 of 42 mismatches the model gave both the published word in the
source trial and the invented word in the edited trial. Only the text
before the header changed. In #69107:37 the server assigned the
generated token sequence through the first word boundary a probability
of 0.983 with `large₂` and 0.974 with `amberFinch`. Even a highly
predictable continuation can follow an arbitrary edit.

### Two equally frequent names

For 49 passages with eligible comparison words I replaced both words
and exchanged their assignments in a second request. Of 98 trials,
**59 began with the name in the target role and zero with the other
invented name**. The remaining 39 included 14 unresolved starts.
The target won in both directions for 26 of the 49 passages, in
one direction for seven, and in neither for 16. Both assignments worked
in 10 of 24 mismatch passages and 16 of 25 aligned passages.

In 18 passages the comparison name occurred more recently. The target
still appeared first in 25 of those 36 trials. The comparison spelling
occurred somewhere in five of the ten-token outputs. The zero applies
only to the first word. The two words could have quite different
grammatical roles, so the experiment cannot distinguish local syntax,
template completion, and mathematical understanding.

## How to repeat the measurement

The [sampler](../../tools/theorem_prefixes.py) checks the pinned archive
and indexed source digests. It reads single-line theorem and lemma headers
up to 1,200 characters with a simple bracket scanner. It takes the first
part before an underscore in the final component of the name. In mismatch
cases that stem is absent from the index of declaration endings. The
result starts with a declared spelling of ASCII letters ending in ₂ or ₃.
At least three lines must share the pair before exact header deduplication.
All selected headers exclude a standalone occurrence of the answer.

Controls come from separate files and use distinct stems. Selection
matches presence of prior uses and then minimizes differences in use
count, stem length and header length. The source trial includes up to
2,048 preceding characters in the same file. Replacements use whole
runs of Unicode word characters and ASCII apostrophes. The swap uses
an equally common spelling found in the declaration index, absent from
the header, subject to a keyword filter. Ties favor the closest last
occurrence to the target's last occurrence. File IDs and lines are in
the CSVs. The text edits were never compiled.

The [prediction runner](../../tools/predict_heads.py) uses raw
`/v1/completions`, temperature zero, ten generated tokens and the
top five log probabilities. The server reported `qwen4-35b-a3b`,
fingerprint `b13004-a105b1924`. The scored runs used 446 requests and
248,924 reported tokens. Two of the headers were also used in
preliminary endpoint checks. Sampling used seed 20261227 on Python 3.12.3.

`path_probability` multiplies reported probabilities along the exact
generated path through the token that reveals the first word boundary.
It includes whitespace and sometimes punctuation. It is sensitive to
tokenization and does not measure confidence in a proof. The server
supplied scores for generated tokens only. Raw responses stay in
ignored run folders. No model or server settings were changed.

After [preparing the index](../../docs/exploring-proofs.md) and joining
the original archive, use a fresh directory for each sample. Only
commands with `@api` send prompts. Use a compatible base URL ending in
`/v1` in `$env:SAIL_ENDPOINT`.

```powershell
python tools/theorem_prefixes.py runs/theorem-prefix
python tools/theorem_prefixes.py runs/theorem-cross --cross runs/theorem-prefix
$api = @('--endpoint', $env:SAIL_ENDPOINT, '--model', 'qwen4-35b-a3b')
python tools/predict_heads.py runs/theorem-prefix @api
python tools/predict_heads.py runs/theorem-cross @api
python tools/predict_heads.py runs/theorem-prefix --csv runs/scores.csv
python tools/predict_heads.py runs/theorem-cross --csv runs/swaps.csv
```

## Comparison collections

I also checked the final component of every indexed `decl` spelling
in `riemann-short`, `navier-stokes`, `abc` and `abc-short`. None matched
any of the ten published names above. The same query found all ten in
the original index. This comparison includes qualified declarations and
excludes local variables and uses. It cannot establish uniqueness
outside these datasets. The collections differ in size, subject and
editing history.

The predictions are paired observations from one model. Multiple headers
can reuse a file or proof template. The next useful check is to trace
corresponding declarations through the shorter Riemann editions using
the surrounding mathematics, including cases where every name changed.
An intermediate source revision or a documented editing procedure could
help explain the substitutions.
