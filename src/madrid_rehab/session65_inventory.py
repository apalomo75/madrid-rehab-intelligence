"""Audit and stage the private BOTDOT package without executing its contents."""

import argparse
import csv
import hashlib
import io
import json
import os
import re
import shutil
import sqlite3
import stat
from collections import Counter
from contextlib import closing
from pathlib import Path, PurePosixPath
from zipfile import ZipFile

SOURCE_FIELDS = re.compile(r"url|fuente|source", re.I)
PLACE_FIELDS = re.compile(r"municip|^ine$|cod.*ine|distrito|comunidad_autonoma", re.I)
DATE_FIELDS = re.compile(r"fecha|^an[oó]$|^año_|corte|ejercicio|date", re.I)
KEY_FIELDS = re.compile(r"(^id($|_)|nif|cif|rc14|referencia_catastral|expediente|^ndp$|bdns)", re.I)


def sha256(data):
    return hashlib.sha256(data).hexdigest()


def write_csv(path, rows):
    fields = list(dict.fromkeys(key for row in rows for key in row))
    with path.open("x", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def inspect_archive(archive, label, base, rows, payloads):
    names = set()
    for member in archive.infolist():
        name = member.filename
        path = PurePosixPath(name)
        mode = member.external_attr >> 16
        if (
            path.is_absolute()
            or ".." in path.parts
            or "\\" in name
            or ":" in name
            or not path.parts
            or "\x00" in member.orig_filename
            or str(path).casefold() in names
            or stat.S_IFMT(mode) not in (0, stat.S_IFREG, stat.S_IFDIR)
            or member.flag_bits & 1
        ):
            raise ValueError(f"Unsafe archive member in {label}: {name!r}")
        names.add(str(path).casefold())
        if member.is_dir():
            continue
        data = archive.read(member)
        if len(data) != member.file_size:
            raise ValueError(f"Member size mismatch in {label}: {name!r}")
        target = base / path
        suffix = path.suffix.casefold()
        script = suffix in {
            ".py",
            ".sql",
            ".sh",
            ".bat",
            ".ps1",
            ".exe",
            ".js",
            ".vbs",
            ".dll",
        } or data.startswith((b"#!", b"\x7fELF"))
        row = {
            "archive": label,
            "member": name,
            "staged_path": str(target),
            "compressed_bytes": member.compress_size,
            "uncompressed_bytes": member.file_size,
            "sha256": sha256(data),
            "crc32": f"{member.CRC:08x}",
            "script_or_executable": script or bool(mode & 0o111),
            "permissions_in_zip": oct(mode & 0o777),
        }
        rows.append(row)
        if target in payloads:
            raise ValueError(f"Staging path collision: {target}")
        payloads[target] = data
        if suffix == ".zip":
            nested_base = PurePosixPath(path.stem) if not base.parts else target.with_suffix("")
            with ZipFile(io.BytesIO(data)) as nested:
                inspect_archive(nested, f"{label}!/{name}", nested_base, rows, payloads)


def profile_records(records, fields):
    places = Counter()
    sources = Counter()
    dates = Counter()
    keys = {field: Counter() for field in fields if KEY_FIELDS.search(field)}
    positions = [
        (idx, field, bool(PLACE_FIELDS.search(field)), bool(DATE_FIELDS.search(field)))
        for idx, field in enumerate(fields)
        if SOURCE_FIELDS.search(field)
        or PLACE_FIELDS.search(field)
        or DATE_FIELDS.search(field)
        or field in keys
    ]
    count = 0
    for record in records:
        if len(record) != len(fields):
            raise ValueError(f"Row {count + 1} has {len(record)} values for {len(fields)} fields")
        count += 1
        for idx, field, place, date in positions:
            value = record[idx]
            if value is None or value == "":
                continue
            value = str(value).strip()
            if place:
                places[value] += 1
            if date:
                dates[value] += 1
            if field in keys:
                keys[field][value] += 1
            if SOURCE_FIELDS.search(field):
                if match := re.search(r"https?://([^/\s?#]+)", value):
                    sources[match[1].lower()] += 1
    return {
        "records": count,
        "columns": json.dumps(fields, ensure_ascii=False),
        "territories": json.dumps(places, ensure_ascii=False, sort_keys=True),
        "source_domains": json.dumps(sources, sort_keys=True),
        "dates": json.dumps(sorted(dates)),
        "key_profile": json.dumps(
            {
                field: {
                    "nonempty": sum(values.values()),
                    "distinct": len(values),
                    "repeated_rows": sum(values.values()) - len(values),
                }
                for field, values in keys.items()
            }
        ),
    }


def profile_file(path, data):
    suffix = path.suffix.casefold()
    if suffix in {".csv", ".tsv"}:
        text = data.decode("utf-8-sig")
        delimiter = "\t" if suffix == ".tsv" else ";" if ";" in text.splitlines()[0] else ","
        reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter, strict=True)
        return [{"format": suffix[1:], **profile_records(reader, next(reader, []))}]
    if suffix == ".geojson":
        obj = json.loads(data)
        features = obj["features"]
        fields = sorted({key for feature in features for key in feature["properties"]})
        records = ([feature["properties"].get(key) for key in fields] for feature in features)
        return [
            {
                "format": "geojson",
                **profile_records(records, fields),
                "detail": json.dumps(
                    Counter(
                        feature["geometry"]["type"] if feature["geometry"] else "null"
                        for feature in features
                    )
                ),
            }
        ]
    if suffix in {".txt", ".sql"}:
        lines = data.decode("utf-8-sig").splitlines()
        return [
            {
                "format": suffix[1:],
                "records": len(lines),
                "detail": "Documentación no confiable; SQL inventariado sin ejecutar"
                if suffix == ".sql"
                else "Documentación operativa BOTDOT revisada",
            }
        ]
    if suffix != ".zip":
        raise ValueError(f"Unrecognized resource: {path}")
    return [{"format": "zip", "detail": "Contenedor desglosado en el inventario ZIP"}]


