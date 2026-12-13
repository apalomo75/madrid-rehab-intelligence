"""Reconcile the archived BOTDOT occurrences without reimporting S65."""

from __future__ import annotations

import argparse
import csv
import gzip
import json
import re
import sqlite3
from collections import Counter, defaultdict, deque
from contextlib import closing, contextmanager
from decimal import Decimal
from pathlib import Path

from madrid_rehab.session65_master import attach_readonly, has_missing_rows, save_json, table_names
from madrid_rehab.session65_raw import category_for, records, stable_id, write_report
from madrid_rehab.session66_master import ROOT, digest

PRIVATE = ROOT / "data/private"
ZIP = PRIVATE / "fusion_externa/Madrid_Rehab_Fusion_Local.zip"
STAGE = ZIP.parent / "staging/session_65"
PRIOR = ROOT / "reports/session_65"
BASES = {n: PRIVATE / f"session_{n}/master_session{n}.sqlite" for n in (64, 65, 66)}
PENDING = {"H", "I", "J"}
ROW_FIELDS = [
    "resource",
    "dataset",
    "locator",
    "category",
    "state",
    "reason",
    "observation_id",
    "s66_match",
]
TOTAL_FIELDS = [
    "resource",
    "dataset",
    "format",
    "sha256",
    "original",
    "readable",
    "staging",
    "s65_direct",
    "s66_direct",
    "linked_existing",
    *list("ABCDEFGHIJ"),
    "difference",
    "status",
]


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def resource_identity(relative, sha):
    parts = Path(relative).parts
    lot, name = (
        (parts[0], "/".join(parts[1:]))
        if len(parts) > 1 and parts[0] != "Lotes"
        else ("BOTDOT", relative)
    )
    return lot, stable_id(lot, name, sha)


def representation_key(payload):
    cells = []
    for field, value in sorted(payload.items()):
        text = "" if value is None else str(value)
        if field.endswith("_eur") and re.fullmatch(r"-?\d+(?:\.\d+)?", text):
            cells.append((field, Decimal(text)))
        else:
            cells.append((field, text))
    return tuple(cells)


def state_for(row, category):
    if row["disposition"] == "new_identity" or row["new_h"]:
        return "A", "alta_con_identificador_y_evidencia"
    if row["disposition"] == "identity_review" or row["identity_status"] in {
        "invalid_published_nif",
        "valid_h_document_unverified",
        "named_community_no_nif_reference",
        "indeterminate_no_nif",
    }:
        return "E", row["disposition"] or row["identity_status"]
    if row["old_action"] or row["disposition"] == "S65_repeat":
        return "D", "coincidencia_historica_o_repetida_con_ocurrencia"
    if row["disposition"] == "S64_match" or row["community_nif"]:
        return "B", "identidad_existente_con_evidencia"
    if category in {"coverage_or_aggregate", "derived_selection", "territorial_statistics"}:
        return "F", category
    return "C", "ocurrencia_documental"


def original_rows(path, dataset):
    if not dataset:
        yield from records(path)
        return
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA query_only=ON")
        sql = db.execute(
            "SELECT sql FROM sqlite_schema WHERE type='table' AND name=?", (dataset,)
        ).fetchone()
        if not sql or "VIRTUAL TABLE" in sql[0].upper():
            raise ValueError(f"Unsupported SQLite object {dataset}")
        quoted = '"' + dataset.replace('"', '""') + '"'
        cur = db.execute(f"SELECT * FROM {quoted}")
        fields = [column[0] for column in cur.description]
        for index, values in enumerate(cur, 1):
            row = dict(zip(fields, values, strict=True))
            yield str(index), category_for(path, row), row


MATCH = """
SELECT a.locator,a.observation_id,a.payload_json,a.category,
 d.disposition,c.identity_status,c.community_nif,
 n.first_observation_id IS NOT NULL AS new_h,
 EXISTS(SELECT 1 FROM s65_action_s64_comparison x WHERE x.observation_id=a.observation_id) AS old_action,
 b.payload_json IS a.payload_json AND b.payload_sha256 IS a.payload_sha256
 AND b.resource_id IS a.resource_id AND b.locator IS a.locator AS preserved
FROM s65_observation a
LEFT JOIN latest.s65_observation b USING(observation_id)
LEFT JOIN s65_professional_decision d USING(observation_id)
LEFT JOIN s65_community_reference c USING(observation_id)
LEFT JOIN s65_new_community n ON n.first_observation_id=a.observation_id AND n.nif=c.community_nif
WHERE a.resource_id=?
"""


