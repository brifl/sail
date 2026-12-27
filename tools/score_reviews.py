#!/usr/bin/env python3
"""Score both display orders offline against the hidden key."""

import argparse
from collections import Counter, defaultdict
import csv
import json
from pathlib import Path
import re
import sys

if __package__:
    from .review_lean import records
else:
    from review_lean import records


def covers(text, quote, token):
    """Check the source boundaries even if the quote cuts off part of a word."""
    spans = [m.span() for m in re.finditer(r"[\w']+", text) if m[0] == token]
    return any(i <= start and end <= i + len(quote)
               for i in range(len(text)) if text.startswith(quote, i)
               for start, end in spans)


def grade(pair, key, record):
    """Keep raw display choice separate from canonical side and literal evidence."""
    try:
        data = json.loads(record["answer"])
    except (TypeError, json.JSONDecodeError):
        data = None
    if not isinstance(data, dict) or record["finish"] != "stop":
        return "invalid", "invalid"
    choice = data.get("choice")
    quote = data.get("quote")
    if choice == "neither" and quote == "":
        return "neither", "neither"
    if choice not in ("A", "B"):
        return "invalid", "invalid"
    side = record["order"]["AB".index(choice)]
    text = pair[side]
    if not isinstance(quote, str) or not quote.strip() or quote not in text:
        return choice, "invalid"
    if side != key["selected"]:
        return choice, "control"
    if "character" in key:
        hit = chr(int(key["character"][2:], 16)) in quote
    else:
        # Quoting rows' or hrows must not earn credit for quoting rows.
        hit = covers(text, quote, key["token"])
    return choice, "hit" if hit else "selected"


def outcome(a, b):
    if "invalid" in (a, b):
        return "invalid"
    if a == b:
        return a
    if {a, b} == {"hit", "selected"}:
        return "selected"
    if "neither" in (a, b):
        return "mixed"
    return "reversed"


def score(pairs, keys, answers):
    by_id = {p["id"]: p for p in pairs}
    labels = {k["id"]: k for k in keys}
    replies = {(r["id"], r["order"]): r for r in answers}
    expected = {(i, order) for i in by_id for order in ("AB", "BA")}
    if len(pairs) != len(by_id) or len(keys) != len(labels) or set(by_id) != set(labels):
        raise ValueError("Pair IDs and key IDs must match exactly once")
    if len(answers) != len(replies) or replies.keys() != expected:
        raise ValueError("Expected one completed response per pair in each order")
    if len({r["run"] for r in answers}) != 1:
        raise ValueError("Cannot combine runs")
    for i, pair in sorted(by_id.items()):
        key = labels[i]
        if key["selected"] not in ("A", "B"):
            raise ValueError(f"Bad side for pair {i}")
        token = key.get("token") or chr(int(key["character"][2:], 16))
        if token not in pair[key["selected"]]:
            raise ValueError(f"Key detail absent from pair {i}")
        ab, ba = (grade(pair, key, replies[i, order]) for order in ("AB", "BA"))
        yield dict(id=i, file_id=key.get("file_id", ""), family=key.get("stem", "unicode"),
                   condition=key.get("condition", "rare"), target=key["selected"],
                   choice_ab=ab[0], choice_ba=ba[0], ab=ab[1], ba=ba[1],
                   result=outcome(ab[1], ba[1]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--answers", default="answers.jsonl")
    parser.add_argument("--csv", type=Path, help="save per-pair scores without excerpts")
    args = parser.parse_args()
    pairs, keys, answers = (records(args.folder / f)
                            for f in ("review.jsonl", "key.jsonl", args.answers))
    rows = list(score(pairs, keys, answers))
    choices = Counter(r[field] for r in rows for field in ("choice_ab", "choice_ba"))
    groups = defaultdict(Counter)
    for r in rows:
        groups[r["condition"]][r["result"]] += 1
        if r["family"] != "unicode":
            groups[f"{r['condition']} {r['family']}"][r["result"]] += 1
    print("Display choices", dict(choices))
    for name, counts in sorted(groups.items()):
        print(name, counts.total(), dict(counts))
    if args.csv:
        with args.csv.open("x", encoding="utf-8", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