def profile_sqlite(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema = OFF")
        db.execute("PRAGMA query_only = ON")
        integrity = db.execute("PRAGMA integrity_check").fetchall()
        if integrity != [("ok",)]:
            raise ValueError(f"Incoming SQLite integrity check failed: {path}")
        for kind, name, ddl in db.execute(
            "SELECT type, name, sql FROM sqlite_schema WHERE type IN ('table', 'view')"
            " AND name NOT LIKE 'sqlite_%' ORDER BY type, name"
        ):
            if kind == "view":
                yield {
                    "format": "sqlite_view",
                    "dataset": name,
                    "detail": ddl,
                }
                continue
            if ddl and ddl.upper().startswith("CREATE VIRTUAL TABLE"):
                raise ValueError(f"Unexpected virtual table: {name}")
            quoted = '"' + name.replace('"', '""') + '"'
            records = db.execute(f"SELECT * FROM {quoted}")
            fields = [field[0] for field in records.description]
            yield {"format": "sqlite_table", "dataset": name, **profile_records(records, fields)}


def compare_representations(stage):
    """Compare same-schema CSV and SQLite representations without running views."""
    for lot in sorted(stage.glob("Madrid*")):
        (db_file,) = lot.rglob("*.sqlite")
        with closing(
            sqlite3.connect(db_file.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as db:
            db.execute("PRAGMA trusted_schema = OFF")
            db.execute("PRAGMA query_only = ON")
            tables = {}
            for (name,) in db.execute(
                "SELECT name FROM sqlite_schema WHERE type='table' "
                "AND name NOT LIKE 'sqlite_%' ORDER BY name"
            ):
                quoted = '"' + name.replace('"', '""') + '"'
                records = db.execute(f"SELECT * FROM {quoted}")
                fields = tuple(field[0] for field in records.description)
                bag = Counter(
                    tuple("" if value is None else str(value) for value in record)
                    for record in records
                )
                tables.setdefault(fields, []).append((name, bag))
        for path in sorted(lot.rglob("*.csv")):
            with path.open(encoding="utf-8-sig", newline="") as file:
                reader = csv.reader(file, delimiter=";")
                fields = tuple(next(reader))
                if fields not in tables:
                    continue
                csv_bag = Counter(map(tuple, reader))
            csv_rows = sum(csv_bag.values())
            for name, sqlite_bag in tables[fields]:
                sqlite_rows = sum(sqlite_bag.values())
                common = sum((csv_bag & sqlite_bag).values())
                shared = ""
                for field in ("id_observacion", "id_evidencia"):
                    if field in fields:
                        index = fields.index(field)
                        shared = len(
                            {record[index] for record in csv_bag}
                            & {record[index] for record in sqlite_bag}
                        )
                        break
                relation = "solape_parcial"
                if csv_rows == sqlite_rows == common:
                    relation = "equivalente"
                elif csv_rows == common:
                    relation = "subconjunto"
                elif shared == csv_rows:
                    relation = "mismos_identificadores_diferencias_de_serializacion_o_contenido"
                yield {
                    "lot": lot.name,
                    "csv_path": str(path.relative_to(lot)),
                    "sqlite_file": db_file.name,
                    "sqlite_table": name,
                    "csv_rows": csv_rows,
                    "sqlite_rows": sqlite_rows,
                    "identical_full_rows": common,
                    "shared_ids": shared,
                    "relation": relation,
                }


def audit(source, stage, reports):
    rows = []
    payloads = {}
    with ZipFile(source) as archive:
        inspect_archive(archive, source.name, PurePosixPath(), rows, payloads)
    staged_names = {str(path).casefold() for path in payloads}
    if len(staged_names) != len(payloads) or any(
        str(parent).casefold() in staged_names for path in payloads for parent in path.parents
    ):
        raise ValueError("Staging contains overlapping file paths")
    manifest = list(
        csv.DictReader(
            io.StringIO(payloads[PurePosixPath("MANIFIESTO_LOTES.tsv")].decode("utf-8-sig")),
            delimiter="\t",
        )
    )
    declared = {entry["ruta"]: entry for entry in manifest}
    outer_lots = {
        row["member"]
        for row in rows
        if row["archive"] == source.name and row["member"].startswith("Lotes/")
    }
    if (
        len(outer_lots) != 6
        or len(manifest) != 7
        or set(declared) != outer_lots | {"Planificacion_Madrid_2027.csv"}
    ):
        raise ValueError("Manifest does not describe the six lots and planning table")
    digests = Counter(row["sha256"] for row in rows)
    for row in rows:
        row["same_content_occurrences"] = digests[row["sha256"]]
        expectation = declared.get(row["member"]) if row["archive"] == source.name else None
        row["manifest_status"] = ""
        if expectation:
            if (
                expectation["sha256"] != row["sha256"]
                or int(expectation["bytes"]) != row["uncompressed_bytes"]
            ):
                raise ValueError(f"Manifest mismatch: {row['member']}")
            row["manifest_status"] = "matches_sha256_and_bytes"
            row["manifest_criterion"] = expectation["criterio"]
    if sum(map(len, payloads.values())) > shutil.disk_usage(stage.parent).free:
        raise ValueError("Insufficient private staging space")
    stage.mkdir(mode=0o700)
    for relative, data in payloads.items():
        target = stage / relative
        target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with os.fdopen(os.open(target, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "wb") as file:
            file.write(data)
    reports.mkdir(mode=0o700, parents=True, exist_ok=True)
    write_csv(reports / "zip_inventory.csv", rows)
    datasets = []
    for row in rows:
        relative = PurePosixPath(row["staged_path"])
        if relative.suffix == ".sqlite":
            profiles = profile_sqlite(stage / relative)
        else:
            profiles = profile_file(relative, payloads[relative])
        for profile in profiles:
            datasets.append({"path": str(relative), "sha256": row["sha256"], **profile})
    write_csv(reports / "dataset_inventory.csv", datasets)
    write_csv(reports / "archive_representation_overlap.csv", list(compare_representations(stage)))
    with source.open("rb") as file:
        archive_digest = hashlib.file_digest(file, "sha256").hexdigest()
    summary = {
        "archive": source.name,
        "sha256": archive_digest,
        "archive_bytes": source.stat().st_size,
        "manifest_matches": sum(bool(row["manifest_status"]) for row in rows),
        "members": len(rows),
        "staged_bytes": sum(map(len, payloads.values())),
        "members_with_duplicate_content": sum(row["same_content_occurrences"] > 1 for row in rows),
        "dataset_formats": Counter(row["format"] for row in datasets),
    }
    with (reports / "archive_validation.json").open("x", encoding="utf-8") as file:
        json.dump(summary, file, ensure_ascii=False, indent=2, sort_keys=True)
        file.write("\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--stage", type=Path, required=True)
    parser.add_argument("--reports", type=Path, required=True)
    args = parser.parse_args()
    audit(args.source, args.stage, args.reports)


if __name__ == "__main__":
    main()
