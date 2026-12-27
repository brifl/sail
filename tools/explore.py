#!/usr/bin/env python3
"""Browse a local SAIL index. Searches are literal, case-sensitive and line-based."""

import argparse
import hashlib
import json
import random
import re
import sqlite3
import sys
from contextlib import closing
from itertools import islice
from pathlib import Path


DATA = Path(__file__).resolve().parents[1] / "datasets"
KINDS = ("decl", "binder", "local")
METRICS = ("bytes", "lines", "max_width", "blank", "nonascii", "decls", "binders", "locals")
NAME_SORTS = {"common": "hits DESC", "rare": "hits ASC", "long": "length(name) DESC", "name": "name"}


def options(argv):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    for mode, help_text in (
        ("stats", "summarize the whole collection or a path subset"),
        ("files", "list files, optionally ranked by a statistic"),
        ("names", "list inferred names and their frequencies"),
        ("where", "show inferred definitions and bindings of an exact name"),
        ("show", "show the lines around a position in a file"),
        ("find", "find a literal substring, including references and comments"),
        ("sample", "sample files or matching lines reproducibly"),
    ):
        cmd = commands.add_parser(mode, help=help_text, description=help_text)
        cmd.add_argument("--collection", default="riemann")
        cmd.add_argument("--processed", type=Path, default=DATA / "processed")
        cmd.add_argument("--raw", type=Path, default=DATA / "raw")
        cmd.add_argument("--jsonl", action="store_true", help="one JSON record per result")
        if mode not in ("stats", "show"):
            cmd.add_argument("--limit", type=int, default=10, help="maximum results (default 10)")
        if mode not in ("names", "show"):
            cmd.add_argument("--path", default="", help="substring of raw or archive member path")
        if mode in ("names", "where"):
            cmd.add_argument("--kind", choices=KINDS)
        if mode in ("find", "sample", "show", "where"):
            default = {"sample": 2, "show": 10}.get(mode, 0)
            cmd.add_argument("-C", "--context", type=int, default=default,
                             help=f"lines on each side (default {default})")
        if mode == "files":
            cmd.add_argument("--sort", choices=("id", *METRICS), default="id",
                             help="statistics sort largest first")
        elif mode == "names":
            cmd.add_argument("substring", nargs="?", default="")
            cmd.add_argument("--sort", choices=NAME_SORTS, default="common")
        elif mode == "where":
            cmd.add_argument("name")
        elif mode == "show":
            cmd.add_argument("file_id", type=int)
            cmd.add_argument("--line", type=int, default=1, help="one-based line number")
        elif mode == "find":
            cmd.add_argument("text")
        elif mode == "sample":
            cmd.add_argument("--seed", type=int, default=0)
            cmd.add_argument("--text", help="sample matching lines instead of files")
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]*", args.collection):
        parser.error("invalid collection ID")
    if getattr(args, "limit", 1) < 1 or getattr(args, "context", 0) < 0:
        parser.error("--limit must be positive and --context nonnegative")
    if getattr(args, "text", None) is not None:
        if not args.text or any(c in args.text for c in "\n\r\x00"):
            parser.error("provide a nonempty, single-line literal")
    return args


