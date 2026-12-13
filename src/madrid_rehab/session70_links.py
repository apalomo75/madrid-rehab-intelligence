"""Reconcile the source event/portal bridge within its original identifiers."""

import pyarrow.parquet as pq

SCHEMA = """
CREATE TABLE IF NOT EXISTS s70_event_portal_evidence(
 sha256 TEXT NOT NULL, dataset TEXT NOT NULL DEFAULT '' CHECK(dataset=''), locator TEXT NOT NULL,
 event_id TEXT NOT NULL, portal_id TEXT NOT NULL, municipality_code TEXT NOT NULL,
 source_method TEXT NOT NULL, source_url TEXT NOT NULL, source_locator TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('exact_source_bridge','candidate')),
 PRIMARY KEY(sha256,locator),
 FOREIGN KEY(sha256,dataset) REFERENCES s70_dataset(source_hash,dataset)
);
CREATE INDEX IF NOT EXISTS s70_event_portal_evidence_portal
 ON s70_event_portal_evidence(municipality_code,portal_id);
"""


def reconcile_events(db, work):
    db.executescript(SCHEMA)

    def layer(filename):
        return db.execute(
            """
            SELECT DISTINCT d.source_hash,d.file
            FROM s70_resource r JOIN s70_dataset d USING(source_hash) WHERE r.name=?
        """,
            (filename,),
        ).fetchone()

    provenance = layer("04_Trazabilidad_geocodificada.csv")
    events = layer("02_Eventos_por_fuente_NO_REIMPORTAR.csv")
    crosswalk = layer("03_Enlace_evento_portal.csv")
    if not (provenance and events and crosswalk):
        return 0
    sha, file = provenance
    if db.execute(
        "SELECT 1 FROM s70_event_portal_evidence WHERE sha256=? LIMIT 1", (sha,)
    ).fetchone():
        return 0
    event_keys = {
        row["evento_id"]
        for row in pq.read_table(work / events[1], columns=["evento_id"]).to_pylist()
    }
    pairs = {
        (row["evento_id"], row["portal_id"])
        for row in pq.read_table(
            work / crosswalk[1], columns=["evento_id", "portal_id"]
        ).to_pylist()
    }
    portal_keys = {
        (scope, f"{namespace}:{identifier}")
        for namespace, scope, identifier in db.execute("""
            SELECT namespace,scope,identifier FROM s69_location
            WHERE identity_match='exact_identifier_in_compared_snapshot'
        """)
    }

    def normalized():
        for row in pq.read_table(
            work / file,
            columns=[
                "_source_locator",
                "evento_id",
                "portal_id",
                "codigo_ine",
                "metodo",
                "fuente",
                "localizador",
            ],
        ).to_pylist():
            event = row["evento_id"]
            portal = row["portal_id"]
            scope = row["codigo_ine"]
            method = row["metodo"]
            exact = (
                method in {"ndp_exacto_oficial", "AD_validado_identificador_de_lote"}
                and (scope, portal) in portal_keys
                and event in event_keys
                and (event, portal) in pairs
                and bool(row["fuente"] and row["localizador"])
            )
            yield (
                sha,
                row["_source_locator"],
                event,
                portal,
                scope,
                method,
                row["fuente"],
                row["localizador"],
                "exact_source_bridge" if exact else "candidate",
            )

    with db:
        cursor = db.executemany(
            """
            INSERT INTO s70_event_portal_evidence
            (sha256,locator,event_id,portal_id,municipality_code,source_method,
             source_url,source_locator,status) VALUES(?,?,?,?,?,?,?,?,?)
        """,
            normalized(),
        )
    return cursor.rowcount
