#!/usr/bin/env python3
"""Predict the next Lean name from a raw prefix. Record token scores locally."""

import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import re

if __package__:
    from .review_lean import api_url, post_json, records
    from .theorem_prefixes import PLANT
else:
    from review_lean import api_url, post_json, records
    from theorem_prefixes import PLANT


PARAMS = dict(temperature=0, max_tokens=10, logprobs=5, stream=False)


def run(folder, endpoint, model):
    prompts = folder / "prompts.jsonl"
    url = api_url(endpoint, "completions")
    config = json.dumps([url, model, PARAMS], sort_keys=True).encode()
    digest = hashlib.sha256(config + prompts.read_bytes()).hexdigest()
    jobs = records(prompts)
    path = folder / "responses.jsonl"
    saved = records(path) if path.exists() else []
    if any(r["run"] != digest for r in saved):
        raise ValueError("Run inputs changed")
    done = {r["id"] for r in saved}
    with path.open("a", encoding="utf-8") as out:
        for job in jobs:
            if job["id"] in done:
                continue
            result = post_json(url, dict(PARAMS, prompt=job["prompt"], model=model))
            choice = result["choices"][0]
            tokens = choice["logprobs"]["content"]
            if not tokens or result["model"] != model:
                raise ValueError("Missing token scores or model mismatch")
            record = dict(id=job["id"], run=digest, tokens=tokens, model=model,
                          fingerprint=result.get("system_fingerprint"), usage=result["usage"])
            print(json.dumps(record), file=out, flush=True)
            done.add(job["id"])
            if len(done) == 1 or len(done) % 25 == 0 or len(done) == len(jobs):
                print(f"Saved {len(done)}/{len(jobs)}", flush=True)


def initial_name(tokens):
    """Require a whole, unqualified first word with a visible right boundary."""
    buf = bytearray()
    logp = 0.0
    for token in tokens:
        # A single code point can straddle several tokens.
        buf.extend(token["bytes"])
        logp += token["logprob"]
        text = buf.decode("utf-8", errors="ignore")
        match = re.match(r"^\s*([^\W\d][\w']*)(?=[^\w'.])", text)
        if match:
            return match[1], math.exp(logp)
    return "", None


def scores(folder):
    jobs, replies = (records(folder / name) for name in ("prompts.jsonl", "responses.jsonl"))
    index = {r["id"]: r for r in replies}
    if (len(index) != len(jobs) or len(index) != len(replies)
            or index.keys() != {j["id"] for j in jobs} or len({r["run"] for r in replies}) != 1):
        raise ValueError("Incomplete, duplicate or mixed results")
    for item in sorted(jobs, key=lambda j: (j["pair"], j["group"], j["arm"])):
        reply = index[item["id"]]
        name, prob = initial_name(reply["tokens"])
        tags = {k: item[k] for k in ("id", "pair", "group", "file_id", "line", "stem", "head", "prior", "arm")}
        if "target" in item:
            tags.update({k: item[k] for k in ("peer", "target", "foil")})
            raw = b"".join(bytes(t["bytes"]) for t in reply["tokens"])
            target, foil = item["target"], item["foil"]
            tags.update(target_last=int(item["prompt"].rfind(target) > item["prompt"].rfind(foil)),
                        target_any=int(target.encode() in raw), foil_any=int(foil.encode() in raw))
        if name and name == item.get("target"):
            result = "target"
        elif name and name == item.get("foil"):
            result = "foil"
        elif name == item["head"]:
            result = "published"
        elif name == item["stem"]:
            result = "stem"
        elif name == PLANT:
            result = "planted"
        else:
            result = "other" if name else "unresolved"
        yield dict(tags, result=result, path_probability="" if prob is None else round(prob, 7))


def report(folder, path):
    rows = list(scores(folder))
    with path.open("x", encoding="utf-8", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    counts = Counter((r["group"], bool(r["prior"]), r["arm"], r["result"]) for r in rows)
    for k, n in sorted(counts.items()):
        print(*k, n)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--endpoint")
    parser.add_argument("--model")
    parser.add_argument("--csv", type=Path, help="score saved responses offline")
    args = parser.parse_args()
    if args.csv:
        report(args.folder, args.csv)
    elif args.endpoint and args.model:
        run(args.folder, args.endpoint, args.model)
    else:
        parser.error("provide --endpoint and --model or --csv")
