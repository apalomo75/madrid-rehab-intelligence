"""Bounded ZIP intake into a content-addressed, non-executable private store."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from madrid_rehab.session66_master import digest


@dataclass(frozen=True)
class Limits:
    archive: int = 1024**3
    member: int = 512 * 1024**2
    expanded: int = 2 * 1024**3
    entries: int = 20000
    depth: int = 8


def blob_path(store, sha):
    return store / "blobs" / sha[:2] / sha


def preserve(stream, store, limit):
    store.mkdir(mode=0o700, parents=True, exist_ok=True)
    checksum = hashlib.sha256()
    size = 0
    with tempfile.NamedTemporaryFile(dir=store) as temporary:
        while chunk := stream.read(1024**2):
            size += len(chunk)
            if size > limit:
                raise ValueError("Uncompressed size limit exceeded")
            checksum.update(chunk)
            temporary.write(chunk)
        temporary.flush()
        sha = checksum.hexdigest()
        target = blob_path(store, sha)
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        if target.exists():
            if target.stat().st_size != size or digest(target) != sha:
                raise ValueError("Stored blob is inconsistent")
        else:
            try:
                os.link(temporary.name, target)
            except FileExistsError:
                if digest(target) != sha:
                    raise ValueError("Concurrent blob mismatch") from None
        return sha, size


def inspect_zip(path: Path, store: Path, limits: Limits = Limits()):
    if path.stat().st_size > limits.archive:
        raise ValueError("ZIP size limit exceeded")
    sha = digest(path)
    cache = store / "packages" / f"{sha}.json"
    limit_values = vars(limits)
    if cache.exists():
        cached = json.loads(cache.read_bytes())
        if cached["limits"] == limit_values:
            return cached
    with path.open("rb") as stream:
        package, size = preserve(stream, store, limits.archive)
    if package != sha:
        raise ValueError("ZIP changed while copying")
    manifest = {
        "package_id": sha,
        "name": path.name,
        "bytes": size,
        "limits": limit_values,
        "resources": [],
    }
    resources = manifest["resources"]
    expanded = entries = 0

    def scan(blob, parents, depth):
        nonlocal expanded, entries
        if depth > limits.depth:
            raise ValueError("ZIP nesting limit exceeded")
        with zipfile.ZipFile(blob) as archive:
            names = set()
            for item in archive.infolist():
                entries += 1
                name = item.orig_filename
                pure = PurePosixPath(name)
                mode = stat.S_IFMT(item.external_attr >> 16)
                if entries > limits.entries:
                    raise ValueError("ZIP entry limit exceeded")
                if (
                    not pure.parts
                    or pure.is_absolute()
                    or ".." in pure.parts
                    or any(char in name for char in "\\:\x00")
                    or pure.as_posix().casefold() in names
                    or mode not in {0, stat.S_IFREG, stat.S_IFDIR}
                ):
                    raise ValueError(f"Unsafe ZIP member: {name!r}")
                names.add(pure.as_posix().casefold())
                if item.is_dir():
                    continue
                route = [*parents, name]
                extension = pure.suffix.lower().lstrip(".")
                row = {
                    "route": route,
                    "format": extension,
                    "bytes": item.file_size,
                    "crc32": f"{item.CRC:08x}",
                    "state": "captured",
                    "sha256": None,
                }
                resources.append(row)
                if item.flag_bits & 1:
                    row["state"] = "encrypted"
                    continue
                if item.file_size > limits.member or expanded + item.file_size > limits.expanded:
                    raise ValueError(f"ZIP expansion limit: {name!r}")
                try:
                    with archive.open(item) as stream:
                        row["sha256"], actual = preserve(
                            stream, store, min(limits.member, limits.expanded - expanded)
                        )
                    if actual != item.file_size:
                        raise ValueError(f"ZIP size mismatch: {name!r}")
                    expanded += actual
                except (zipfile.BadZipFile, NotImplementedError, RuntimeError) as exc:
                    row.update(state="read_error", error=str(exc))
                    continue
                if extension == "zip":
                    try:
                        scan(blob_path(store, row["sha256"]), route, depth + 1)
                    except zipfile.BadZipFile as exc:
                        row.update(state="read_error", error=str(exc))

    scan(blob_path(store, sha), [], 0)
    manifest["expanded"] = expanded
    cache.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=cache.parent, delete=False) as temporary:
        temporary.write(json.dumps(manifest, ensure_ascii=False).encode())
        temp = Path(temporary.name)
    temp.replace(cache)
    return manifest
