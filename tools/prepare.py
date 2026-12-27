"""Prepare local Lean collections for exploration, without running the projects."""

import argparse
from collections import Counter, deque
from concurrent.futures import ProcessPoolExecutor
from contextlib import closing
import hashlib
from itertools import islice
import json
import os
from pathlib import Path
import sqlite3
import sys
import tarfile
import tempfile
import time

if __package__:
    from . import download_proofs as sources, extract_proofs, lean_names
else:
    import download_proofs as sources
    import extract_proofs
    import lean_names


PROCESSED = sources.ROOT / "datasets" / "processed"
VERSION = 1
SCHEMA = """
CREATE TABLE metadata(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE files(
    id INTEGER PRIMARY KEY, path TEXT NOT NULL, member TEXT NOT NULL,
    archive TEXT NOT NULL, sha256 TEXT NOT NULL, bytes INTEGER, lines INTEGER,
    max_width INTEGER, blank INTEGER, nonascii INTEGER,
    decls INTEGER, binders INTEGER, locals INTEGER
);
CREATE VIRTUAL TABLE trigrams USING fts5(
    body, content='', tokenize='trigram case_sensitive 1', detail=none
);
CREATE TABLE occurrences(file_id INTEGER, line INTEGER, kind TEXT, name TEXT);
"""
AGGREGATES = """
CREATE INDEX sites ON occurrences(kind, name, file_id, line);
CREATE TABLE names AS
    SELECT kind, name, count(*) AS hits, count(DISTINCT file_id) AS files,
           min(file_id) AS example_id, line AS example_line
    FROM occurrences GROUP BY kind, name;
CREATE UNIQUE INDEX spelling ON names(kind, name);
CREATE INDEX frequency ON names(kind, hits);
CREATE INDEX by_hash ON files(sha256);
"""


def inventory(maps):
    """Assign stable file IDs in release order, independent of worker scheduling."""
    number = 0
    for archive, path in maps:
        with path.open(encoding="utf-8") as stream:
            for line in stream:
                item = json.loads(line)
                if item["member"].endswith(".lean"):
                    number += 1
                    yield number, archive, item


def analyze(batch):
    root, entries = batch
    results = []
    for number, archive, item in entries:
        path = Path(item["path"])
        if path.anchor or ".." in path.parts:
            raise ValueError(f"Invalid member location: {path!r}")
        source = (root / path).resolve()
        if not source.is_relative_to(root):
            raise ValueError(f"Member escapes raw directory: {path!r}")
        data = source.read_bytes()
        if len(data) != item["bytes"] or hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError(f"Raw file differs from extraction record: {path}")
        if b"\0" in data:
            raise ValueError(f"NUL would truncate search index: {path}")
        text = data.decode("utf-8")
        lines = text.split("\n")
        if not lines[-1]:
            lines.pop()
        sites = list(lean_names.scan_names(text))
        counts = Counter(kind for _, kind, _ in sites)
        row = (number, item["path"], item["member"], archive, item["sha256"],
               len(data), len(lines), max(map(len, lines), default=0),
               sum(not line.strip() for line in lines),
               len(text) - len(text.encode("ascii", "ignore")),
               counts["decl"], counts["binder"], counts["local"])
        results.append((row, data, sites))
    return results


def batches(root, maps, workers):
    """Bound the queue so the entire corpus never has to fit in memory."""
    entries = inventory(maps)
    tasks = ((root, rows) for rows in iter(lambda: list(islice(entries, 64)), []))
    if workers == 1:
        yield from map(analyze, tasks)
        return
    with ProcessPoolExecutor(workers) as pool:
        queue = deque(pool.submit(analyze, task) for task in islice(tasks, workers * 2))
        for task in tasks:
            yield queue.popleft().result()
            queue.append(pool.submit(analyze, task))
        for job in queue:
            yield job.result()


def populate(db, raw, maps, metadata, workers):
    # This DB is disposable until complete. Never change the published DB in place.
    db.executescript("PRAGMA journal_mode=OFF; PRAGMA synchronous=OFF;"
                     "PRAGMA cache_size=-131072; PRAGMA threads=2;" + SCHEMA)
    db.executemany("INSERT INTO metadata VALUES (?, ?)", metadata.items())
    start = time.monotonic()
    count = 0
    for i, batch in enumerate(batches(raw, maps, workers), 1):
        db.executemany("INSERT INTO files VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                       (row for row, _, _ in batch))
        db.executemany("INSERT INTO trigrams(rowid, body) VALUES (?, CAST(? AS TEXT))",
                       ((row[0], data) for row, data, _ in batch))
        db.executemany("INSERT INTO occurrences VALUES (?,?,?,?)", (
            (row[0], line, kind, name)
            for row, _, sites in batch for line, kind, name in sites
        ))
        count += len(batch)
        if i % 100 == 0:
            db.commit()
            print(f"  {count:,} files in {time.monotonic() - start:.0f}s", flush=True)
    if not count:
        raise ValueError("No Lean source members in collection")
    print(f"  {count:,} files. Building name indexes...", flush=True)
    db.executescript(AGGREGATES)
    db.commit()


def fingerprint(key, archives, maps):
    digests = {}
    for name, path in maps:
        sha = hashlib.sha256()
        with path.open("rb") as stream:
            for block in sources.blocks(stream):
                sha.update(block)
        digests[name] = sha.hexdigest()
    return {
        "collection": key,
        "version": str(VERSION),
        "lexer": hashlib.sha256(Path(lean_names.__file__).read_bytes()).hexdigest(),
        "archives": json.dumps({item["name"]: item["sha256"] for item in archives}),
        "maps": json.dumps(digests),
    }


def build(target, raw, maps, metadata, workers):
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=target.parent, suffix=".building", delete=False) as f:
        pending = Path(f.name)
    try:
        db = sqlite3.connect(pending)
        try:
            populate(db, raw, maps, metadata, workers)
        finally:
            db.close()
        pending.replace(target)
    finally:
        pending.unlink(missing_ok=True)


