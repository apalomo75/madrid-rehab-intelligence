"""Export private operational reports and validate S65 preservation."""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from pathlib import Path

from madrid_rehab.bdns import normalize_nif
from madrid_rehab.session65_master import (
    ROLE_GROUPS,
    attach_readonly,
    has_missing_rows,
    scalar,
    save_json,
    table_names,
)
from madrid_rehab.session66_master import BASELINE, ROOT, SESSION, digest


def write_query(db, path, sql, args=()):
    cursor = db.execute(sql, args)
    with path.open("w", encoding="utf-8", newline="") as file:
        path.chmod(0o600)
        writer = csv.writer(file)
        writer.writerow(item[0] for item in cursor.description)
        writer.writerows(cursor)


def rows(db, sql):
    return [dict(row) for row in db.execute(sql)]


def compare(db):
    result = {}
    queries = {
        "communities_h": "SELECT count(*) FROM {s}.community WHERE nif LIKE 'H%'",
        "grant_events": "SELECT count(*) FROM {s}.grant_event",
        "bdns_grants": "SELECT count(*) FROM {s}.grant_event WHERE id LIKE 'bdns:%'",
        "projects": "SELECT count(*) FROM {s}.project",
        "professional_pending": "SELECT count(*) FROM {s}.commercial_reference_pending",
        "professional_contact_values": """SELECT count(*) FROM (
            SELECT DISTINCT entity_id,contact_type,contact_value FROM {s}.commercial_entity_contact
        )""",
    }
    for label, roles in ROLE_GROUPS.items():
        marks = ",".join("?" for _ in roles)
        queries[label] = (
            f"""SELECT count(*) FROM {{s}}.commercial_entity
                              WHERE entity_type IN ({marks})""",
            roles,
        )
        queries[label + "_contactable"] = (
            f"""SELECT count(DISTINCT entity_id)
                FROM {{s}}.commercial_entity JOIN {{s}}.commercial_entity_contact USING(entity_id)
                WHERE entity_type IN ({marks})""",
            roles,
        )
    for label, query in queries.items():
        query, args = (query, ()) if isinstance(query, str) else query
        before = scalar(db, query.format(s="baseline"), args)
        after = scalar(db, query.format(s="main"), args)
        result[label] = {"S65": before, "S66": after, "delta": after - before}
    return result


def validation(db):
    historical_tables = table_names(db, "baseline")
    historical_schema_changes = rows(
        db,
        """
        SELECT type,name,sql FROM baseline.sqlite_schema WHERE name NOT LIKE 'sqlite_%'
        EXCEPT SELECT type,name,sql FROM main.sqlite_schema WHERE name NOT LIKE 'sqlite_%'
    """,
    )
    missing = [n for n in historical_tables if has_missing_rows(db, n, "baseline", "main")]
    return {
        "integrity_check": [row[0] for row in db.execute("PRAGMA main.integrity_check")],
        "foreign_key_check": [list(row) for row in db.execute("PRAGMA main.foreign_key_check")],
        "historical_tables_checked": len(historical_tables),
        "historical_rows_missing_or_changed": missing,
        "historical_schema_changes": historical_schema_changes,
        "invalid_new_h": sum(
            normalize_nif(nif) != nif
            for (nif,) in db.execute(
                "SELECT nif FROM s66_community_reference WHERE disposition='new_h'"
            )
        ),
        "duplicate_new_corporate_keys": rows(
            db,
            """
            SELECT tax_id,count(*) AS identities
            FROM commercial_entity WHERE coalesce(tax_id,'')!=''
            GROUP BY tax_id HAVING count(*)>1 AND sum(first_source_table='s66')>0
        """,
        ),
        "duplicate_document_keys": scalar(
            db,
            """
            SELECT count(*) FROM (SELECT kind,document_key FROM s66_record
                GROUP BY 1,2 HAVING count(*)>1)
        """,
        ),
        "records_without_occurrence": scalar(
            db,
            """
            SELECT count(*) FROM s66_record r WHERE NOT EXISTS(
                SELECT 1 FROM s66_occurrence o WHERE r.record_id=o.record_id
                AND r.first_source_id=o.source_id)
        """,
        ),
        "missing_source_terms": scalar(db, "SELECT count(*) FROM s66_source WHERE trim(terms)=''"),
        "unclassified_admin_records": scalar(
            db,
            """
            SELECT count(*) FROM s66_record WHERE trim(status)=''
                AND kind IN ('license','declaration','grant','contract','inspection','authorization','order')
        """,
        ),
        "invalid_canonical_snpsap": scalar(
            db,
            """
            SELECT count(*) FROM grant_observation a
            JOIN s66_record r ON r.record_id=a.source_id
            WHERE a.source='s66_snpsap' AND (
                a.grant_id!='bdns:' || json_extract(r.payload,'$.payload.published_concession_id')
                OR a.amount_kind!='grant_award' OR a.state!='concesion_publicada_snpsap'
                OR a.granted_on IS NULL OR a.call_id IS NULL
            )
        """,
        ),
        "ceee_selected_text_with_replacement_character": scalar(
            db,
            """
            SELECT count(*) FROM s66_occurrence o JOIN s66_record r USING(record_id)
            WHERE r.kind='ceee' AND instr(o.payload,char(65533))>0
        """,
        ),
        "invalid_verified_targets": scalar(
            db,
            """
           SELECT count(*) FROM s66_relationship l WHERE l.evidence='verified' AND (
                l.predicate='published_bdns_concession' AND
                 NOT EXISTS(SELECT 1 FROM grant_event WHERE id=l.target)
             OR (l.predicate LIKE 'contract_party:%' OR l.predicate='published_professional_qualification') AND
                 NOT EXISTS(SELECT 1 FROM commercial_entity WHERE entity_id=l.target)
             OR l.predicate IN ('published_community_beneficiary','community_in_published_case') AND
                 NOT EXISTS(SELECT 1 FROM community WHERE nif=l.target)
             OR l.predicate='historical_territorial_identifier' AND
                 NOT EXISTS(SELECT 1 FROM s65_territorial_key WHERE key_id=l.target)
           )
        """,
        ),
    }