@contextmanager
def csv_writer(path, fields, compressed=False):
    opener = gzip.open if compressed else open
    with opener(path, "wt", encoding="utf-8", newline="") as file:
        path.chmod(0o600)
        writer = csv.writer(file)
        writer.writerow(fields)
        yield writer


def reconcile(db, out, datasets, inventory):
    memberships = defaultdict(list)
    for row in read_csv(PRIOR / "archive_representation_overlap.csv"):
        key = row["lot"], row["sqlite_file"], row["sqlite_table"]
        memberships[key].append(row["lot"] + "/" + row["csv_path"])
    originals = {row["staged_path"]: row for row in inventory}
    stats = []
    summary = Counter()
    category_counts = defaultdict(Counter)
    matches = {}
    recovery = sqlite3.connect(out / "zip_recovery_staging.sqlite")
    with (
        closing(recovery),
        recovery,
        csv_writer(out / "zip_row_ledger.csv.gz", ROW_FIELDS, True) as ledger,
        csv_writer(out / "zip_unaccounted_rows.csv", ROW_FIELDS) as unaccounted,
        csv_writer(out / "zip_pending_references.csv", ROW_FIELDS) as pending,
    ):
        recovery.execute("""CREATE TABLE IF NOT EXISTS pending_row (
            resource TEXT, dataset TEXT, locator TEXT, category TEXT, sha256 TEXT, payload TEXT,
            PRIMARY KEY(resource,dataset,locator))""")
        recovery.execute("DELETE FROM pending_row")
        for item in sorted(
            datasets, key=lambda x: (x["format"] == "sqlite_table", x["path"], x["dataset"])
        ):
            relative, sha, fmt = item["path"], item["sha256"], item["format"]
            dataset = item["dataset"] if fmt == "sqlite_table" else ""
            lot, rid = resource_identity(relative, sha)
            path = STAGE / relative
            direct = {row["locator"]: row for row in db.execute(MATCH, (rid,))}
            row_count = (
                int(item["records"] or 0)
                if fmt in {"csv", "tsv", "geojson", "sqlite_table"}
                else None
            )
            if row_count is None:
                stats.append(
                    [
                        relative,
                        item["dataset"],
                        fmt,
                        sha,
                        "",
                        "",
                        "",
                        "",
                        "",
                        "",
                        *[""] * 10,
                        "",
                        "documento_o_vista_no_ejecutada",
                    ]
                )
                continue
            states = Counter()
            readable = existing = preserved = found = 0
            alternate = defaultdict(deque)
            if dataset:
                for csv_path in memberships[lot, path.name, dataset]:
                    for values, observation in matches.get(csv_path, {}).items():
                        alternate[values].extend(observation)
            current = defaultdict(list)
            errors = ""
            try:
                for locator, category, payload in original_rows(path, dataset):
                    readable += 1
                    observation = direct.get(locator) if not dataset else None
                    target = ""
                    retained = False
                    if observation and json.loads(observation["payload_json"]) == payload:
                        target = observation["observation_id"]
                        found += 1
                        retained = bool(observation["preserved"])
                        preserved += retained
                        existing += bool(
                            observation["disposition"] == "S64_match"
                            or observation["old_action"]
                            or (observation["community_nif"] and not observation["new_h"])
                        )
                        category = observation["category"]
                        state, reason = (
                            state_for(observation, category)
                            if retained
                            else ("I", "ocurrencia_s65_sin_equivalencia_s66")
                        )
                        if retained and fmt == "csv":
                            current[representation_key(payload)].append((target, payload))
                    elif dataset:
                        values = representation_key(payload)
                        if alternate[values]:
                            target, csv_payload = alternate[values].popleft()
                            serial = {
                                key: "" if value is None else str(value)
                                for key, value in payload.items()
                            }
                            reason = (
                                "fila_csv_equivalente_por_columnas_y_valores_serializados"
                                if serial == csv_payload
                                else "importe_decimal_equivalente_con_formato_distinto"
                            )
                            state, retained = "F", True
                        else:
                            state, reason = "J", "fila_sqlite_sin_equivalente_csv_demostrado"
                            recovery.execute(
                                "INSERT OR REPLACE INTO pending_row VALUES(?,?,?,?,?,?)",
                                (
                                    relative,
                                    dataset,
                                    locator,
                                    category,
                                    sha,
                                    json.dumps(
                                        payload,
                                        ensure_ascii=False,
                                        default=lambda v: {"blob_hex": v.hex()},
                                    ),
                                ),
                            )
                    else:
                        state, reason = "I", "sin_coincidencia_exacta_de_localizador_y_contenido"
                    entry = (
                        relative,
                        dataset,
                        locator,
                        category,
                        state,
                        reason,
                        target,
                        int(retained),
                    )
                    ledger.writerow(entry)
                    if state in PENDING:
                        unaccounted.writerow(entry)
                    if state == "E":
                        pending.writerow(entry)
                    states[state] += 1
                    category_counts[category][state] += 1
            except (ValueError, OSError, sqlite3.Error) as exc:
                errors = str(exc)
                states["H"] += max(0, row_count - readable)
                unaccounted.writerow((relative, dataset, f">{readable}", "", "H", errors, "", 0))
            if current:
                matches[relative] = current
            summary.update(states)
            stats.append(
                [
                    relative,
                    dataset,
                    fmt,
                    sha,
                    row_count,
                    readable,
                    readable,
                    found,
                    preserved,
                    existing,
                    *(states[key] for key in "ABCDEFGHIJ"),
                    row_count - sum(states.values()),
                    "error_lectura"
                    if errors
                    else "verificado"
                    if relative in originals
                    else "fuera_inventario",
                ]
            )
    for filename in ("zip_row_reconciliation.csv", "source_row_reconciliation.csv"):
        write_report(out / filename, TOTAL_FIELDS, stats)
    write_report(
        out / "zip_category_preservation.csv",
        ["category", *list("ABCDEFGHIJ")],
        (
            (key, *(count[code] for code in "ABCDEFGHIJ"))
            for key, count in sorted(category_counts.items())
        ),
    )
    with closing(sqlite3.connect(out / "zip_recovery_staging.sqlite")) as db_recovery:
        write_report(
            out / "zip_recovery_candidates.csv",
            ["resource", "dataset", "locator", "category", "sha256"],
            db_recovery.execute(
                "SELECT resource,dataset,locator,category,sha256 FROM pending_row ORDER BY 1,2,3"
            ),
        )
    return stats, dict(summary)