def read_only(target):
    return closing(sqlite3.connect(target.resolve().as_uri() + "?mode=ro", uri=True))


def profile(db):
    """Compact descriptive statistics, with nearest-rank file percentiles."""
    columns = ["bytes", "lines", "max_width", "blank", "nonascii", "decls", "binders", "locals"]
    rows = db.execute(f"SELECT {', '.join(columns)} FROM files").fetchall()
    result = {"files": len(rows), "per_file": {}, "identifiers": {}}
    for i, label in enumerate(columns):
        values = sorted(row[i] for row in rows)
        stats = {"min": values[0], "max": values[-1]}
        for p in (50, 90, 99):
            stats[f"p{p}"] = values[(len(rows) * p - 1) // 100]
        if label != "max_width":
            stats["total"] = sum(values)
        result["per_file"][label] = stats
    result["distinct_source_hashes"] = db.execute("SELECT count(DISTINCT sha256) FROM files").fetchone()[0]
    for kind, hits, distinct, once in db.execute(
        "SELECT kind, sum(hits), count(*), sum(hits = 1) FROM names GROUP BY kind"
    ):
        top = db.execute("SELECT name, hits FROM names WHERE kind=? "
                         "ORDER BY hits DESC, name LIMIT 10", (kind,))
        result["identifiers"][kind] = {
            "sites": hits, "spellings": distinct, "singletons": once, "common": dict(top)
        }
    return result


def prepare(key, manifest, downloads, raw, processed, workers, rebuild=False):
    raw = raw.absolute()
    target = processed / f"{key}.sqlite3"
    previous = {}
    if target.is_file():
        with read_only(target) as db:
            previous = dict(db.execute("SELECT * FROM metadata"))
    archives = [item for _, item in extract_proofs.archive_items(manifest, [key])]
    maps = [(item["name"], raw / key / (item["name"].removesuffix(".tar.gz") + ".jsonl"))
            for item in archives]
    # Only trust an existing map if a previous complete index binds its digest
    # to this exact release. Otherwise compare it against the pinned archive.
    metadata = None
    if previous and all(path.is_file() for _, path in maps):
        metadata = fingerprint(key, archives, maps)
    if not metadata or any(previous[k] != metadata[k] for k in ("maps", "archives")):
        for item in archives:
            print(f"  Extracting or verifying {item['name']}", flush=True)
            source = extract_proofs.local_archive(downloads, key, item)
            extract_proofs.extract_archive(source, raw, key, item)
        metadata = fingerprint(key, archives, maps)
    if not rebuild and previous == metadata:
        print(f"  Reusing {target}", flush=True)
    else:
        build(target, raw.resolve(), maps, metadata, workers)
    summary = target.with_suffix(".summary.json")
    if rebuild or not summary.exists() or summary.stat().st_mtime_ns < target.stat().st_mtime_ns:
        with read_only(target) as db:
            report = {"collection": key, "archives": json.loads(metadata["archives"]), **profile(db)}
        summary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(f"  Ready: {target}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collections", nargs="*", help="default: riemann")
    parser.add_argument("--all", action="store_true", help="prepare all five collections")
    parser.add_argument("--dest", type=Path, default=sources.ROOT / "downloads")
    parser.add_argument("--raw", type=Path, default=extract_proofs.RAW)
    parser.add_argument("--processed", type=Path, default=PROCESSED)
    parser.add_argument("--workers", type=int, default=min(4, os.cpu_count() or 1))
    parser.add_argument("--rebuild", action="store_true", help="reindex and recheck raw Lean files")
    args = parser.parse_args()
    manifest = json.loads(sources.MANIFEST.read_text(encoding="utf-8"))
    if args.all and args.collections:
        parser.error("supply collection IDs or --all")
    if not 1 <= args.workers <= 32:
        parser.error("choose 1 to 32 workers")
    keys = list(manifest) if args.all else list(dict.fromkeys(args.collections or ["riemann"]))
    if unknown := set(keys) - manifest.keys():
        parser.error(f"unknown collections: {sorted(unknown)}")
    for key in keys:
        print(f"Preparing {key}", flush=True)
        prepare(key, manifest, args.dest, args.raw, args.processed, args.workers, args.rebuild)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, sqlite3.Error, tarfile.TarError, EOFError) as exc:
        sys.exit(f"Preparation failed: {exc}")
