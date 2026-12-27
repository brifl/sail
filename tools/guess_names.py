#!/usr/bin/env python3
"""Check how often a reader supplies the hypothesized stem, with or without its prime."""

import argparse
import csv
import json
from pathlib import Path
import random
import sys

if __package__:
    from .name_pairs import WORD
    from .review_lean import SYSTEM, SETTINGS, api_url, invoke, records
else:
    from name_pairs import WORD
    from review_lean import SYSTEM, SETTINGS, api_url, invoke, records


QUESTION = (
    "In this Lean excerpt, every occurrence of one identifier has been replaced "
    "by MASKEDNAME. Suggest the single most natural spelling for the identifier "
    "from this context. Give your best guess. Return JSON with one key, name, "
    "whose value is just that identifier."
)


def mask(text, key, hide_prime):
    stem, token = key["stem"], key["token"]
    changes = {token: "MASKEDNAME"}
    if hide_prime:
        changes[stem + "'"] = "altVar'"
    if {"MASKEDNAME", "altVar'"}.intersection(WORD.findall(text)):
        raise ValueError("Mask already in text")
    return WORD.sub(lambda m: changes.get(m[0], m[0]), text)


def baseline(text):
    """Strip the prime from the nearest primed word to the first mask."""
    words = WORD.findall(text)
    i = words.index("MASKEDNAME")
    candidates = [(abs(j - i), j, w[:-1]) for j, w in enumerate(words) if w.endswith("'")]
    return min(candidates)[2] if candidates else ""


def jobs(folder):
    pairs = {p["id"]: p for p in records(folder / "review.jsonl")}
    items = []
    for key in records(folder / "key.jsonl"):
        if key["condition"] != "released":
            continue
        text = pairs[key["id"]][key["selected"]]
        for hide in (True, False):
            excerpt = mask(text, key, hide)
            items.append((key, "hidden" if hide else "visible", excerpt))
    random.Random(20261227).shuffle(items)
    return items


def predict(folder, endpoint, model):
    url = api_url(endpoint)
    todo = jobs(folder)
    with (folder / "guesses.jsonl").open("x", encoding="utf-8") as fp:
        for i, (key, arm, text) in enumerate(todo, 1):
            data = dict(SETTINGS, model=model, max_tokens=48, messages=[
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": QUESTION + "\n\n" + text},
            ])
            result = invoke(url, data)
            print(json.dumps(dict(result, id=key["id"], arm=arm), ensure_ascii=False), file=fp, flush=True)
            if i % 20 == 0 or i == len(todo):
                print(f"Saved {i}/{len(todo)}", flush=True)


def scores(folder):
    answers = records(folder / "guesses.jsonl")
    index = {(a["id"], a["arm"]): a for a in answers}
    todo = jobs(folder)
    if len(index) != len(answers) or set(index) != {(k["id"], arm) for k, arm, _ in todo}:
        raise ValueError("Incomplete or duplicate guesses")
    for key, arm, text in todo:
        response = index[key["id"], arm]
        try:
            guess = json.loads(response["answer"])["name"]
        except (KeyError, TypeError, json.JSONDecodeError):
            guess = None
        valid = (isinstance(guess, str) and bool(WORD.fullmatch(guess))
                 and response["finish"] == "stop")
        yield dict(file_id=key["file_id"], family=key["stem"], arm=arm,
                   valid=int(valid), match=int(valid and guess == key["stem"]),
                   baseline=int(baseline(text) == key["stem"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--endpoint")
    parser.add_argument("--model")
    parser.add_argument("--csv", type=Path, help="score locally, without inference")
    args = parser.parse_args()
    if args.csv:
        rows = list(scores(args.folder))
        with args.csv.open("x", encoding="utf-8", newline="") as fp:
            writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        for arm in ("visible", "hidden"):
            group = [r for r in rows if r["arm"] == arm]
            print(arm, len(group), {k: sum(r[k] for r in group) for k in ("valid", "match", "baseline")})
    elif args.endpoint and args.model:
        predict(args.folder, args.endpoint, args.model)
    else:
        parser.error("provide --endpoint and --model for prediction or --csv for local scoring")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