def trigram_filter(text):
    # FTS5 detail=none permits single trigrams only. Bound the number of
    # index terms and recheck the complete literal on each candidate line.
    last = len(text) - 3
    if last < 0:
        return None
    grams = {text[i:i + 3] for i in range(0, last + 1, 1 + last // 12)}
    grams.add(text[last:])
    return " AND ".join('"' + g.replace('"', '""') + '"' for g in sorted(grams))


def source_lines(raw, row):
    path = (raw / row["path"]).resolve()
    if not path.is_relative_to(raw):
        raise ValueError("indexed path escapes the raw directory")
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != row["sha256"]:
        raise ValueError(f"file {row['id']} differs from the index")
    # Match the indexer's LF-based locations even for embedded Unicode separators.
    lines = data.decode("utf-8").split("\n")
    if not lines[-1]:
        lines.pop()
    return lines


def excerpt(row, lines, line, radius):
    if not 1 <= line <= len(lines):
        raise ValueError(f"file {row['id']} has {len(lines)} lines, requested {line}")
    start = max(1, line - radius)
    return {**row, "line": line, "start": start, "text": "\n".join(lines[start-1:line+radius])}


def matching_lines(rows, args):
    for i, row in enumerate(rows, 1):
        if i % 10000 == 0:
            print(f"Checked {i - 1:,} candidate files...", file=sys.stderr)
        lines = source_lines(args.raw, row)
        for line, content in enumerate(lines, 1):
            if args.text in content:
                yield excerpt(row, lines, line, args.context)


def sample_lines(matches, size, rng):
    # Reservoir sampling keeps a uniform sample without retaining every match.
    result = []
    for i, match in enumerate(matches):
        if i < size:
            result.append(match)
        elif (j := rng.randrange(i + 1)) < size:
            result[j] = match
    rng.shuffle(result)
    return result


def results(db, args):
    if args.mode == "names":
        sql = "SELECT kind, name, hits, files, example_id, example_line FROM names WHERE 1"
        if args.kind:
            sql += " AND kind=:kind"
        if args.substring:
            sql += " AND instr(name, :substring)"
        sql += f" ORDER BY {NAME_SORTS[args.sort]}, name, kind LIMIT :limit"
        yield from db.execute(sql, vars(args))
        return

    filters = ["(instr(f.path,:path) OR instr(f.member,:path))"] if getattr(args, "path", "") else []
    where = " WHERE " + " AND ".join(filters) if filters else ""
    if args.mode == "stats":
        metrics = ", ".join(f"coalesce({('max' if m == 'max_width' else 'sum')}({m}),0) AS {m}"
                            for m in METRICS)
        yield from db.execute(f"SELECT count(*) AS files, {metrics} FROM files f" + where, vars(args))
        return
    if args.mode == "files":
        order = "id" if args.sort == "id" else f"{args.sort} DESC, id"
        yield from db.execute("SELECT * FROM files f" + where + f" ORDER BY {order} LIMIT :limit",
                              vars(args))
        return
    cols = "f.id, f.path, f.member, f.sha256"
    if args.mode == "where":
        filters.extend(["o.name=:name", "o.kind=:kind" if args.kind
                        else "o.kind IN ('decl','binder','local')"])
        sql = (f"SELECT {cols}, o.kind, o.name, o.line FROM occurrences o "
               "JOIN files f ON f.id=o.file_id WHERE " + " AND ".join(filters)
               + " ORDER BY o.kind, o.file_id, o.line LIMIT :limit")
        for row in db.execute(sql, vars(args)):
            yield excerpt(row, source_lines(args.raw, row), row["line"], args.context)
        return
    if args.mode == "show":
        row = db.execute(f"SELECT {cols} FROM files f WHERE id=?", (args.file_id,)).fetchone()
        if row is None:
            raise ValueError("unknown file ID in this collection")
        yield excerpt(row, source_lines(args.raw, row), args.line, args.context)
        return

    rng = random.Random(getattr(args, "seed", 0))
    if not args.text:
        ids = [r[0] for r in db.execute("SELECT f.id FROM files f" + where + " ORDER BY f.id",
                                        vars(args))]
        rng.shuffle(ids)
        count = 0
        for file_id in ids:
            row = db.execute(f"SELECT {cols} FROM files f WHERE id=?", (file_id,)).fetchone()
            lines = source_lines(args.raw, row)
            choices = [i for i, content in enumerate(lines, 1) if content.strip()]
            if choices:
                yield excerpt(row, lines, rng.choice(choices), args.context)
                count += 1
                if count >= args.limit:
                    break
        return
    grams = trigram_filter(args.text)
    if grams:
        filters.append("f.id IN (SELECT rowid FROM trigrams WHERE trigrams MATCH :grams)")
    else:
        print("Short literal, scanning files directly...", file=sys.stderr)
    where = " WHERE " + " AND ".join(filters) if filters else ""
    rows = db.execute(f"SELECT {cols} FROM files f" + where + " ORDER BY f.id",
                      {**vars(args), "grams": grams})
    matches = matching_lines(rows, args)
    if args.mode == "sample":
        yield from sample_lines(matches, args.limit, rng)
    else:
        yield from islice(matches, args.limit)


def safe(value):
    return "".join(c if c.isprintable() else ascii(c)[1:-1] for c in str(value))


def display(record):
    if "text" in record:
        print(f"#{record['id']} {safe(record['path'])}:{record['line']}")
        for i, line in enumerate(record["text"].split("\n"), record["start"]):
            print(f"{'>' if i == record['line'] else ' '} {i:6}  {safe(line)}")
    else:
        print("  ".join(f"{k}={safe(v)}" for k, v in record.items()
                        if k not in ("member", "archive", "sha256")))


def main(argv=None):
    args = options(argv)
    path = args.processed / f"{args.collection}.sqlite3"
    if not path.is_file():
        print(f"No index at {safe(path)}. Run preparation first.", file=sys.stderr)
        return 1
    args.raw = args.raw.resolve()
    try:
        with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA query_only=ON")
            for row in results(db, args):
                if args.jsonl:
                    print(json.dumps({"collection": args.collection, **row}))
                else:
                    display(dict(row))
    except (ValueError, sqlite3.Error, OSError) as exc:
        print(safe(exc), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
