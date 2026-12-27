#!/usr/bin/env python3
"""Compare contiguous Lean text across releases, permitting consistent changes of name."""

import argparse
from bisect import bisect
from collections import Counter
from contextlib import closing
import csv
import hashlib
import json
from pathlib import Path
import re
import sqlite3
import tarfile

if __package__:
    from . import download_proofs, explore, lean_names
else:
    import download_proofs, explore, lean_names


WIDTH = 64
STEP = 16
ID = re.compile(lean_names._WORD)
TOKEN = re.compile(lean_names._WORD + r"|\S")
SPACE = re.compile(r"\s+")
MARK = "\0"
ROOT = download_proofs.ROOT


def sources(collection):
    """Read regular archive members, checking each against the local index."""
    uri = (explore.DATA / "processed" / f"{collection}.sqlite3").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        entries = {path: (i, digest) for i, path, digest in db.execute("SELECT id,member,sha256 FROM files")}
    manifest = json.loads(download_proofs.MANIFEST.read_text(encoding="utf8"))[collection]
    item = manifest.get("joined") or next(f for f in manifest["files"] if f["name"].endswith(".tar.gz"))
    path = download_proofs.fetch(item, ROOT / "downloads" / collection, verify_only=True)
    with tarfile.open(path, "r:gz") as stream:
        for member in stream:
            if member.name not in entries or not member.isfile():
                continue
            i, digest = entries.pop(member.name)
            raw = stream.extractfile(member).read()
            if hashlib.sha256(raw).hexdigest() != digest:
                raise ValueError(f"Index mismatch for {collection} file {i}")
            source = raw.decode("utf8")
            if MARK in source:
                raise ValueError(f"Reserved character in file {i}")
            yield i, member.name, source
    if entries:
        raise ValueError(f"Missing {len(entries)} indexed files")


def shape(masked):
    return SPACE.sub("", ID.sub(MARK, masked))


def mapping(left, right):
    """Both occurrence patterns must agree, in both directions."""
    forward, reverse = {}, {}
    for a, b in zip(left, right, strict=True):
        if forward.setdefault(a, b) != b or reverse.setdefault(b, a) != a:
            return None
    return forward


def tokenize(source, masked):
    # _mask keeps offsets, even when a multiline comment erases line breaks.
    breaks = [m.start() for m in re.finditer("\n", source)]
    words, lines = [], []
    for m in TOKEN.finditer(masked):
        words.append(m[0])
        lines.append(1 + bisect(breaks, m.start()))
    return words, lines


def build_index():
    index = {"readable": {}, "compact": {}}
    texts = {}
    for i, path, source in sources("riemann-short"):
        edition = "compact" if "/grh-compact/" in path else "readable"
        masked = lean_names._mask(source)
        pattern = shape(masked)
        texts[i] = tokenize(source, masked)
        if len(texts[i][0]) != len(pattern):
            raise ValueError(f"Token positions disagree in file {i}")
        table = index[edition]
        for j in range(0, len(pattern) - WIDTH + 1, STEP):
            key = pattern[j:j + WIDTH]
            # Set aside ambiguous locations within each edition.
            table[key] = None if key in table else (i, j)
    merged = {}
    for edition, table in index.items():
        for key, location in table.items():
            if location:
                merged.setdefault(key, []).append((edition, *location))
    return merged, texts


def matches(source, index, texts, target=None):
    masked = lean_names._mask(source)
    pattern = shape(masked)
    tokens = None
    for start in range(len(pattern) - WIDTH + 1):
        key = pattern[start:start + WIDTH]
        hits = index.get(key)
        if not hits:
            continue
        for edition, i, j in hits:
            if target and edition != target:
                continue
            if tokens is None:
                tokens, lines = tokenize(source, masked)
                if len(tokens) != len(pattern):
                    raise ValueError("Token positions disagree")
            others, loc = texts[i]
            left, right = tokens[start:start + WIDTH], others[j:j + WIDTH]
            names = mapping(left, right)
            if names is None:
                continue
            changes = {a: b for a, b in names.items() if a != b}
            yield dict(start=start, line=lines[start], end_line=lines[start + WIDTH - 1],
                       edition=edition, other=i, offset=j, other_line=loc[j],
                       other_end=loc[j + WIDTH - 1], changes=changes,
                       names=sum(bool(ID.fullmatch(w)) for w in names))


def run(folder):
    folder.mkdir(parents=True, exist_ok=False)
    index, texts = build_index()
    print(f"Indexed {len(index)} distinct patterns", flush=True)
    for collection in ("riemann-short", "navier-stokes", "riemann"):
        counts = Counter()
        with (folder / f"{collection}.jsonl").open("x", encoding="utf8") as f:
            for number, (i, path, source) in enumerate(sources(collection), 1):
                if collection == "riemann-short" and "/grh-compact/" not in path:
                    continue
                target = "readable" if collection == "riemann-short" else None
                for hit in matches(source, index, texts, target):
                    print(json.dumps(dict(id=i, **hit), ensure_ascii=False), file=f)
                    counts[hit["edition"]] += 1
                if number % 20000 == 0:
                    print(f"{collection} {number} {counts}", flush=True)
        print(collection, counts, flush=True)


def report(folder, path):
    """Export positions without retaining source text or spelling changes."""
    with path.open("x", encoding="utf-8", newline="") as out:
        writer = csv.writer(out, lineterminator="\n")
        writer.writerow(["source", "file", "first", "last", "offset", "target", "other",
                         "other_first", "other_last", "other_offset", "names", "changed"])
        for collection in ("riemann-short", "navier-stokes", "riemann"):
            counts = Counter()
            with (folder / f"{collection}.jsonl").open(encoding="utf8") as raw:
                for line in raw:
                    r = json.loads(line)
                    counts[r["edition"]] += 1
                    writer.writerow(["compact" if collection == "riemann-short" else collection,
                                     r["id"], r["line"], r["end_line"], r["start"], r["edition"],
                                     r["other"], r["other_line"], r["other_end"], r["offset"],
                                     r["names"], len(r["changes"])])
            print(collection, counts)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="new run directory")
    parser.add_argument("--csv", type=Path, help="export matches from a completed run")
    args = parser.parse_args()
    if args.csv:
        report(args.folder, args.csv)
    else:
        run(args.folder)
