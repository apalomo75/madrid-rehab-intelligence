"""Private, source-preserving intake of audited BOTDOT staging."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS s65_resource (
    resource_id TEXT PRIMARY KEY, lot TEXT NOT NULL, path TEXT NOT NULL,
    sha256 TEXT NOT NULL, format TEXT NOT NULL, byte_size INTEGER NOT NULL,
    UNIQUE(lot,path,sha256)
);
CREATE TABLE IF NOT EXISTS s65_observation (
    observation_id TEXT PRIMARY KEY, resource_id TEXT NOT NULL REFERENCES s65_resource,
    locator TEXT NOT NULL, category TEXT NOT NULL, payload_json TEXT NOT NULL,
    source_url TEXT, source_record_id TEXT, payload_sha256 TEXT NOT NULL,
    UNIQUE(resource_id,locator)
);
CREATE INDEX IF NOT EXISTS s65_obs_category ON s65_observation(category);
CREATE INDEX IF NOT EXISTS s65_obs_payload ON s65_observation(payload_sha256);
CREATE TABLE IF NOT EXISTS s65_source_occurrence (
    observation_id TEXT NOT NULL REFERENCES s65_observation,
    field TEXT NOT NULL, url TEXT NOT NULL,
    PRIMARY KEY(observation_id,field,url)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS s65_source_url ON s65_source_occurrence(url);
CREATE TABLE IF NOT EXISTS s65_territorial_key (
    key_id TEXT PRIMARY KEY, namespace TEXT NOT NULL, scope TEXT NOT NULL,
    source_key TEXT NOT NULL, UNIQUE(namespace,scope,source_key)
);
CREATE TABLE IF NOT EXISTS s65_territorial_evidence (
    key_id TEXT NOT NULL REFERENCES s65_territorial_key,
    observation_id TEXT NOT NULL REFERENCES s65_observation,
    evidence_role TEXT NOT NULL, PRIMARY KEY(key_id,observation_id,evidence_role)
) WITHOUT ROWID;
"""

URL = re.compile(r"https?://[^\s<>|\";,]+", re.I)


def stable_id(*parts: object) -> str:
    return hashlib.sha256("\0".join(str(part) for part in parts).encode()).hexdigest()


