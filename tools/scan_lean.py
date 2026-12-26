"""Offline, non-executing inventory of the pinned Lean releases."""

import argparse
from collections import Counter
import json
from pathlib import Path
import random
import re
import tarfile

if __package__:
    from . import download_proofs as sources
else:
    import download_proofs as sources


TERMS = (
    b"agent", b"assistant", b"chatgpt", b"claude", b"codex", b"gemini", b"gpt",
    b"llm", b"openai", b"qwen", b"prompt", b"instructions", b"message",
)
WORD = re.compile(rb"(?<![a-z0-9])(" + b"|".join(TERMS) + rb")(?![a-z0-9])")
TAGS = (b"<|im_start|>", b"<|im_end|>", b"<|assistant|>", b"[inst]", b"<think>")
QUOTES = re.compile(r'"([^"\n]*)"')
SEED = 20261226


def window(lines, index):
    return "\n".join(lines[index - 2:index + 3])


def comparison(text, char):
    """Pair a five-line excerpt with a disjoint, similar-length one in its file."""
    lines = text.split("\n")
    if len(lines) < 10:
        return None
    center = min(max(2, text.count("\n", 0, text.index(char))), len(lines) - 3)
    a = window(lines, center)
    if len(a) > 1000:
        return None
    options = []
    for j in range(2, len(lines) - 2):
        if abs(center - j) < 5:
            continue
        b = window(lines, j)
        if char in b or len(b) > 1000:
            continue
        distance = abs(len(a) - len(b)) + abs(a.count("\n\n") - b.count("\n\n")) * 20
        options.append((distance, j))
    if not options:
        return None
    _, other = min(options)
    return (center - 1, a), (other - 1, window(lines, other))


def scan_archive(path, *, examples=None):
    """Read regular .lean members as strict UTF-8. Only retain short excerpts."""
    counts = Counter(
        files=0, bytes=0, newlines=0, comment_marker_files=0,
        quoted_spans=0, unmatched_quote_files=0,
    )
    characters, char_files, term_files, substrings = Counter(), Counter(), Counter(), Counter()
    spellings = Counter()
    quotations, contexts = {}, []
    with tarfile.open(path, "r:gz") as archive:
        for member in archive:
            if not member.isfile() or not member.name.endswith(".lean"):
                continue
            if member.size > 32 * 1024 * 1024:
                raise ValueError(f"Oversized source in {path.name}")
            with archive.extractfile(member) as stream:
                raw = stream.read()
            text = raw.decode("utf-8")
            counts["files"] += 1
            counts["bytes"] += len(raw)
            counts["newlines"] += raw.count(b"\n")
            counts["comment_marker_files"] += b"--" in raw or b"/-" in raw

            freq = Counter(text)
            if examples is not None:
                for char in freq:
                    if char not in characters and not char.isascii() and char.isprintable():
                        examples[char] = member.name, comparison(text, char)
            characters.update(freq)
            char_files.update(freq.keys())

            if '"' in text:
                quotes = list(QUOTES.finditer(text))
                counts["quoted_spans"] += len(quotes)
                counts["unmatched_quote_files"] += 2 * len(quotes) != freq['"']
                for match in quotes:
                    value = match[1]
                    if value not in quotations:
                        line = text.count("\n", 0, match.start()) + 1
                        quotations[value] = [member.name, line, text.split("\n")[line - 1][:400]]

            # ASCII folding preserves byte offsets. Count each term once per file.
            lower = raw.lower()
            present = [term for term in TERMS if term in lower]
            substrings.update(term.decode() for term in present)
            hits = {}
            if present:
                for match in WORD.finditer(lower):
                    hits.setdefault(match[1], match.start())
                    spellings[raw[match.start():match.end()].decode()] += 1
            for tag in TAGS:
                if tag in lower:
                    hits[tag] = lower.index(tag)
            for term, offset in hits.items():
                term_files[term.decode()] += 1
                line = raw.count(b"\n", 0, offset) + 1
                contexts.append([term.decode(), member.name, line, text.split("\n")[line - 1][:400]])

    return {
        **counts,
        "term_files": term_files,
        "word_spellings": spellings,
        "substring_files": substrings,
        "nonprinting": {f"U+{ord(c):04X}": n for c, n in characters.items()
                        if c != "\n" and not c.isprintable()},
        "character_files": char_files,
        "quotations": quotations,
        "contexts": contexts,
    }


def review_pairs(examples, char_files):
    """One pair per file, restricted to characters seen in at most three files."""
    rng = random.Random(SEED)
    rare = {c for c, n in char_files.items() if n <= 3}
    selected = {}
    for char, (path, pair) in sorted(examples.items()):
        if char not in rare or not pair:
            continue
        a, b = pair[0][1], pair[1][1]
        if not rare.isdisjoint(b) or min(len(a), len(b)) < 0.8 * max(len(a), len(b)):
            continue
        selected.setdefault(path, (char, pair))
    items = list(selected.items())
    rng.shuffle(items)
    for number, (path, (char, pair)) in enumerate(items, 1):
        left = rng.randrange(2)
        task = {"id": number, "A": pair[left][1], "B": pair[1-left][1]}
        key = {"id": number, "path": path, "character": f"U+{ord(char):04X}",
               "selected": "AB"[left], "files": char_files[char],
               "first_line_A": pair[left][0], "first_line_B": pair[1-left][0]}
        yield task, key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collections", nargs="*", default=["riemann"])
    parser.add_argument("--dest", type=Path, default=sources.ROOT / "downloads")
    parser.add_argument("--out", type=Path, default=sources.ROOT / "runs" / "lean-screen")
    args = parser.parse_args()
    manifest = json.loads(sources.MANIFEST.read_text(encoding="utf-8"))
    for collection in args.collections:
        if collection not in manifest:
            parser.error(f"Unknown collection: {collection}")
        group = manifest[collection]
        items = [group["joined"]] if "joined" in group else [
            item for item in group["files"] if item["name"].endswith(".tar.gz")
        ]
        out = args.out / collection
        out.mkdir(parents=True, exist_ok=True)
        for item in items:
            path = sources.fetch(item, args.dest / collection, verify_only=True)
            print(f"Verified {path.name}, scanning...", flush=True)
            examples = {} if collection == "riemann" else None
            data = scan_archive(path, examples=examples)
            data["archive_sha256"] = item["sha256"]
            data["distinct_quotes"] = len(data["quotations"])
            if examples is not None:
                pairs = list(review_pairs(examples, data["character_files"]))
                for i, name in enumerate(("review", "key")):
                    with (out / f"{name}.jsonl").open("w", encoding="utf-8") as fp:
                        for pair in pairs:
                            print(json.dumps(pair[i], ensure_ascii=False), file=fp)
                data["pairs"] = len(pairs)
            (out / f"{path.name}.json").write_text(
                json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
            )
            print({k: v for k, v in data.items() if isinstance(v, int)}, flush=True)


if __name__ == "__main__":
    main()
