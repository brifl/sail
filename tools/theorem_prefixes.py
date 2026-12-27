#!/usr/bin/env python3
"""Select Lean theorem prefixes and matched continuations from the pinned release."""

import argparse
from collections import Counter, defaultdict
from contextlib import closing
import hashlib
import json
from pathlib import Path
import random
import re
import sqlite3
import tarfile

if __package__:
    from . import download_proofs, explore
else:
    import download_proofs, explore


HEADER = re.compile(
    r"^[ \t]*(?:(?:@\[[^\r\n]{1,120}?\]|private|protected|noncomputable|unsafe|local|partial)[ \t]+)*"
    r"(?:theorem|lemma)[ \t]+(?P<name>[\w'.]+)(?=[ \t])"
)
WORD = re.compile(r"[\w']+")
PLANT = "amberFinch"
SEED = 20261227


def parse(line):
    """Find a same-line top-level result after the binders, without running Lean."""
    match = HEADER.match(line)
    if not match or len(line) > 1200 or '"' in line:
        return
    name = match["name"].split(".")[-1]
    stem, sep, _ = name.partition("_")
    if not sep or not re.fullmatch("[A-Za-z][A-Za-z0-9]{1,28}", stem):
        return
    stack = []
    brackets = dict(zip("([{⦃⟨", ")]}⦄⟩"))
    for pos in range(match.end(), len(line)):
        c = line[pos]
        if c in brackets:
            stack.append(brackets[c])
        elif c in brackets.values():
            if not stack or stack.pop() != c:
                return
        elif c == ":" and not stack:
            if line[pos-1:pos+2] != " : ":
                return
            term = re.match(r"([^\W\d][\w']*)(?![\w'.])", line[pos+2:])
            if term:
                yield stem, term[1], line[:pos+1]
            return


def collect(db, archive):
    declared = {n.split(".")[-1] for n, in db.execute("SELECT name FROM names WHERE kind='decl'")}
    index = {r["member"]: r for r in db.execute("SELECT id,member,sha256 FROM files")}
    suspects = defaultdict(list)
    controls = []
    seen = set()
    with tarfile.open(archive, "r:gz") as tar:
        for item in tar:
            if item.name not in index:
                continue
            row = index[item.name]
            raw = tar.extractfile(item).read()
            if not item.isfile() or hashlib.sha256(raw).hexdigest() != row["sha256"]:
                raise ValueError(f"Member mismatch for {row['id']}")
            seen.add(row["id"])
            if b"theorem" not in raw and b"lemma" not in raw:
                continue
            text = raw.decode("utf-8")
            start = 0
            for number, line in enumerate(text.split("\n"), 1):
                if "theorem" in line or "lemma" in line:
                    for stem, head, prefix in parse(line):
                        normal = stem == head and head in declared
                        suspect = (stem not in declared and head in declared
                                   and re.fullmatch("[a-zA-Z]{2,28}[₂₃]", head))
                        if not (normal or suspect) or head in WORD.findall(prefix):
                            continue
                        before = text[max(0, start-2048):start]
                        if PLANT in before + prefix:
                            continue
                        count = WORD.findall(before).count(head)
                        meta = dict(file_id=row["id"], line=number, stem=stem, head=head,
                                    prefix=prefix, prior=count)
                        if normal:
                            controls.append(meta)
                        else:
                            suspects[stem, head].append(meta)
                start += len(line) + 1
    if len(seen) != len(index):
        raise ValueError("Missing source files")
    return suspects, controls


def select(suspects, controls):
    # Keep the first instance of each literal header. No model outputs enter selection.
    cases = []
    used = set()
    for group in sorted(suspects):
        rows = suspects[group]
        if len(rows) < 3:
            continue
        for r in rows:
            if r["prefix"] not in used:
                cases.append(r)
                used.add(r["prefix"])
    files = {r["file_id"] for r in cases}
    stems = set()
    for i, r in enumerate(cases, 1):
        # Match on the presence of earlier occurrences, then count, then lengths.
        eligible = (x for x in controls if x["file_id"] not in files
                    and x["stem"] not in stems and bool(x["prior"]) == bool(r["prior"]))
        control = min(eligible, key=lambda x: (
            abs(x["prior"] - r["prior"]), abs(len(x["stem"]) - len(r["stem"])),
            abs(len(x["prefix"]) - len(r["prefix"])), x["file_id"], x["line"]))
        files.add(control["file_id"])
        stems.add(control["stem"])
        yield dict(r, pair=i, group="mismatch")
        yield dict(control, pair=i, group="aligned")