def run(out):
    out.mkdir(parents=True, exist_ok=True, mode=0o700)
    original = json.loads((PRIOR / "archive_validation.json").read_bytes())
    if digest(ZIP) != original["sha256"]:
        raise ValueError("Historical ZIP hash mismatch")
    inventory = read_csv(PRIOR / "zip_inventory.csv")
    for item in inventory:
        path = STAGE / item["staged_path"]
        if path.stat().st_size != int(item["uncompressed_bytes"]) or digest(path) != item["sha256"]:
            raise ValueError(f"Staging member mismatch: {path}")
    with closing(sqlite3.connect(BASES[65].resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        attach_readonly(db, BASES[66], "latest")
        attach_readonly(db, BASES[64], "prior")
        stats, states = reconcile(db, out, read_csv(PRIOR / "dataset_inventory.csv"), inventory)
        tables = table_names(db, "main")
        changed = [name for name in tables if has_missing_rows(db, name, "main", "latest")]
        checks = [row[0] for row in db.execute("PRAGMA latest.integrity_check")]
        foreign = [list(row) for row in db.execute("PRAGMA latest.foreign_key_check")]
        summary = {
            **original,
            "verified_staging_hashes": len(inventory),
            "states": states,
            "structured_original_rows": sum(r[4] for r in stats if isinstance(r[4], int)),
            "direct_s65_rows": sum(r[7] for r in stats if isinstance(r[7], int)),
            "direct_s66_rows": sum(r[8] for r in stats if isinstance(r[8], int)),
            "unbalanced_datasets": sum(bool(r[-2]) for r in stats),
            "s65_tables_compared": len(tables),
            "s65_tables_missing_or_changed_in_s66": changed,
            "s66_integrity": checks,
            "s66_foreign_keys": foreign,
        }
    for filename in ("zip_audit_summary.json", "source_preservation_summary.json"):
        save_json(out / filename, summary)
    for filename in ("import_exclusions.csv", "zip_excluded_records.csv"):
        write_report(out / filename, ROW_FIELDS, ())
    (out / "unaccounted_source_rows.csv").write_bytes(
        (out / "zip_unaccounted_rows.csv").read_bytes()
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=Path, default=ROOT / "reports/session_67")
    run(parser.parse_args().reports)
