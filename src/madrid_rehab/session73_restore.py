"""Build a portable S71 restore archive from verified S72 inputs."""

import argparse
import hashlib
import io
import json
import tarfile
from pathlib import Path, PurePosixPath
from subprocess import PIPE, Popen

from madrid_rehab.session70 import ROOT, digest

DEFAULT = ROOT / "data/private/session_73/restore_s71"
MANIFEST = ROOT / "reports/session_72/backup_manifest.json"


class Volumes:
    def __init__(self, directory, limit):
        self.directory = directory
        self.limit = limit
        self.files = []
        self.remaining = 0
        self.stream = None

    def write(self, data):
        data = memoryview(data)
        size = len(data)
        while data:
            if not self.remaining:
                self.close()
                path = self.directory / f"s71.tar.gz.{len(self.files) + 1:03d}"
                self.stream = path.open("xb")
                self.files.append(path)
                self.remaining = self.limit
            chunk = min(len(data), self.remaining)
            self.stream.write(data[:chunk])
            self.remaining -= chunk
            data = data[chunk:]
        return size

    def close(self):
        if self.stream:
            self.stream.close()
            self.stream = None


def build(output, limit):
    report = json.loads(MANIFEST.read_bytes())
    all_files = [report["sqlite_backup"], *report["dependencies"]]
    inputs = []
    for item in all_files:
        source = ROOT / item["path"]
        if item["status"] != "verified":
            raise ValueError(f"Unverified dependency: {source}")
        if item["kind"] == "sqlite_backup":
            name = "data/private/session_71/master_session71.sqlite"
        elif source.is_absolute() and not source.is_relative_to(ROOT):
            name = f"originals/{source.name}"
        else:
            name = source.relative_to(ROOT).as_posix()
        if ".." in PurePosixPath(name).parts:
            raise ValueError(name)
        inputs.append((source, name, item))
    if len({name for _, name, _ in inputs}) != len(inputs):
        raise ValueError("Duplicate restoration paths")
    output.mkdir(parents=True, mode=0o700)
    volumes = Volumes(output, limit)
    inventory = {
        name: {"sha256": item["sha256"], "bytes": item["bytes"], "kind": item["kind"]}
        for _, name, item in inputs
    }
    checksum = "".join(f"{item['sha256']}  {name}\n" for name, item in inventory.items()).encode()
    try:
        with tarfile.open(fileobj=volumes, mode="w|gz", compresslevel=3) as archive:
            for source, name, item in inputs:
                if digest(source) != item["sha256"]:
                    raise ValueError(f"Input changed: {name}")
                info = tarfile.TarInfo(name)
                info.size, info.mode = item["bytes"], 0o600
                with source.open("rb") as stream:
                    archive.addfile(info, stream)
            info = tarfile.TarInfo("RESTORED_FILES.sha256")
            info.size, info.mode = len(checksum), 0o600
            archive.addfile(info, io.BytesIO(checksum))
    finally:
        volumes.close()
    entries = [
        {"name": p.name, "bytes": p.stat().st_size, "sha256": digest(p)} for p in volumes.files
    ]
    (output / "manifest.json").write_text(
        json.dumps({"volumes": entries, "files": inventory}, indent=2)
    )
    (output / "SHA256SUMS").write_text("".join(f"{x['sha256']}  {x['name']}\n" for x in entries))
    (output / "RESTAURAR.md").write_text(
        "# Restaurar S71\n\n"
        "Desde la carpeta del paquete, en Linux con GNU tar, ejecutar en un directorio nuevo.\n\n"
        "```bash\nset -e\nsha256sum -c SHA256SUMS\nmkdir restauracion-s71\n"
        "cat s71.tar.gz.[0-9][0-9][0-9] | tar -xzf - -C restauracion-s71\n"
        "(cd restauracion-s71 && sha256sum -c RESTORED_FILES.sha256)\n```\n\n"
        "Conservar el árbol relativo y colocar sus datos en una copia limpia del repositorio. "
        "Para revalidar el ZIP histórico, apuntar MADRID_REHAB_BOTDOT_ZIP al archivo de originals/. "
        "Proteger el directorio y los volúmenes como datos privados.\n"
    )
    print(len(inventory), "archivos y", len(entries), "volúmenes", flush=True)


def verify(output):
    """Check volumes and every restored payload without writing another full copy."""
    manifest = json.loads((output / "manifest.json").read_bytes())
    paths = []
    for index, volume in enumerate(manifest["volumes"], 1):
        name = f"s71.tar.gz.{index:03d}"
        path = output / name
        if (
            volume["name"] != name
            or path.stat().st_size != volume["bytes"]
            or digest(path) != volume["sha256"]
        ):
            raise ValueError(f"Bad volume: {name}")
        paths.append(path)
    expected = manifest["files"]
    seen = set()
    with Popen(["cat", *paths], stdout=PIPE) as stream:
        assert stream.stdout is not None
        with tarfile.open(fileobj=stream.stdout, mode="r|gz") as archive:
            for member in archive:
                if not member.isfile() or member.name in seen:
                    raise ValueError(f"Unexpected member: {member.name}")
                seen.add(member.name)
                with archive.extractfile(member) as payload:
                    if member.name == "RESTORED_FILES.sha256":
                        checks = "".join(
                            f"{item['sha256']}  {name}\n" for name, item in expected.items()
                        )
                        if payload.read() != checks.encode():
                            raise ValueError("Restored file list mismatch")
                    elif (
                        member.name not in expected
                        or member.size != expected[member.name]["bytes"]
                        or hashlib.file_digest(payload, "sha256").hexdigest()
                        != expected[member.name]["sha256"]
                    ):
                        raise ValueError(f"Bad restored payload: {member.name}")
        # tarfile can stop at the end marker before consuming trailing gzip bytes.
        while stream.stdout.read(1024 * 1024):
            pass
        if stream.wait() or seen != set(expected) | {"RESTORED_FILES.sha256"}:
            raise ValueError("Incomplete restoration stream")
    return {"files_verified": len(expected), "volumes_verified": len(paths), "ok": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT)
    parser.add_argument("--volume-mib", type=int, default=1024)
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    if args.verify:
        result = verify(args.output)
        (args.output / "verification.json").write_text(json.dumps(result, indent=2))
        print(result, flush=True)
        return
    if args.volume_mib < 1:
        parser.error("--volume-mib debe ser positivo")
    build(args.output, args.volume_mib * 1024**2)


if __name__ == "__main__":
    main()
