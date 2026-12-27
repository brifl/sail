#!/usr/bin/env python3
"""Create same-file comparisons for the Riemann name experiment, offline."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import random
import re
import sqlite3

if __package__:
    from . import explore
else:
    import explore


SEED = 20261227
PARTNERS = {"rows": "what₂", "Lg": "large₂", "Lam": "abelian₂", "PP0": "tableDegreeThreeBase"}
# Exclude worked examples from the catalog and the first exploration.
EXAMPLES = {2313, 2359, 4155, 4327, 4858, 31785, 60305, 64446, 69107, 82928,
            114744, 134781, 145562, 150638, 170940}
WORD = re.compile(r"[\w']+")


def versions(text, stem, name):
    # Replace full spellings only, retaining primes, theorem names and whitespace.
    changes = {"released": name, "paired": stem, "planted": "blueUmbrella"}
    if stem == "rows":
        changes["other"] = "part₂"
    for condition, token in changes.items():
        changed = WORD.sub(lambda m: token if m[0] == name else m[0], text)
        yield condition, token, changed


def match(lines, stem, name):
    """Take the first eligible joint use, then the closest disjoint five lines."""
    if len(lines) < 10:
        return None
    prime = stem + "'"
    avoid = {name, prime, stem, "part₂", "blueUmbrella"}
    for i, line in enumerate(lines):
        if not {name, prime} <= set(WORD.findall(line)):
            continue
        start = min(max(0, i - 2), len(lines) - 5)
        text = "\n".join(lines[start:start + 5])
        if not 60 <= len(text) <= 1000 or {stem, "part₂", "blueUmbrella"}.intersection(WORD.findall(text)):
            continue
        best = None
        for j in range(len(lines) - 4):
            if abs(j - start) < 5:
                continue
            control = "\n".join(lines[j:j + 5])
            if len(control) > 1000 or not 0.8 <= len(control) / len(text) <= 1.25:
                continue
            if avoid.intersection(WORD.findall(control)):
                continue
            distance = abs(len(text) - len(control)) + 20 * abs(text.count("\n\n") - control.count("\n\n"))
            best = min(best, (distance, j, control)) if best else (distance, j, control)
        if best:
            return start + 1, text, best[1] + 1, best[2]
    return None


def generate(db, raw):
    rng = random.Random(SEED)
    used = EXAMPLES.copy()
    items = []
    for stem, name in PARTNERS.items():
        candidates = []
        rows = db.execute("SELECT * FROM files WHERE id IN "
                          "(SELECT rowid FROM trigrams WHERE trigrams MATCH ?) ORDER BY id",
                          (explore.trigram_filter(stem + "'"),))
        for row in rows:
            if row["id"] in used:
                continue
            pair = match(explore.source_lines(raw, row), stem, name)
            if pair:
                candidates.append((row, pair))
        rng.shuffle(candidates)
        print(f"{stem}  eligible={len(candidates)}  chosen={min(len(candidates), 12)}")
        for row, (start, text, other, control) in candidates[:12]:
            used.add(row["id"])
            selected = rng.choice("AB")
            opposite = "B" if selected == "A" else "A"
            for condition, token, shown in versions(text, stem, name):
                key = dict(file_id=row["id"], path=row["member"], sha256=row["sha256"],
                           selected=selected, first_line=start, control_line=other,
                           stem=stem, condition=condition, token=token)
                items.append(({selected: shown, opposite: control}, key))
    rng.shuffle(items)
    for i, (pair, key) in enumerate(items, 1):
        yield {"id": i, **pair}, {"id": i, **key}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="new run directory")
    args = parser.parse_args()
    index = explore.DATA / "processed" / "riemann.sqlite3"
    with closing(sqlite3.connect(index.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        pairs = list(generate(db, (explore.DATA / "raw").resolve()))
    if not pairs:
        raise SystemExit("No eligible pairs")
    args.folder.mkdir(parents=True, exist_ok=False)
    for i, name in enumerate(("review", "key")):
        with (args.folder / f"{name}.jsonl").open("x", encoding="utf-8") as fp:
            for item in pairs:
                print(json.dumps(item[i], ensure_ascii=False), file=fp)
    print(f"Prepared {len(pairs)} pairs")


if __name__ == "__main__":
    main()