DOCUMENTARY = """
SELECT r.record_id,r.kind,r.document_key,r.status,r.municipality,r.address,r.event_date,
       r.case_id,r.published_name,r.published_nif,s.url,s.sha256,
       json_extract(r.payload,'$.locator') AS locator,
       json_extract(r.payload,'$.payload') AS detail
FROM s66_record r JOIN s66_source s ON s.source_id=r.first_source_id
"""


def export(db, out):
    for label, roles in ROLE_GROUPS.items():
        filename = "new_auxiliary_entities" if label == "auxiliary" else f"new_{label}"
        write_query(
            db,
            out / f"{filename}.csv",
            f"""
            SELECT e.entity_id,e.display_name,e.entity_type,e.evidence_level,e.office_municipality,
                   EXISTS(SELECT 1 FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id) AS contactable,
                   s.url,r.status,r.record_id
              FROM commercial_entity e JOIN s66_record r ON r.record_id=e.first_source_id
              JOIN s66_source s ON s.source_id=r.first_source_id
             WHERE e.first_source_table='s66'
               AND e.entity_type IN ({",".join("?" for _ in roles)}) ORDER BY e.display_name
        """,
            roles,
        )
    for filename, kinds in {
        "new_grants": ("grant", "grant_programme"),
        "new_licenses": ("license",),
        "new_responsible_declarations": ("declaration",),
        "new_contract_observations": ("contract",),
        "new_ite_iee_observations": ("inspection", "order_ite_mention"),
        "new_demanial_authorizations": ("authorization",),
        "new_conservation_orders": ("order", "order_ite_mention"),
        "new_community_candidates": ("community_candidate",),
    }.items():
        marks = ",".join("?" for _ in kinds)
        write_query(
            db,
            out / f"{filename}.csv",
            DOCUMENTARY + f" WHERE r.kind IN ({marks}) ORDER BY r.kind,r.record_id",
            kinds,
        )
    write_query(
        db,
        out / "new_communities.csv",
        """
        SELECT c.nif,c.disposition,c.literal_key,r.published_name,r.municipality,r.address,
               r.kind,r.status,r.case_id,r.record_id,s.url,s.sha256,
               json_extract(r.payload,'$.locator') AS locator
        FROM s66_community_reference c JOIN s66_record r USING(record_id)
        JOIN s66_source s ON s.source_id=r.first_source_id
        ORDER BY c.disposition,r.record_id
    """,
    )
    write_query(
        db,
        out / "new_relationships.csv",
        """
        SELECT l.record_id,r.kind,l.predicate,l.target,l.evidence,l.basis,s.url,s.sha256,
               json_extract(r.payload,'$.locator') AS locator
        FROM s66_relationship l JOIN s66_record r USING(record_id)
        JOIN s66_source s ON s.source_id=r.first_source_id
        ORDER BY l.evidence,l.predicate,l.record_id
    """,
    )
    write_query(
        db,
        out / "territorial_reconciliation.csv",
        """
        SELECT k.namespace,k.scope,k.source_key,k.key_id,
          CASE WHEN r.record_id IS NOT NULL THEN 'same_official_identifier'
               WHEN EXISTS(SELECT 1 FROM s65_local_key_match m WHERE m.key_id=k.key_id)
               THEN 'already_matched_s65'
               ELSE 'unresolved_in_compared_sources' END AS decision,
          r.record_id AS s66_record_id,s.url,s.sha256
        FROM s65_territorial_key k LEFT JOIN s66_relationship l
         ON l.predicate='historical_territorial_identifier' AND l.target=k.key_id
        LEFT JOIN s66_record r ON r.record_id=l.record_id
        LEFT JOIN s66_source s ON s.source_id=r.first_source_id
        ORDER BY k.namespace,k.scope,k.source_key
    """,
    )
    write_query(
        db,
        out / "municipality_coverage.csv",
        """
        SELECT r.municipality AS published_territory,r.kind,count(*) AS documentary_keys,
           count(DISTINCT NULLIF(r.address,'')) AS distinct_literal_addresses,
           count(DISTINCT r.first_source_id) AS primary_resources
        FROM s66_record r WHERE trim(coalesce(r.municipality,''))!='' GROUP BY 1,2 ORDER BY 1,2
    """,
    )
    write_query(
        db,
        out / "source_productivity.csv",
        """
        WITH net AS (SELECT first_source_id AS source_id, count(*) AS documentary_keys
                     FROM s66_record GROUP BY first_source_id),
        occurrences AS (SELECT source_id,count(*) AS occurrences FROM s66_occurrence GROUP BY 1),
        professional AS (
            SELECT first_source_id AS source_id,
                   sum(d.disposition='new_identity') AS new_professionals,
                   sum(d.disposition='enriched') AS enriched_evidence,
                   sum(d.disposition='review') AS pending
            FROM s66_professional_decision d JOIN s66_record r USING(record_id) GROUP BY 1
        ), h AS (
            SELECT first_source_id AS source_id,sum(c.disposition='new_h') AS new_h
            FROM s66_community_reference c JOIN s66_record r USING(record_id) GROUP BY 1
        )
        SELECT s.batch,s.source_id,s.url,s.sha256,s.retrieved_at,s.terms,s.examined,s.municipality,
               coalesce(o.occurrences,0) AS occurrences,coalesce(n.documentary_keys,0) AS net_documentary_keys,
               coalesce(p.new_professionals,0) AS new_professionals,
               coalesce(p.enriched_evidence,0) AS enriched_evidence,
               coalesce(p.pending,0) AS pending,coalesce(h.new_h,0) AS new_h,s.metadata
        FROM s66_source s LEFT JOIN net n USING(source_id) LEFT JOIN occurrences o USING(source_id)
        LEFT JOIN professional p USING(source_id) LEFT JOIN h USING(source_id)
        ORDER BY s.batch,s.source_id
    """,
    )
    write_query(
        db,
        out / "agent_batch_log.csv",
        """
        WITH volumes AS (SELECT s.batch,count(*) AS resources,sum(s.examined) AS rows_examined
                         FROM s66_source s GROUP BY s.batch)
        SELECT c.batch,coalesce(v.resources,0) AS resources,v.rows_examined,
               c.input_records,c.net_records,c.manifests_sha256,c.records_sha256
        FROM s66_batch_checkpoint c LEFT JOIN volumes v USING(batch) ORDER BY c.batch
    """,
    )
    write_query(
        db,
        out / "new_source_discovery.csv",
        """
        WITH prior AS (
           SELECT DISTINCT source_url AS url FROM baseline.s65_observation
           WHERE source_url IS NOT NULL
        )
        SELECT s.batch,s.url,s.retrieved_at,s.terms,s.municipality,
          CASE WHEN p.url IS NULL THEN 'url_not_in_s65_observations' ELSE 'known_s65_url' END AS comparison
        FROM s66_source s LEFT JOIN prior p USING(url) ORDER BY s.batch,s.url
    """,
    )


