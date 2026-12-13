"""Inert readers emitting source-local locators and typed values."""

from __future__ import annotations

import csv
import json
import sqlite3
from contextlib import closing
from xml.etree import ElementTree


def pairs(items):
    data = {}
    for key, value in items:
        if key in data:
            raise ValueError(f"Duplicate JSON key: {key}")
        data[key] = value
    return data


def json_options():
    return {"object_pairs_hook": pairs, "parse_constant": reject_constant}


def reject_constant(value):
    raise ValueError(f"Invalid JSON literal: {value}")


def tabular(path, kind):
    with path.open("rb") as file:
        sample = file.read(65536)
    try:
        sample.decode("utf-8-sig")
        encoding = "utf-8-sig"
    except UnicodeDecodeError as error:
        encoding = "utf-8-sig" if error.reason == "unexpected end of data" else "cp1252"
    with path.open(encoding=encoding, newline="") as file:
        header = file.readline()
        file.seek(0)
        delimiter = "\t" if kind == "tsv" else max((",", ";", "\t", "|"), key=header.count)
        reader = csv.reader(file, delimiter=delimiter, strict=True)
        columns = next(reader, [])
        named = len(columns) == len(set(columns)) and all(columns)
        for index, values in enumerate(reader, 1):
            if named and len(columns) == len(values):
                yield "", str(index), dict(zip(columns, values, strict=True)), "readable"
            else:
                yield "", str(index), {"columns": columns, "values": values}, "schema_review"


def sql_records(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        for _, name, kind, *_ in db.execute("PRAGMA table_list").fetchall():
            if name.startswith("sqlite_"):
                continue
            if kind != "table":
                yield name, "schema", {"object_type": kind}, "object_pending"
                continue
            quoted = '"' + name.replace('"', '""') + '"'
            cursor = db.execute(f"SELECT * FROM {quoted}")
            fields = [column[0] for column in cursor.description]
            for index, row in enumerate(cursor, 1):
                yield name, str(index), dict(zip(fields, row, strict=True)), "readable"


def read(path, kind):
    if kind in {"csv", "tsv"}:
        yield from tabular(path, kind)
    elif kind == "jsonl":
        with path.open(encoding="utf-8-sig") as file:
            for index, line in enumerate(file, 1):
                if not line.strip():
                    continue
                try:
                    yield "", str(index), json.loads(line, **json_options()), "readable"
                except ValueError:
                    yield "", str(index), {"literal": line.rstrip("\n")}, "read_error"
    elif kind in {"json", "geojson"}:
        with path.open(encoding="utf-8-sig") as file:
            data = json.load(file, **json_options())
        if kind == "geojson":
            if data.get("type") == "FeatureCollection":
                data = data["features"]
            elif data.get("type") != "Feature":
                raise ValueError("Unknown GeoJSON document")
        for index, row in enumerate(data if isinstance(data, list) else [data], 1):
            yield "", str(index), row, "readable"
    elif kind in {"sqlite", "sqlite3", "db"}:
        yield from sql_records(path)
    elif kind == "parquet":
        import pyarrow.parquet as pq

        index = 0
        for batch in pq.ParquetFile(path).iter_batches():
            for row in batch.to_pylist():
                index += 1
                yield "", str(index), row, "readable"
    elif kind == "xlsx":
        from madrid_rehab.administrative_io import xlsx

        for sheet, frame in xlsx(path).items():
            for index, data in enumerate(frame.itertuples(index=False, name=None), 2):
                fields = list(frame.columns)
                if len(fields) == len(set(fields)):
                    yield sheet, str(index), dict(zip(fields, data, strict=True)), "readable"
                else:
                    yield sheet, str(index), {"columns": fields, "values": data}, "schema_review"
    elif kind == "xml":
        with path.open("rb") as file:
            while chunk := file.read(65536):
                if any(
                    fragment in chunk.upper() for fragment in (b"<!DOCTYPE", b"<!ENTITY", b"\x00")
                ):
                    raise ValueError("XML DTD/entities or non-UTF-8 declaration")
                file.seek(max(file.tell() - 16, 0)) if len(chunk) == 65536 else None
        tree = ElementTree.parse(path)
        root = tree.getroot()
        for index, child in enumerate(list(root) or [root], 1):
            yield (
                root.tag,
                str(index),
                {"tag": child.tag, "xml": ElementTree.tostring(child, encoding="unicode")},
                "readable",
            )
    elif kind == "txt":
        with path.open(encoding="utf-8-sig") as file:
            yield "", "document", {"text": file.read()}, "document"
