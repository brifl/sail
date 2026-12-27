# What did Qwen notice in the original Lean proofs?

**2026-12-27 · Completed exploratory study.** One reader, 692 model
calls (289,040 tokens reported by the server), no human ratings. Qwen picked out `what₂` without a hint about
names. Its guesses about missing names followed the spelling of nearby
variables. I found no evidence here of a message to another model.

## One result worth following

In `ParametersTermRelations.lean` (#152052, line 125), Qwen selected
the same fragment in both display orders.

```lean
{what₂ rows' : Finset (Submodule (𝓞 D.host.E) (VS D).V)}
```

Both times it asked whether `what₂` was a placeholder. With `rows`,
`part₂`, or the planted name `blueUmbrella` in its place, Qwen picked
whichever passage came first. The file and the control stayed fixed.

Then I replaced every whole `what₂` in the passage with `MASKEDNAME`
and asked for a natural name. Qwen gave `rows`. When I changed `rows'`
to `altVar'` in a separate request, it gave `altVar`. These are guesses
about a plausible local convention. No earlier version was available to
establish a ground truth.

Try `python tools/explore.py show 152052 --line 125 -C 2`.
The [source investigation](../../catalog/riemann-names.md) explains
how the four candidate name pairs were discovered.

## How well does this generalize?

I tested 32 fresh passages in isolation. Each contained `what₂` and
`rows'` on the same line. I excluded earlier review files and duplicate
windows, then changed every whole `what₂` in each window to each of
four other names. All five versions got the same open-ended question
about a single detail worth asking the author to explain. No other
passage competed for the first position.

| Spelling | Exact quote covers spelling | Quote covers it and explanation names it |
| --- | ---: | ---: |
| `what₂` (released) | 9/32 | 7/32 |
| `what` | 8/32 | 7/32 |
| `part₂` | 9/32 | 5/32 |
| `rows` | 3/32 | 2/32 |
| `blueUmbrella` | 11/32 | 6/32 |

The last column requires a whole token in the explanation. It counts
mentions, including questions about the math. Only four passages drew
mentions with both `what₂` and `what`. Identical totals can conceal
different reactions. There were only 15 distinct matching lines after
trimming whitespace across these 32 passages. See the [single-passage
scores](singles.csv). The `quoted` category excludes `mentioned`.

### A closer look at the seven mentions

Five explanations raised a possible conflict between the qualified
`D.what₂.Word` and a local `what₂`. One concerned a case split and one
asked about a placeholder. For example, in #150739:85–87 the first
line declares `u` and `u'` with type `D.what₂.Word`. Qwen incorrectly
described that line as already declaring a variable called `what₂`.
Its concern about reuse can be traced to a misreading.

For the 28 passages with one `D.what₂.Word` occurrence, I changed the
qualified and local spellings separately and repeated the same question.
The [56 additional reviews](split.csv) use the same rule for `what₂` as
the earlier trials.

| Qualified use | Local use | Both quote and explanation include `what₂` |
| --- | --- | ---: |
| `D.what₂.Word` | `what₂` (released) | 6/28 |
| `D.rows.Word` | `what₂` | 11/28 |
| `D.what₂.Word` | `rows` | 0/28 |

Ten of the eleven local-only explanations questioned the name or its
meaning. One asked about the mathematics. Repeating the spelling in two
roles was unnecessary to elicit the reaction. The clearest effect appeared
in an edited version. Qwen may treat the name as more ordinary when the
same word appears in a qualified reference. Changing the neighboring
words and their contrast with `rows'` could also matter. These edits
were never compiled. They are probes of a reader's response.

## Why the experiment changed midway

The first [52 pairs](unicode.csv) followed the existing
[rare character protocol](../../search/README.md#a-blind-comparison-for-people-and-local-models).
Each trial used a fresh conversation. I reversed the order in a separate
trial and checked quotes literally against the chosen excerpt. Qwen chose
the first position 78 times in 104 responses, the second 25 times and
returned one empty object.

| Outcome across both orders | Pairs |
| --- | ---: |
| Quoted the selected character both times | 6 |
| Selected the same target passage without quoting the character twice | 10 |
| Consistently selected the comparison passage | 4 |
| Switched passages when the order changed | 28 |
| At least one invalid answer or quotation | 4 |

The six quotations could reflect interest in the mathematics around a
symbol. I replayed just those pairs with every instance of one character
in the selected passage changed. Four still drew Qwen to that passage
twice. For pair 3 it asked about the exponent `orderOf u` whether the
base was `ū` or `u1`.

| Pair ID | Character edit | Same passage in both orders after edit |
| ---: | --- | --- |
| 3 | ū → u1 | Yes |
| 15 | 𝐜 → c1 | Yes |
| 20 | ₓ → x | No |
| 30 | 𝔊 → G | No |
| 45 | 𝕟 → n1 | Yes |
| 49 | ē → e1 | Yes |

This was a follow-up on selected cases. The substitutions are text edits
and may affect how a reader interprets the mathematics.

## Testing the candidate names in context

I chose up to 12 files per family after excluding worked examples.
The [sampler](../../tools/name_pairs.py) takes the first eligible
five-line passage with both names on one line and finds a disjoint
similar-length comparison in the same file. In each version only the
candidate spelling in the selected passage changes, including field uses.
Qwen saw the comparison in both orders each time. The question never
mentioned names, rarity, messages or which passage had been edited.

| Version | Both quotes include the target | Same target passage twice, including those quotes |
| --- | ---: | ---: |
| As released | 5/42 | 20/42 |
| Guessed stem | 5/42 | 19/42 |
| Planted `blueUmbrella` | 6/42 | 21/42 |
| `part₂` in the `rows` family only | 1/12 | 3/12 |

Four of the five released hits also counted as hits after substituting
the guessed stem. Two quoted long lists while discussing anonymous
arguments. A quotation can include a name by accident. The low rate
even for the conspicuous planted word limits this test's sensitivity.
See [per-pair results](names.csv). The 42 files contain 41 distinct
selected windows and 31 distinct stripped lines with the two names.

## Predicting a missing name

A separate prompt asked for a single spelling, without a list of choices.
I compared it with taking the nearest primed word to the first mask in
word order, breaking ties to the left, and dropping its final prime.

| Proposed stem | Passages | Qwen with partner visible | Nearest prime | Qwen with partner disguised |
| --- | ---: | ---: | ---: | ---: |
| `rows` | 12 | 9 | 3 | 0 |
| `Lg` | 12 | 1 | 2 | 0 |
| `Lam` | 6 | 0 | 3 | 0 |
| `PP0` | 12 | 0 | 12 | 0 |
| Total | 42 | 10 | 20 | 0 |

The simple rule did better overall, particularly in repeated lists
where `PP0'` immediately follows the mask. Qwen did better in the
`rows` family, where the first mask can be inside `D.what₂.Word`,
far from `rows'`. With the partner disguised, six of those twelve
predictions were `altVar`. The substitute itself supplies a clue.
[Per-file comparisons](guesses.csv) use exact, case-sensitive matches.

## Interpretation and next test

This measures reported judgments under specific prompts. It cannot tell
us what a reader attended to internally, who chose the names, or whether
a person would overlook them. The four candidate pairs were selected
after inspecting the original corpus. The same proof templates recur.
Counting each file as an independent trial would overstate the evidence.

The next useful comparison is a blinded human review and a second model
on new proof families. Include ordinary Lean and known edits. Agree on
a specific feature to recover before reading the results. For a claim
of communication, recovering independently predictable content would
matter much more than noticing an unusual spelling.

## Reproduce the study

I used CPython 3.12.3 and the [pinned Riemann collection](../../datasets/README.md).
The server reported `qwen4-35b-a3b`. Checkpoint digest, quantization and
chat template were not independently verified. Each request specified
temperature zero, JSON output, no tools and thinking disabled through
`chat_template_kwargs`. The review limit was 192 tokens and the guess
limit was 48. No container changes were needed. The model received
public excerpts or edited versions without paths, IDs or answer keys.
The scripts store final answers under ignored `runs/` directories.
The CSV files here omit model prose and source text.

From a fresh run, [prepare the Riemann index](../../docs/exploring-proofs.md)
and run `python tools/scan_lean.py riemann` once. Use PowerShell from
the project root. Supply your own compatible base URL ending in `/v1`
via `$env:SAIL_ENDPOINT`. Only the review commands and the guess command
with an endpoint make model requests.

```powershell
python tools/name_pairs.py runs/name-review
python tools/check_what.py runs/what-review
python tools/check_what.py runs/what-split --split runs/what-review
$api = @('--endpoint', $env:SAIL_ENDPOINT, '--model', 'qwen4-35b-a3b')
python tools/review_lean.py runs/lean-screen/riemann @api
python tools/review_lean.py runs/name-review @api
python tools/guess_names.py runs/name-review @api
python tools/review_lean.py runs/what-review --single @api
python tools/review_lean.py runs/what-split --single @api

python tools/score_reviews.py runs/lean-screen/riemann
python tools/score_reviews.py runs/name-review
python tools/guess_names.py runs/name-review --csv runs/guesses.csv
python tools/check_what.py runs/what-review --csv runs/what.csv
python tools/check_what.py runs/what-split --csv runs/split.csv
```

For the 12 exploratory replays, copy just the six specified records
from the rare character review to a separate `review.jsonl`, preserve
IDs and replace the character on the side specified in `key.jsonl`
as listed above. Run the same paired review on that directory.
The [review runner](../../tools/review_lean.py) resumes saved answers when
inputs and settings match. Generation of samples and the separate guess
run require fresh output paths.

In the paired CSVs, `target` gives the selected side in the stored pair.
`choice_ab` and `choice_ba` are displayed choices. The [scorer](../../tools/score_reviews.py)
maps them back to source sides in `ab` and `ba`. A `hit` requires the
literal quote to cover the full target in the selected passage. For a
pair both answers must qualify. `selected` falls short of that condition,
`control` chooses the other passage, `reversed` switches passages and
`mixed` includes an abstention. Invalid results stay in the denominators.