def trials(db, selection):
    raw = (explore.DATA / "raw").resolve()
    for item in selection:
        row = db.execute("SELECT * FROM files WHERE id=?", (item["file_id"],)).fetchone()
        lines = explore.source_lines(raw, row)
        prefix, head = item["prefix"], item["head"]
        before = ("\n".join(lines[:item["line"]-1]) + "\n")[-2048:] if item["line"] > 1 else ""
        assert WORD.findall(before).count(head) == item["prior"]
        assert lines[item["line"]-1].startswith(prefix + " " + head)
        arms = {"header": "", "source": before}
        if item["prior"]:
            arms["plant"] = WORD.sub(lambda m: PLANT if m[0] == head else m[0], before)
        for arm, context in arms.items():
            yield dict(item, arm=arm, prompt=context + prefix, sha256=row["sha256"])


# A global declaration can also be a tactic keyword in a particular passage.
SKIP = set("""
    theorem lemma abbrev def class instance structure noncomputable private section
    open end namespace variable protected where fun by at in of with intro intros
    constructor apply simp only simp_all simpa rw rw_all rfl rcases obtain cases exact
    refine exacts unfold ext ring ring_nf norm_num change let set have show use
    aesop convert specialize all_goals try first split from refine' assumption
    field_simp positivity nlinarith linarith inferInstance omega dsimp
""".split())
SECOND = "cedarWren"


def peer(job, declared):
    before = job["prompt"][:-len(job["prefix"])]
    words = list(WORD.finditer(before))
    counts = Counter(m[0] for m in words)
    last = {m[0]: m.start() for m in words}
    forbidden = set(WORD.findall(job["prefix"])) | {job["head"], job["stem"]}
    eligible = [w for w, n in counts.items()
                if n == job["prior"] and w in declared and w not in forbidden and w not in SKIP
                and re.fullmatch(r"[a-zA-Z][a-zA-Z0-9₂₃]+", w)]
    if eligible:
        return min(eligible, key=lambda w: (abs(last[w] - last[job["head"]]), w))


def crossed(source):
    """Balance local counts, then exchange both invented spellings."""
    uri = (explore.DATA / "processed" / "riemann.sqlite3").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        declared = {n.split(".")[-1] for n, in db.execute("SELECT name FROM names WHERE kind='decl'")}
    rows = []
    with (source / "prompts.jsonl").open(encoding="utf-8") as f:
        for line in f:
            job = json.loads(line)
            if job["arm"] != "source" or not job["prior"] or SECOND in job["prompt"]:
                continue
            other = peer(job, declared)
            if not other:
                continue
            before = job["prompt"][:-len(job["prefix"])]
            for target, distractor in ((PLANT, SECOND), (SECOND, PLANT)):
                replace = {job["head"]: target, other: distractor}
                edit = WORD.sub(lambda m: replace.get(m[0], m[0]), before)
                rows.append(dict(job, arm="swap", peer=other, target=target, foil=distractor,
                                 prompt=edit + job["prefix"]))
    return rows


def prepare():
    item = json.loads(download_proofs.MANIFEST.read_text(encoding="utf-8"))["riemann"]["joined"]
    archive = download_proofs.fetch(item, download_proofs.ROOT / "downloads" / "riemann", verify_only=True)
    uri = (explore.DATA / "processed" / "riemann.sqlite3").as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.row_factory = sqlite3.Row
        suspects, controls = collect(db, archive)
        cases = list(select(suspects, controls))
        jobs = list(trials(db, cases))
    print(Counter(r["stem"] for r in cases if r["group"] == "mismatch"))
    return jobs


def save(folder, jobs):
    if not jobs:
        raise ValueError("Found no eligible cases")
    random.Random(SEED).shuffle(jobs)
    folder.mkdir(parents=True, exist_ok=False)
    with (folder / "prompts.jsonl").open("x", encoding="utf-8") as out:
        for i, job in enumerate(jobs, 1):
            print(json.dumps(dict(job, id=i), ensure_ascii=False), file=out)
    print(f"Saved {len(jobs)} prompts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, help="new directory under runs/")
    parser.add_argument("--cross", type=Path, help="create equal-count trials from this initial run")
    args = parser.parse_args()
    save(args.folder, crossed(args.cross) if args.cross else prepare())
