# Datasets and local files

## Public proof archives

Use Python 3.10 or newer from the repository root. The
[downloader](../tools/download_proofs.py) uses only the standard library.

```powershell
python tools/download_proofs.py --list
python tools/download_proofs.py riemann --join
python tools/download_proofs.py riemann --join --verify
```

The second command saves the [announcement PDF](https://alpo.ge/remark.pdf)
and all 14 original parts in `downloads/riemann/`. The optional `--join`
also writes `lean.tar.gz` in that directory. The downloader checks the
combined stream even when you omit `--join`. It never extracts archives,
builds Lean projects, or runs downloaded code.

- Pass multiple IDs together, for example `riemann-short navier-stokes`,
  or use `--all` for all five collections (about 495 MB plus 239 MB if joined).
- Use `--dest PATH` for another parent directory. The default `downloads/`
  is ignored by Git. Keep large files outside tracked directories.
- Rerun after an interruption. Completed files are checked and reused.
  A failed file restarts from the beginning. A checksum mismatch leaves an
  existing file intact. Investigate it or use a fresh destination.
- Add `--verify` for an offline check. Include `--join` to require the
  assembled copy as well. A failed check returns a nonzero exit status.

To extract, profile, and index the downloaded collections, run
`python tools/prepare.py --all`. The [exploration guide](../docs/exploring-proofs.md)
covers searches, sampling, storage, and verification.

### Why these files?

The selection follows public accounts of human-directed reuse across model
families, with original releases kept separate from rewrites. The sources
do not establish that two unreleased models received the same bytes or that
any file contains an intentional message.

| ID | Source and reason for inclusion |
| --- | --- |
| `riemann` | [Alpöge's announcement](https://alpo.ge/remark.pdf) identifies the 14 parts. [Rubinstein's study](https://www.math.uwaterloo.ca/~mrubinst/alpoge_claude_grh/) credits Claude, Codex, and Gemini on guides to the original and shorter proofs. |
| `riemann-short` | [Sernau's rewrite](https://github.com/lsernau/grh-lean/tree/72fead102f663d5c7a407964a13dc0cf9d977207) includes two shorter editions. [Sutherland](https://math.mit.edu/~drew/shortgrh/) identifies the revision used for verification. |
| `navier-stokes` | [OpenAI](https://openai.com/index/navier-stokes-solution/) reports an internal model's work on the proof. A [Claude Code project](https://github.com/hol-light-family/Navier_Stokes) cites the paper and specific Lean revision as references. |
| `abc` | The [original statements](https://alpo.ge/statements_only.tar.gz) are referenced in [OpenAI's December 12 notes](https://github.com/openai/math/blob/main/history.md). [Sutherland](https://math.mit.edu/~drew/alpoge-anon-claude/) preserved the later 14 proof archives. These are separate tarballs, **not** parts of one stream. They provide the originals for comparison with `abc-short`. |
| `abc-short` | [Sernau's shorter edition](https://github.com/lsernau/abc-lean/tree/6b1a33c1a32933e35fb9584b09ac00f74f4eea16) is the edition [Rubinstein](https://www.math.uwaterloo.ca/~mrubinst/alpoge_41_statements/) describes Claude, Codex, and Gemini reading. |

### Provenance

The [manifest](proof-archives.json) records URLs, byte counts, and SHA-256
digests checked on 2026-12-26. The Riemann fingerprints come from an
[independent part manifest](https://huggingface.co/datasets/liu9178/riemann-lean-archive/raw/main/manifest.json)
and [checks of the PDF and combined archive](https://github.com/SINF-KEN/rh-lean-check/blob/main/verification/NOTES.md).
The original arithmetic tarballs use [Sutherland's checksums](https://github.com/AndrewVSutherland/alpoge-anon-claude/blob/d4095ece07abc1a29b3b774a14932f72dc158b13/original/tarballs.sha256).
SAIL measured the remaining files directly. These digests identify copies,
not authorship. GitHub can regenerate compressed bytes for a fixed commit.
Review any difference before updating a digest.

## Adding a dataset

Keep small, reviewable source records here. They should let another
researcher identify the material you examined even if the upstream project
has changed.

For a public release, record the publisher, original URL, publication and
retrieval dates, exact version or commit if available, and any redistribution
terms. Include filenames, sizes, and checksums when available. For derived
material, link to the original record and describe what changed.

## Where files go

These paths are relative to the repository root. Git ignores their contents,
so create them as needed on a fresh checkout.

| Local path | Contents |
| --- | --- |
| `downloads/` | Original archives, including all parts of a split download |
| `datasets/raw/` | Extracted snapshots, such as a complete Lean source tree |
| `datasets/processed/` | Derived copies, indexes, and other large intermediate data |
| `runs/` | Local run outputs, traces, and checkpoints |
| `scratch/` | Temporary working files |

Keep originals unchanged. If the only copy of a result lives in an ignored
directory, other contributors cannot reproduce it from Git alone. Commit
a concise account of the result and a durable reference to the underlying
material where sharing is permitted.
