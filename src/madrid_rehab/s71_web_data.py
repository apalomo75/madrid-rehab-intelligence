"""Read-only, bounded web queries over the validated S71 archive."""

import os
import re
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

import pyarrow as pa
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data/private"
PORTAL_LIMIT = 500
EVIDENCE_LIMIT = 100
REQUIRED = {
    "s69_location",
    "s70_event_portal_evidence",
    "s70_dataset",
    "s71_dataset",
    "s71_resource",
}
PARCEL_FIELDS = {
    "housing_stock": (
        "viviendas_BU",
        "anio_inicio_BU",
        "anio_inicio_construccion_BU",
        "uso_literal",
        "fuente_BU",
        "fecha_snapshot_BU",
    ),
    "energy_aggregate": (
        "alcance",
        "pisos_RC20_unicos_con_letra",
        "apartamentos_distintos",
        "ultima_fecha_observada_pisos",
        "fuente",
        "uso",
    ),
    "energy_certificate": (
        "alcance",
        "codigo_registro",
        "codigo_registro_bloque",
        "fecha_certificado",
        "fecha_emision",
        "letra_energia_primaria_no_renovable",
        "fuente_cee",
        "fuente",
    ),
}


def enabled():
    return (
        os.environ.get("MADRID_REHAB_S71") == "1" and os.environ.get("MADRID_REHAB_PUBLIC") != "1"
    )


class Catalog:
    def __init__(self, private=PRIVATE):
        self.private = Path(private).resolve()
        self.path = self.private / "session_71/master_session71.sqlite"

    @contextmanager
    def connect(self):
        with closing(sqlite3.connect(self.path.as_uri() + "?mode=ro", uri=True)) as db:
            db.execute("PRAGMA query_only=ON")
            db.execute("PRAGMA trusted_schema=OFF")
            db.row_factory = sqlite3.Row
            yield db

    def ready(self):
        if not self.path.is_file():
            return False
        with self.connect() as db:
            tables = {r[0] for r in db.execute("SELECT name FROM sqlite_schema WHERE type='table'")}
        return REQUIRED <= tables

    def coverage(self):
        with self.connect() as db:
            totals = dict(
                db.execute("SELECT status,count(*) FROM s70_event_portal_evidence GROUP BY status")
            )
            closure = dict(
                db.execute("""
                SELECT count(*) AS resources, coalesce(sum(added), 0) AS occurrences
                FROM s71_resource
            """).fetchone()
            )
            families = [
                dict(row)
                for row in db.execute("""
                SELECT family,state,count(*) AS capas,sum(rows) AS filas_de_capa
                FROM (
                    SELECT family,state,rows FROM s70_dataset
                    UNION ALL SELECT family,state,rows FROM s71_dataset
                ) GROUP BY family,state ORDER BY family,state
            """)
            ]
        return closure, totals, families

    def scopes(self):
        with self.connect() as db:
            return [
                r[0] for r in db.execute("SELECT DISTINCT scope FROM s69_location ORDER BY scope")
            ]

    def portals(self, scope, query="", offset=0):
        literal = query.strip()[:120]
        if not re.fullmatch(r"28[0-9]{3}", scope) or offset < 0:
            return [], False
        pattern = "%" + literal.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
        with self.connect() as db:
            rows = db.execute(
                """
                SELECT scope,namespace,identifier,address,easting,northing,source_url,identity_match
                FROM s69_location WHERE scope=? AND
                (identifier = ? COLLATE NOCASE OR address LIKE ? ESCAPE '\\')
                ORDER BY namespace,identifier,address,source_sha256,locator LIMIT ? OFFSET ?
            """,
                (scope, literal, pattern, PORTAL_LIMIT + 1, offset),
            ).fetchall()
        return [dict(row) for row in rows[:PORTAL_LIMIT]], len(rows) > PORTAL_LIMIT

    def events(self, scope, portal_id, offset=0):
        with self.connect() as db:
            rows = db.execute(
                """
                SELECT event_id,status,source_method,source_url,source_locator
                FROM s70_event_portal_evidence
                WHERE municipality_code=? AND portal_id=?
                ORDER BY status,event_id,sha256,locator LIMIT ? OFFSET ?
            """,
                (scope, portal_id, EVIDENCE_LIMIT + 1, max(offset, 0)),
            ).fetchall()
        return [dict(row) for row in rows[:EVIDENCE_LIMIT]], len(rows) > EVIDENCE_LIMIT

    def portal_parcels(self, scope, portal_id):
        """Read source-declared RC14 references without asserting building identity."""
        with self.connect() as db:
            files = db.execute(
                "SELECT source_hash,file FROM s70_dataset WHERE family='portal_geometry' ORDER BY file"
            ).fetchall()
        folder = self.private / "session_70"
        references = []
        for sha, file in files:
            path = (folder / file).resolve()
            if not path.is_relative_to(folder / "datasets") or not path.is_file():
                continue
            table = ds.dataset(path, format="parquet")
            columns = ["portal_id", "codigo_ine", "rc14_AD", "fuente_geografica", "_source_locator"]
            if not set(columns) <= set(table.schema.names):
                continue
            matches = table.head(
                5,
                columns=columns,
                filter=((ds.field("codigo_ine") == scope) & (ds.field("portal_id") == portal_id)),
            )
            references.extend(
                {"source_sha256": sha, **row}
                for row in matches.to_pylist()
                if re.fullmatch(r"[A-Z0-9]{14}", row["rc14_AD"] or "")
            )
        return references

    def parcel_layers(self, scope, rc14):
        """Return parcel-scoped evidence only, without deriving a portal/building link."""
        if not re.fullmatch(r"28[0-9]{3}", scope) or not re.fullmatch(r"[A-Z0-9]{14}", rc14):
            return [], []
        with self.connect() as db:
            catalog = db.execute("""
                SELECT 'session_70' AS session,family,unit,state,source_hash,dataset,file
                FROM s70_dataset WHERE family IN ('housing_stock','energy_aggregate','energy_certificate')
                UNION ALL
                SELECT 'session_71',family,unit,state,source_hash,dataset,file
                FROM s71_dataset WHERE family IN ('housing_stock','energy_aggregate','energy_certificate')
                ORDER BY family,session,file
            """).fetchall()
        result, unavailable = [], []
        for record in catalog:
            path = (self.private / record["session"] / record["file"]).resolve()
            if (
                not path.is_relative_to(self.private / record["session"] / "datasets")
                or not path.is_file()
            ):
                unavailable.append(record["source_hash"])
                continue
            table = ds.dataset(path, format="parquet")
            if not {"codigo_ine", "rc14", "_source_locator"} <= set(table.schema.names):
                continue
            if any(
                not pa.types.is_string(table.schema.field(key).type)
                for key in ("codigo_ine", "rc14")
            ):
                continue
            columns = [
                "_source_locator",
                *(c for c in PARCEL_FIELDS[record["family"]] if c in table.schema.names),
            ]
            matches = table.head(
                5,
                columns=columns,
                filter=(ds.field("codigo_ine") == scope) & (ds.field("rc14") == rc14),
            )
            result.extend(dict(record) | row for row in matches.to_pylist())
        return result, unavailable