def summarize(db):
    return {
        "before_after": compare(db),
        "documentary_by_kind_status": rows(
            db,
            """
            SELECT kind,status,count(*) AS keys FROM s66_record GROUP BY 1,2 ORDER BY 1,2
        """,
        ),
        "relationships": rows(
            db,
            """
            SELECT predicate,evidence,count(*) AS links,count(DISTINCT target) AS distinct_targets
            FROM s66_relationship GROUP BY 1,2 ORDER BY 1,2
        """,
        ),
        "professional_decisions": rows(
            db,
            """
            SELECT r.role,d.disposition,count(*) AS observations,count(DISTINCT d.entity_id) AS identities
            FROM s66_professional_decision d JOIN s66_record r USING(record_id)
            GROUP BY 1,2 ORDER BY 1,2
        """,
        ),
        "new_professionals_contactability": rows(
            db,
            """
            SELECT e.entity_type, count(*) AS identities,
                   sum(EXISTS(SELECT 1 FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id)) AS with_contact
            FROM commercial_entity e WHERE e.first_source_table='s66' GROUP BY 1 ORDER BY 1
        """,
        ),
        "existing_professionals_enriched": scalar(
            db,
            """
            SELECT count(DISTINCT d.entity_id) FROM s66_professional_decision d
            JOIN baseline.commercial_entity e USING(entity_id)
            WHERE d.disposition='enriched'
        """,
        ),
        "community_dispositions": rows(
            db,
            """
            SELECT disposition,count(*) AS observations,count(DISTINCT nif) AS identities
            FROM s66_community_reference GROUP BY 1 ORDER BY 1
        """,
        ),
        "territorial": rows(
            db,
            """
            SELECT k.namespace,count(*) AS s65_keys,
                sum(EXISTS(SELECT 1 FROM s65_local_key_match m WHERE m.key_id=k.key_id)) AS prior_matches,
                sum(EXISTS(SELECT 1 FROM s66_relationship l
                    WHERE l.predicate='historical_territorial_identifier' AND l.target=k.key_id)) AS exact_new_links
            FROM s65_territorial_key k GROUP BY 1 ORDER BY 1
        """,
        ),
        "resource_totals": dict(
            db.execute("""
            SELECT count(*) AS resources,count(DISTINCT batch) AS batches,
                   sum(examined) AS examined FROM s66_source
        """).fetchone()
        ),
        "completed_batch_checkpoints": scalar(db, "SELECT count(*) FROM s66_batch_checkpoint"),
        "documentary_keys": scalar(db, "SELECT count(*) FROM s66_record"),
        "occurrences": scalar(db, "SELECT count(*) FROM s66_occurrence"),
        "territories_with_observations_literal": scalar(
            db,
            """
            SELECT count(DISTINCT municipality) FROM s66_record WHERE trim(coalesce(municipality,''))!=''
        """,
        ),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--database", type=Path, default=SESSION / "master_session66.sqlite")
    parser.add_argument("--reports", type=Path, default=ROOT / "reports/session_66")
    parser.add_argument("--validate", action="store_true")
    args = parser.parse_args()
    args.reports.mkdir(mode=0o700, parents=True, exist_ok=True)
    with sqlite3.connect(args.database.resolve().as_uri() + "?mode=ro", uri=True) as db:
        db.row_factory = sqlite3.Row
        attach_readonly(db, args.baseline, "baseline")
        export(db, args.reports)
        metrics = summarize(db)
        metrics["baseline_sha256"] = digest(args.baseline)
        if args.validate:
            metrics["validation"] = validation(db)
            save_json(args.reports / "data_quality_summary.json", metrics["validation"])
        replay = args.reports / "replay_validation.json"
        if replay.is_file():
            metrics["replay_validation"] = json.loads(replay.read_bytes())
        save_json(args.reports / "before_after_metrics.json", metrics)


if __name__ == "__main__":
    main()
