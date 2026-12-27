#!/usr/bin/env python3
"""Extract pinned public proof archives as data, without invoking Lean or tar commands."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tarfile
import tempfile
import unicodedata

if __package__:
    from . import download_proofs as sources
else:
    import download_proofs as sources


RAW = sources.ROOT / "datasets" / "raw"
SUFFIX = ".tar.gz"
FALLBACK = "__sail__"
INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f\ud800-\udfff]')
DEVICE = re.compile(
    r"(?:CON|CONIN\$|CONOUT\$|PRN|AUX|NUL|COM[0-9¹²³]|LPT[0-9¹²³]) *(?:\.|$)", re.I
)


def archive_items(manifest, collections):
    """Yield whole archives, using the joined Riemann file in place of its parts."""
    for key in dict.fromkeys(collections):
        group = manifest[key]
        if "joined" in group:
            yield key, group["joined"]
        else:
            for item in group["files"]:
                if item["name"].endswith(SUFFIX):
                    yield key, item


def local_archive(downloads, key, item):
    """Join already downloaded parts when necessary. No network access."""
    directory = downloads / key
    path = directory / item["name"]
    if "parts" in item and not path.exists():
        sources.check_joined(item, directory, join=True, verify_only=False)
    return path


def _portable(part):
    return bool(
        part and not part.endswith((" ", ".")) and not INVALID.search(part)
        and not DEVICE.match(part)
    )


def _check_type(path, expected):
    info = os.lstat(path)
    if not expected(info.st_mode) or (
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise ValueError(f"Refusing unexpected file type or link: {path}")


def _directory(path):
    try:
        _check_type(path, stat.S_ISDIR)
    except FileNotFoundError:
        try:
            path.mkdir()
        except FileExistsError:
            _check_type(path, stat.S_ISDIR)


class _Layout:
    """Preserve portable names. Use a reserved, sharded namespace for exceptions."""

    def __init__(self, base):
        self.base = base
        self.directories = {}
        self.files = set()

    def path(self, member, number):
        if member.startswith("/") or "\\" in member or re.match(r"^[A-Za-z]:", member):
            raise ValueError(f"Absolute or Windows path: {member!r}")
        parts = [p for p in member.split("/") if p and p != "."]
        if not parts or ".." in parts:
            raise ValueError(f"Invalid member path: {member!r}")
        result = "/".join(parts)
        # Keep paths usable by Windows clients without extended path support.
        full = f"{self.base}/{result}"
        if (
            parts[0].casefold() != FALLBACK and all(map(_portable, parts))
            and len(full.encode("utf-16-le")) <= 480 and len(result.encode()) <= 255
            and self._reserve(parts)
        ):
            return result

        ext = os.path.splitext(parts[-1])[1]
        if not re.fullmatch(r"\.[A-Za-z0-9]{1,12}", ext):
            ext = ".bin"
        parts = [FALLBACK, f"{number // 1000:04}", f"{number:08}{ext}"]
        if not self._reserve(parts):
            raise ValueError(f"Duplicate fallback: {parts!r}")
        return "/".join(parts)

    def _reserve(self, parts):
        parent = ""
        for part in parts[:-1]:
            parent = f"{parent}/{part}" if parent else part
            key = unicodedata.normalize("NFC", parent).casefold()
            if key in self.files or self.directories.get(key, parent) != parent:
                return False
            if key not in self.directories:
                _directory(self.base / parent)
                self.directories[key] = parent
        key = unicodedata.normalize("NFC", "/".join(parts)).casefold()
        if key in self.directories or key in self.files:
            return False
        self.files.add(key)
        return True


def _save(path, stream, size):
    """Exclusive creation or byte-for-byte comparison. Ignore all archive attributes."""
    digest = hashlib.sha256()
    try:
        output = open(path, "xb")
    except FileExistsError:
        _check_type(path, stat.S_ISREG)
        output = open(path, "rb")
    writing = output.writable()
    count = 0
    with output:
        for data in sources.blocks(stream):
            if writing:
                output.write(data)
            elif output.read(len(data)) != data:
                raise FileExistsError(f"Different contents: {path}")
            count += len(data)
            digest.update(data)
        if not writing and output.read(1):
            raise FileExistsError(f"Different length: {path}")
    if count != size:
        raise ValueError(f"Unexpected member size: {path}")
    return digest.hexdigest()


def _publish(pending, target):
    """Publish atomically without replacing a previous index, including on POSIX."""
    try:
        if os.name == "nt":
            pending.rename(target)
        else:
            os.link(pending, target)
    except FileExistsError:
        _check_type(target, stat.S_ISREG)
        with pending.open("rb") as new, target.open("rb") as old:
            if any(old.read(len(data)) != data for data in sources.blocks(new)) or old.read(1):
                raise FileExistsError(f"Different index: {target}") from None


def extract_archive(archive_path, raw_root, collection, item):
    """Verify compressed bytes and return the completed JSONL map of regular members.

    Use a private output directory with no concurrent writers to this archive.
    Only complete, byte-identical files will be reused after interruption.
    """
    stem = item["name"].removesuffix(SUFFIX)
    if stem == item["name"] or not _portable(stem) or not _portable(collection):
        raise ValueError("Invalid collection or archive name")
    folder = Path(raw_root).absolute() / collection
    base = folder / stem
    target = folder / (stem + ".jsonl")
    _check_type(archive_path, stat.S_ISREG)
    with open(archive_path, "rb") as source:
        sources.check(item, sources.blocks(source))
        source.seek(0)
        for parent in reversed(base.parents):
            _directory(parent)
        _directory(base)
        layout = _Layout(base)
        temp = tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", newline="\n", dir=folder, suffix=".partial", delete=False
        )
        pending = Path(temp.name)
        try:
            with temp, tarfile.open(fileobj=source, mode="r:gz") as archive:
                number = 0
                while (entry := archive.next()) is not None:
                    archive.members.clear()  # Never resolve links or retain 100k+ headers.
                    if not entry.isfile():
                        continue
                    number += 1
                    local = layout.path(entry.name, number)
                    with archive.extractfile(entry) as stream:
                        digest = _save(base / local, stream, entry.size)
                    row = {
                        "member": entry.name, "path": f"{collection}/{stem}/{local}",
                        "bytes": entry.size, "sha256": digest,
                    }
                    temp.write(json.dumps(row, separators=(",", ":")) + "\n")
            _publish(pending, target)
        finally:
            pending.unlink(missing_ok=True)
    return target


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("collections", nargs="*")
    parser.add_argument("--all", action="store_true", help="extract all pinned archives")
    parser.add_argument("--dest", type=Path, default=sources.ROOT / "downloads")
    parser.add_argument("--raw", type=Path, default=RAW)
    args = parser.parse_args()
    manifest = json.loads(sources.MANIFEST.read_text(encoding="utf-8"))
    if bool(args.collections) == args.all:
        parser.error("provide collection IDs or --all")
    if unknown := set(args.collections) - manifest.keys():
        parser.error(f"unknown collections: {sorted(unknown)}")
    try:
        for key, item in archive_items(manifest, args.collections or manifest):
            source = local_archive(args.dest, key, item)
            print(f"Extracting {source}", flush=True)
            print(extract_archive(source, args.raw, key, item), flush=True)
    except (OSError, EOFError, ValueError, tarfile.TarError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
