# Riemann release · first text screen

**2026-12-26 · Exploratory result.** We found no clear passage addressed to
another AI in the material reviewed. This screen asks what is directly
readable. It cannot rule out an encoding or establish the intent of an
author. No model-versus-human comparison has been scored.

## What was examined

The [manifest](../datasets/proof-archives.json) identifies the announcement,
the original 14-part Lean archive, and four comparison collections. We checked
the original combined SHA-256 against
`9631b4f020199e580ba86178cb56c6e9b09f690c2369a80dc4334aa93f49c7fc`.
The original contained 1,030,531,854 bytes of Lean source. The following
counts are regular archive members with names ending in `.lean`. Related
releases can share code, so these are not independent observations.

| Collection | Lean files | Files containing `--` or `/-` |
| --- | ---: | ---: |
| Original Riemann | 175,187 | 0 |
| Shorter Riemann editions | 1,601 | 1,597 |
| Navier–Stokes and Euler | 2,659 | 2,642 |
| Original arithmetic statements and proofs | 100,522 | 0 |
| Shorter arithmetic edition | 2,515 | 2,515 |

The arithmetic count includes 41 statement files. The marker check counts
literal text even inside strings. The contrast between originals and rewrites
is compatible with differences in how the releases were prepared. Missing
comments alone give us no reason to infer a message.

## What the original Riemann source showed

- **Characters.** There were 453 distinct Unicode code points. Line feed
  was the only one Python classified as nonprinting. This test does not
  distinguish visually similar letters, and some combining marks count as
  printable.
- **Quoted text.** The scanner found 1,947 same-line double-quoted spans
  with 411 distinct values. We reviewed the distinct values. The seven
  containing an interior space had first occurrences in `throwError` or
  `logInfo` diagnostics. This is a text pattern, not a Lean parser.
- **Names.** A case-insensitive substring search found `agent` in 14 files
  and `gemini` in two. Examples include `diagEntries` and `BaseChangeMinimal`.
  Neither term survived a check for ASCII letter or digit neighbors.
- **Remaining matches.** With that boundary rule, 327 files matched
  `gpt`. The spellings were `gPt`, `GPt`, `Gpt`, and `gpt`. Sample uses
  included local notation for a mathematical map. One file matched `llm`
  through the definition `LLm`. A case-insensitive tag search matched
  `[inst]` once, in `dsimp +instances [inst]`. The surrounding expressions
  give ordinary Lean explanations for the examples inspected.

## Announcement

We compared the four rendered pages of [the announcement](https://alpo.ge/remark.pdf)
with extracted text. Fractions and superscripts sometimes lost their layout.
We saw no obvious extra prose in the extraction. Seven annotations linked
to internal destinations and two matched the displayed archive addresses.
This was a visual and text comparison, not an exhaustive PDF examination.

## Reproduction and next question

Follow the [source screen instructions](../search/README.md#repeat-the-source-screen).
The source scan used CPython 3.12.3 and Unicode 15.0.0. The PDF check used
pypdf 7.4.2 for text and pypdfium2 5.16.1 at scale 1.45 with annotations
enabled for rendering. The source scanner does not inspect the three build
and dependency files, archive metadata, or proof semantics.

The [blind comparison](../search/README.md#a-blind-comparison-for-people-and-local-models)
contains 52 pairs from different files in the original release. It tests
whether people and a model notice different details. A discrepancy could
arise from typography, notation, or familiarity with Lean. A stronger
claim would require a specific prediction about new material that holds
up under independent review and ordinary alternative explanations.
