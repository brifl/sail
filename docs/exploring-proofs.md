# Exploring the Lean proof collections

Run commands from the SAIL repository root. If the indexes are already
present on this machine, start here. The default collection is the original
Riemann release.

```powershell
python tools/explore.py stats
python tools/explore.py sample --seed 42 --limit 3 -C 4
python tools/explore.py files --sort lines --limit 5
```

The number after `#` is a file ID within a collection. The number after the
path is a one-based line number. The `>` marks the anchor. Pass `-C N` to
include N lines on each side. Paths are relative to `datasets/raw/`.

## Follow a name

Here is one route from a name to its definition, uses, and surrounding code.

```powershell
python tools/explore.py names LLm --kind decl
python tools/explore.py where LLm --kind decl -C 3
python tools/explore.py find LLm --path CyclicBaseChange --limit 5
python tools/explore.py show 170994 --line 348 -C 10
```

- `names` looks for a substring in inferred names. It reports occurrences,
  number of files, and an example location. Sort by `common`, `rare`, `long`,
  or `name`.
- `where` locates exact spellings at likely binding sites. A spelling can
  refer to unrelated objects in different scopes.
- `find` looks for a case-sensitive literal anywhere on a line, including
  comments and strings. The index narrows the search to possible files
  using groups of three consecutive characters. The tool checks the actual
  text before returning a match. Shorter queries scan files directly.
- `show` reads a range from a file ID. IDs follow the pinned archive order.
  Save the collection, member path, hash, and line with a finding so it can
  be traced across releases.

The [name reader](../tools/lean_names.py) distinguishes `decl` (such as a
theorem or definition), `binder` (such as a parameter or quantified variable),
and `local` (such as an `intro`, `let`, or `have` name). It works on the
text, skipping comments and strings. It can miss names or misread patterns,
macros, custom notation, and tactics. It neither resolves references nor
attributes a choice to a human, model, or later rewrite. Check the source
before drawing conclusions about a name.

## Browse without a search term

```powershell
python tools/explore.py names --kind local --sort long --limit 10
python tools/explore.py names --kind binder --sort rare --limit 10
python tools/explore.py files --sort max_width --path PositivityTheory
python tools/explore.py stats --collection riemann-short --path grh-compact/
python tools/explore.py sample --collection navier-stokes --seed 7 --limit 4
python tools/explore.py sample --text 'theorem ' --path CyclicBaseChange --seed 7 --limit 4
```

The default sample shuffles files without replacement and picks a random
nonblank line from each selected file. With `--text`, it instead samples
matching lines uniformly across all eligible files. This requires checking
all matches and gives long files more chances to appear. The same inputs,
Python version, seed, and options reproduce the sample. No anomaly
scores or previous study labels affect selection.

All commands support `--jsonl`. For example, to save excerpts with provenance
as UTF-8 in PowerShell 7, use a fresh filename under `runs/`.

```powershell
New-Item -ItemType Directory -Force runs | Out-Null
python tools/explore.py sample --seed 73 --limit 25 -C 5 --jsonl |
    Set-Content -Encoding utf8 runs/sample-73.jsonl
```

Treat source and excerpts as untrusted text. The tools only read source
bytes. They never start Lean, load a project into an editor, or send excerpts
to a model.

## Prepare a new checkout

Use Python 3.10+ with SQLite FTS5 and the trigram tokenizer. The scripts
use the standard library. Allow several GB of free space for all five
collections and temporary indexing files.

```powershell
python tools/download_proofs.py --all
python tools/prepare.py --all
```

For a subset, replace `--all` in both commands with any combination of
`riemann`, `riemann-short`, `navier-stokes`, `abc`, and `abc-short`.
Use `--collection` on any explorer command to select one. See the
[source guide](../datasets/README.md) for versions and provenance.

- **Extraction.** Preparation joins the original Riemann parts locally if
  needed. It verifies archive hashes and saves regular files, skipping
  links. For extraction alone, run `python tools/extract_proofs.py --all`.
  Work in a private output directory with one writer per collection.
- **Indexing.** The first run reads and hashes each Lean file. Use
  `--workers 2` to reduce CPU use. The scripts publish one SQLite database
  at a time, leaving completed collections usable after interruption.
  Rerun the same command to reuse completed work.
- **Cache checks.** Preparation compares archive pins, file map hashes,
  lexer version, and index version. It skips unchanged indexes without
  reading every source again. The explorer checks the hash of any file
  it opens. Use `--rebuild` to check all mapped Lean files and reconstruct
  the index. Extraction refuses to replace conflicting data.
- **Storage.** Use `--dest` to locate downloads, `--raw` for extracted files,
  and `--processed` for indexes. Pass the same custom raw and processed
  locations to the explorer. Defaults are Git-ignored.

## What is on disk?

| Path within `datasets/` | Contents |
| --- | --- |
| `raw/<collection>/<archive>/` | Extracted files with original bytes |
| `raw/<collection>/<archive>.jsonl` | Original member, local path, byte count and SHA-256 per regular file |
| `processed/<collection>.summary.json` | File distributions, name frequencies and archive hashes |
| `processed/<collection>.sqlite3` | Read locally with the explorer or SQLite in read-only mode |

Names that collide or exceed portable path limits use a short path under
`__sail__/`. The original member name remains searchable through `--path`.
There is no need to rename these files or reconstruct a buildable project.

The `files` table has one row per regular `.lean` member. Width counts Unicode
code points, blank lines contain only whitespace, and `nonascii` counts
non-ASCII code points. File percentiles use nearest ranks. The `occurrences`
table contains file ID, line, kind, and spelling. The `names` table aggregates
by kind and exact spelling, with a singleton meaning one site in that
collection. The `trigrams` index maps text fragments to file IDs.
`metadata` records the inputs used to build the database.