def encode(row: Any) -> str:
    return json.dumps(row, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def write_report(path: Path, fields: list[str], rows: Any) -> None:
    with path.open("w", encoding="utf-8", newline="") as file:
        path.chmod(0o600)
        writer = csv.writer(file)
        writer.writerow(fields)
        writer.writerows(rows)


def category_for(path: Path, row: dict) -> str:
    name = path.stem.casefold()
    if name.startswith(("cobertura", "resumen", "senales_por", "control_solapes")):
        return "coverage_or_aggregate"
    if name.startswith(("fuentes", "cafmadrid", "manifiesto")):
        return "source_documentation"
    if name.startswith(("revisar_primero", "altas_probables", "cee_ultimo_por")) or any(
        part.startswith(("Por_municipio", "Por_distrito")) for part in path.parts
    ):
        return "derived_selection"
    if name.startswith("planificacion"):
        return "planning_context"
    if name.startswith("parque_por_"):
        return "territorial_statistics"
    if name.startswith("parque_catastral"):
        return "cadastral_stock_observation"
    if name.startswith("cee_historicos"):
        return "energy_certificate_observation"
    if name.startswith("portales_"):
        return "portal_observation"
    if name.startswith("enlaces_"):
        return "reported_crosswalk"
    if "enriquecimiento_442_entregado" in (part.casefold() for part in path.parts):
        return "historical_enrichment"
    if (
        "rol" in row
        or "rol_normalizado" in row
        or name.startswith(("red_profesional", "administradores", "rehabilitadores"))
    ):
        return "professional_source"
    return "documentary_observation"


def read_csv(path: Path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        header = file.readline()
        file.seek(0)
        delimiter = (
            "\t"
            if path.suffix.casefold() == ".tsv"
            else (";" if header.count(";") > header.count(",") else ",")
        )
        reader = csv.DictReader(file, delimiter=delimiter, strict=True)
        for index, row in enumerate(reader, 1):
            if None in row or any(value is None for value in row.values()):
                raise ValueError(f"{path}: invalid column count in record {index}")
            yield str(index), row


def records(path: Path):
    suffix = path.suffix.casefold()
    if suffix in {".csv", ".tsv"}:
        for index, row in read_csv(path):
            yield index, category_for(path, row), row
    elif suffix == ".geojson":
        document = json.loads(path.read_text(encoding="utf-8-sig"))
        for index, feature in enumerate(document["features"], 1):
            yield str(index), "geography_feature", feature
    elif suffix in {".txt", ".sql", ".md"}:
        yield "document", "inert_documentation", {"text": path.read_text(encoding="utf-8-sig")}


def territorial_keys(category: str, row: dict):
    ine = row.get("codigo_ine") or row.get("ine") or ""
    if not re.fullmatch(r"28\d{3}", ine):
        return
    if category in {
        "cadastral_stock_observation",
        "portal_observation",
        "reported_crosswalk",
        "energy_certificate_observation",
    }:
        for namespace, field in (
            ("INSPIRE_AD", "id_direccion_INSPIRE"),
            ("CADMA_NDP", "ndp"),
            ("CEEE", "id_certificado"),
            ("CEEE", "certificado_cee"),
            ("RC14", "rc14"),
            ("RC14", "rc14_unica_publicada"),
        ):
            value = row.get(field)
            if value and (namespace != "RC14" or re.fullmatch(r"[A-Z0-9]{14}", value)):
                yield namespace, ine, value, category


def ingest_resource(db: sqlite3.Connection, path: Path, lot: str, relative: str) -> None:
    with path.open("rb") as file:
        sha256 = hashlib.file_digest(file, "sha256").hexdigest()
    resource_id = stable_id(lot, relative, sha256)
    inserted = db.execute(
        "INSERT OR IGNORE INTO s65_resource VALUES(?,?,?,?,?,?)",
        (resource_id, lot, relative, sha256, path.suffix.casefold(), path.stat().st_size),
    )
    if not inserted.rowcount:
        return
    for locator, category, row in records(path):
        observation_id = stable_id(resource_id, locator)
        urls = [
            (field, url.rstrip(".)]"))
            for field, value in row.items()
            if isinstance(value, str)
            and (field.startswith(("fuente", "url")) or field.endswith(("_url", "_fuente")))
            for url in URL.findall(value)
        ]
        preferred = (
            row.get("fuente_url")
            or row.get("url_evidencia")
            or row.get("url")
            or row.get("fuente_principal")
            or row.get("fuente_actuacion")
        )
        primary = URL.search(preferred or "")
        source_url = primary.group(0) if primary else urls[0][1] if urls else None
        source_record_id = next(
            (
                row[key]
                for key in (
                    "id_evidencia",
                    "id_observacion",
                    "id_prioritario",
                    "id_certificado",
                    "id_direccion_INSPIRE",
                    "ndp",
                    "id_entidad",
                    "id",
                )
                if row.get(key) is not None and row.get(key) != ""
            ),
            None,
        )
        payload = encode(row)
        db.execute(
            "INSERT INTO s65_observation VALUES(?,?,?,?,?,?,?,?)",
            (
                observation_id,
                resource_id,
                locator,
                category,
                payload,
                source_url,
                source_record_id,
                hashlib.sha256(payload.encode()).hexdigest(),
            ),
        )
        db.executemany(
            "INSERT OR IGNORE INTO s65_source_occurrence VALUES(?,?,?)",
            ((observation_id, field, url) for field, url in urls),
        )
        for namespace, scope, value, evidence_role in territorial_keys(category, row):
            key_id = stable_id(namespace, scope, value)
            db.execute(
                "INSERT OR IGNORE INTO s65_territorial_key VALUES(?,?,?,?)",
                (key_id, namespace, scope, value),
            )
            db.execute(
                "INSERT INTO s65_territorial_evidence VALUES(?,?,?)",
                (key_id, observation_id, evidence_role),
            )


def ingest_staging(
    db: sqlite3.Connection, staging: Path, archive: Path, acquisition: Path | None = None
) -> None:
    db.executescript(SCHEMA)
    with db:
        ingest_resource(db, archive, "BOTDOT", archive.name)
        for path in sorted(staging.rglob("*")):
            if not path.is_file():
                continue
            relative = path.relative_to(staging)
            if len(relative.parts) > 1 and relative.parts[0] != "Lotes":
                lot, *parts = relative.parts
                ingest_resource(db, path, lot, "/".join(parts))
            else:
                ingest_resource(db, path, "BOTDOT", relative.as_posix())
        if acquisition and acquisition.is_dir():
            for path in sorted(acquisition.glob("*.csv")):
                ingest_resource(db, path, "ACQUISITION", path.name)


def source_lineage(db: sqlite3.Connection, reports: Path) -> None:
    write_report(
        reports / "source_lineage.csv",
        ["lot", "file", "sha256", "source_field", "source_url", "records"],
        db.execute(
            """SELECT r.lot,r.path,r.sha256,s.field,s.url,count(DISTINCT o.observation_id)
               FROM s65_resource r LEFT JOIN s65_observation o USING(resource_id)
               LEFT JOIN s65_source_occurrence s USING(observation_id)
               GROUP BY r.resource_id,s.field,s.url ORDER BY r.lot,r.path,s.field,s.url"""
        ),
    )
