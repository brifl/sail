#!/usr/bin/env python3
"""Prepare or score the single-excerpt follow-up to the paired reviews."""

import argparse
from contextlib import closing
import csv
import json
from pathlib import Path
import random
import sqlite3

if __package__:
    from . import explore, name_pairs
    from .review_lean import records
    from .score_reviews import covers
else:
    import explore
    import name_pairs
    from review_lean import records
    from score_reviews import covers


TOKENS = ("what₂", "what", "part₂", "rows", "blueUmbrella")


def prepare(folder, names, unicode):
    previous = records(names / "key.jsonl")
    paths = {k["path"] for k in previous + records(unicode / "key.jsonl")}
    seen = {p[side] for p in records(names / "review.jsonl") for side in ("A", "B")}
    index = explore.DATA / "processed" / "riemann.sqlite3"
    raw = (explore.DATA / "raw").resolve()
    items = []
    with closing(sqlite3.connect(index.as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        rows = db.execute("SELECT * FROM files WHERE id IN "
                          "(SELECT rowid FROM trigrams WHERE trigrams MATCH ?) ORDER BY id",
                          (explore.trigram_filter("rows'"),))
        for row in rows:
            if row["id"] in name_pairs.EXAMPLES or row["member"] in paths:
                continue
            pair = name_pairs.match(explore.source_lines(raw, row), "rows", "what₂")
            if not pair or pair[1] in seen or "what" in name_pairs.WORD.findall(pair[1]):
                continue
            seen.add(pair[1])
            for token in TOKENS:
                text = name_pairs.WORD.sub(lambda m: token if m[0] == "what₂" else m[0], pair[1])
                key = dict(file_id=row["id"], line=pair[0], sha256=row["sha256"],
                           path=row["member"], token=token)
                items.append((text, key))
    write_items(folder, items)


def split_roles(source, folder):
    """Cross the field and local spellings in passages containing exactly one D.what₂.Word."""
    texts = {p["id"]: p["A"] for p in records(source / "review.jsonl")}
    items = []
    for k in records(source / "key.jsonl"):
        text = texts[k["id"]]
        if k["token"] != "what₂" or text.count("D.what₂.Word") != 1 or text.count(".what₂") != 1:
            continue
        for field, local in (("rows", "what₂"), ("what₂", "rows")):
            changed = text.replace("D.what₂.Word", "D.rows.Word") if field == "rows" else \
                text.replace("what₂", "rows").replace("D.rows.Word", "D.what₂.Word")
            items.append((changed, dict(k, field=field, local=local)))
    write_items(folder, items)


def write_items(folder, items):
    random.Random(20261228).shuffle(items)
    folder.mkdir(parents=True, exist_ok=False)
    with (folder / "review.jsonl").open("x", encoding="utf-8") as prompts, \
            (folder / "key.jsonl").open("x", encoding="utf-8") as keys:
        for i, (text, key) in enumerate(items, 1):
            print(json.dumps({"id": i, "A": text}, ensure_ascii=False), file=prompts)
            print(json.dumps(dict(key, id=i), ensure_ascii=False), file=keys)
    print(f"Prepared {len(items)} excerpts")


def grade(text, token, record):
    """Primary outcome requires both literal quote coverage and an explicit mention."""
    try:
        data = json.loads(record["answer"])
        quote, reason = data["quote"], data["explanation"]
    except (KeyError, TypeError, json.JSONDecodeError):
        return "invalid"
    if record["finish"] != "stop" or not isinstance(quote, str) or not isinstance(reason, str):
        return "invalid"
    if not quote and not reason:
        return "none"
    if not quote.strip() or quote not in text:
        return "invalid"
    if not covers(text, quote, token):
        return "other"
    return "mentioned" if token in name_pairs.WORD.findall(reason) else "quoted"


def scores(folder):
    keys, pairs, answers = (records(folder / f"{name}.jsonl") for name in ("key", "review", "answers"))
    texts = {p["id"]: p["A"] for p in pairs}
    index = {r["id"]: r for r in answers}
    ids = {k["id"] for k in keys}
    if (len(ids) != len(keys) or len(ids) != len(pairs) or len(ids) != len(answers)
            or index.keys() != ids or texts.keys() != ids or len({a["run"] for a in answers}) != 1):
        raise ValueError("Incomplete, duplicate or mixed run")
    for k in keys:
        i = k["id"]
        roles = {name: k[name] for name in ("field", "local") if name in k}
        yield dict(id=i, file_id=k["file_id"], token=k["token"], line=k["line"], **roles,
                   result=grade(texts[i], k["token"], index[i]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--names", type=Path, default=Path("runs/name-review"))
    parser.add_argument("--unicode", type=Path, default=Path("runs/lean-screen/riemann"))
    parser.add_argument("--split", type=Path, help="prepare field/local edits from a single-excerpt run")
    parser.add_argument("--csv", type=Path, help="score instead of preparing")
    args = parser.parse_args()
    if args.csv:
        rows = list(scores(args.folder))
        with args.csv.open("x", encoding="utf-8", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
    elif args.split:
        split_roles(args.split, args.folder)
    else:
        prepare(args.folder, args.names, args.unicode)


if __name__ == "__main__":
    main()
