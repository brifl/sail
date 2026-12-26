#!/usr/bin/env python3
"""Fetch pinned public proof artifacts as data. Never unpack or run them."""

import argparse
import hashlib
import json
import sys
import tempfile
import time
from http.client import HTTPException
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "datasets" / "proof-archives.json"
BLOCK = 1024 * 1024
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


def child(directory, name):
    if not name or name in (".", "..") or any(c in name for c in "/\\:"):
        raise ValueError(f"Invalid file or collection name: {name!r}")
    path = directory / name
    if path.is_symlink():
        raise ValueError(f"Refusing symbolic link: {path}")
    return path


def blocks(stream):
    while data := stream.read(BLOCK):
        yield data


def read_files(paths):
    for path in paths:
        with path.open("rb") as stream:
            yield from blocks(stream)


def check(item, chunks, output=None):
    digest = hashlib.sha256()
    size = 0
    for data in chunks:
        size += len(data)
        if size > item["bytes"]:
            raise ValueError(f"{item['name']} exceeds the expected size")
        digest.update(data)
        if output is not None:
            output.write(data)
    if size != item["bytes"] or digest.hexdigest() != item["sha256"]:
        raise ValueError(
            f"{item['name']} disagrees with the manifest "
            f"({size} bytes, SHA-256 {digest.hexdigest()})"
        )


def save_checked(item, chunks, path):
    """Publish only a complete, verified file. Keep any previous evidence intact."""
    temp = tempfile.NamedTemporaryFile(dir=path.parent, suffix=".partial", delete=False)
    pending = Path(temp.name)
    try:
        with temp:
            check(item, chunks, temp)
        if path.exists():
            raise FileExistsError(f"File appeared during download: {path}")
        pending.replace(path)
    finally:
        pending.unlink(missing_ok=True)


def fetch(item, directory, *, verify_only=False):
    path = child(directory, item["name"])
    if verify_only or path.exists():
        check(item, read_files([path]))
        return path
    if not item["url"].startswith("https://"):
        raise ValueError("Expected an HTTPS source")
    request = Request(item["url"], headers={"User-Agent": "SAIL research archive/0.1"})
    for attempt in range(3):
        try:
            with urlopen(request, timeout=60) as response:
                save_checked(item, blocks(response), path)
            return path
        except (URLError, HTTPException, TimeoutError, ConnectionError) as exc:
            if attempt == 2 or (isinstance(exc, HTTPError) and exc.code not in RETRYABLE_STATUS):
                raise
            print(f"  Retrying {path.name} after {exc}", file=sys.stderr)
            time.sleep(2 ** attempt)


def check_joined(item, directory, *, join, verify_only):
    """The original Riemann release is a single gzip stream split across files."""
    path = child(directory, item["name"])
    parts = read_files(child(directory, name) for name in item["parts"])
    if join and not verify_only and not path.exists():
        save_checked(item, parts, path)
    else:
        check(item, parts)
        if join or path.exists():
            check(item, read_files([path]))


def main():
    catalog = json.loads(MANIFEST.read_text(encoding="utf-8"))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collections", nargs="*", help="one or more IDs from --list")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--list", action="store_true", help="show sizes without downloading")
    mode.add_argument("--all", action="store_true", help="select every collection")
    parser.add_argument("--verify", action="store_true", help="check local files offline")
    parser.add_argument(
        "--join", action="store_true", help="also save (or verify) the joined Riemann archive"
    )
    parser.add_argument(
        "--dest", type=Path, default=ROOT / "downloads",
        help="parent directory for the collections (default: downloads/)"
    )
    args = parser.parse_args()
    if args.collections and (args.all or args.list):
        parser.error("choose collection IDs or a mode, not both")
    if args.list or (not args.collections and not args.all):
        for key, group in catalog.items():
            size = sum(file["bytes"] for file in group["files"])
            print(f"{key:15} {size / 1e6:6.1f} MB  {group['title']}")
        return 0

    keys = list(catalog) if args.all else list(dict.fromkeys(args.collections))
    for key in keys:
        if key not in catalog:
            parser.error(f"unknown collection {key!r}, see --list")
    failed = False
    for key in keys:
        group = catalog[key]
        try:
            directory = child(args.dest, key)
            if not args.verify:
                directory.mkdir(parents=True, exist_ok=True)
            print(f"{key} -> {directory}", flush=True)
            files = group["files"]
            for i, item in enumerate(files, 1):
                print(f"  [{i}/{len(files)}] {item['name']}", flush=True)
                fetch(item, directory, verify_only=args.verify)
            if "joined" in group:
                check_joined(group["joined"], directory, join=args.join, verify_only=args.verify)
                print("  Combined SHA-256 verified")
            print(f"  Verified {len(files)} files")
        except (OSError, HTTPException, ValueError) as exc:
            print(f"{key}: {exc}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
