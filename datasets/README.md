# Datasets and local files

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
