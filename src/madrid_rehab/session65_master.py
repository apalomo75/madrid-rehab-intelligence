"""Build and validate the private S65 master from an audited staging directory."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
import tempfile
from pathlib import Path

from madrid_rehab.bdns import normalize_nif
from madrid_rehab.session64_master import copy_s63_to_s64
from madrid_rehab.session65_administrative import import_administrative
from madrid_rehab.session65_professionals import host, import_professionals
from madrid_rehab.session65_raw import ingest_staging, source_lineage, write_report
from madrid_rehab.session65_territory import reconcile_territory

ROLE_GROUPS = {
    "administrators": ("administrator", "administrator_individual"),
    "rehabilitators": ("rehabilitator",),
    "auxiliary": ("auxiliary",),
}
FACT_KEYS = {
    "contact": ("contact_type", "contact_value"),
    "office": ("address", "municipality", "postal_code"),
    "specialty": ("specialty",),
    "service_area": ("area_label",),
    "project_observation": ("project_label", "project_stage", "reported_date"),
}


def scalar(db: sqlite3.Connection, query: str, values: tuple = ()):
    return db.execute(query, values).fetchone()[0]


def save_json(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    path.chmod(0o600)


def attach_readonly(db: sqlite3.Connection, path: Path, name: str) -> None:
    db.execute(f"ATTACH DATABASE ? AS {name}", (path.resolve().as_uri() + "?mode=ro",))


def professional_counts(db: sqlite3.Connection) -> dict:
    metrics = {}
    for label, roles in ROLE_GROUPS.items():
        marks = ",".join("?" for _ in roles)
        entry = metrics[label] = {}
        for tag, schema in (("S64", "baseline"), ("S65", "main")):
            entry[tag] = scalar(
                db,
                f"SELECT count(*) FROM {schema}.commercial_entity WHERE entity_type IN ({marks})",
                roles,
            )
            entry[tag + "_contactable"] = scalar(
                db,
                f"""SELECT count(DISTINCT e.entity_id) FROM {schema}.commercial_entity e
                        JOIN {schema}.commercial_entity_contact USING(entity_id)
                        WHERE e.entity_type IN ({marks})""",
                roles,
            )
            entry[tag + "_canonical"] = scalar(
                db,
                f"SELECT count(*) FROM {schema}.commercial_entity WHERE canonical=1 "
                f"AND entity_type IN ({marks})",
                roles,
            )
        entry["new_net"] = entry["S65"] - entry["S64"]
        entry["new_net_with_contact"] = scalar(
            db,
            f"""SELECT count(DISTINCT e.entity_id) FROM commercial_entity e
                    JOIN commercial_entity_contact USING(entity_id)
                    WHERE e.first_source_table='s65' AND e.entity_type IN ({marks})""",
            roles,
        )
        entry["new_net_without_contact"] = entry["new_net"] - entry["new_net_with_contact"]
        for cohort, condition in (
            ("ZIP", "r.lot!='ACQUISITION'"),
            ("acquisition", "r.lot='ACQUISITION'"),
        ):
            entry[cohort + "_bruto"] = scalar(
                db,
                f"""SELECT count(*) FROM s65_professional_decision d
                    JOIN s65_observation o USING(observation_id) JOIN s65_resource r USING(resource_id)
                    WHERE d.role IN ({marks}) AND {condition}""",
                roles,
            )
            entry[cohort + "_distinct_matched_identities"] = scalar(
                db,
                f"""SELECT count(DISTINCT d.entity_id) FROM s65_professional_decision d
                    JOIN s65_observation o USING(observation_id) JOIN s65_resource r USING(resource_id)
                    WHERE d.role IN ({marks}) AND {condition}""",
                roles,
            )
            entry[cohort + "_new_net"] = scalar(
                db,
                f"""SELECT count(*) FROM commercial_entity e JOIN s65_observation o
                    ON o.observation_id=e.first_source_id JOIN s65_resource r USING(resource_id)
                    WHERE e.first_source_table='s65' AND e.entity_type IN ({marks})
                    AND {condition}""",
                roles,
            )
    return metrics


def normalized_contact(kind: str, value: str) -> str:
    if kind == "website":
        return host(value) or value.strip().casefold()
    if kind == "phone":
        digits = re.sub(r"\D", "", value)
        if len(digits) == 13 and digits.startswith("0034"):
            return digits[4:]
        return digits[2:] if len(digits) == 11 and digits.startswith("34") else digits
    return value.strip().casefold()


def professional_facts(db: sqlite3.Connection, reports: Path) -> dict:
    db.execute("""CREATE TEMP TABLE IF NOT EXISTS s65_new_professional_fact(
        fact_kind TEXT, entity_id TEXT, source_record_id TEXT
    )""")
    db.execute("DELETE FROM temp.s65_new_professional_fact")
    db.create_function("s65_normalized_contact", 2, normalized_contact, deterministic=True)
    counts = {}
    for kind, columns in FACT_KEYS.items():
        table = "commercial_entity_" + kind
        expressions = [
            "s65_normalized_contact(c.contact_type,c.contact_value)"
            if kind == "contact" and column == "contact_value"
            else f"lower(trim(c.{column}))"
            for column in columns
        ]
        field_sql = ",".join(expressions)
        named_fields = ",".join(f"{expr} AS value_{idx}" for idx, expr in enumerate(expressions))
        address = "WHERE c.address IS NOT NULL AND trim(c.address)!=''" if kind == "office" else ""
        db.execute(
            f"""INSERT INTO temp.s65_new_professional_fact
                WITH incoming AS (
                    SELECT c.entity_id,{named_fields},min(s.source_record_id) AS record
                    FROM main.{table} c JOIN main.commercial_entity_source s USING(source_link_id)
                    WHERE s.source_table='s65' {
                "AND c.address IS NOT NULL AND trim(c.address)!=''" if kind == "office" else ""
            }
                    GROUP BY c.entity_id,{field_sql}
                ), previous AS (
                    SELECT DISTINCT c.entity_id,{named_fields}, 1 AS existed
                    FROM baseline.{table} c {address}
                )
                SELECT ?,i.entity_id,i.record FROM incoming i LEFT JOIN previous p ON
                    i.entity_id=p.entity_id AND """
            + " AND ".join(f"i.value_{idx} IS p.value_{idx}" for idx in range(len(columns)))
            + " WHERE p.existed IS NULL",
            (kind,),
        )
        counts[kind + "_new_distinct"] = scalar(
            db,
            "SELECT count(*) FROM temp.s65_new_professional_fact WHERE fact_kind=?",
            (kind,),
        )
    write_report(
        reports / "enriched_existing_entities.csv",
        [
            "entity_id",
            "name",
            "role",
            "observation_id",
            "lot",
            "file",
            "record",
            "source_url",
            "basis",
            "new_distinct_values_from_record",
        ],
        db.execute("""SELECT d.entity_id,e.display_name,d.role,d.observation_id,r.lot,r.path,
            o.locator,o.source_url,d.basis,group_concat(f.fact_kind)
            FROM s65_professional_decision d JOIN commercial_entity e USING(entity_id)
            JOIN s65_observation o USING(observation_id) JOIN s65_resource r USING(resource_id)
            LEFT JOIN temp.s65_new_professional_fact f ON f.source_record_id=o.observation_id
            AND d.entity_id=f.entity_id
            WHERE d.disposition='S64_match' GROUP BY d.observation_id
            ORDER BY e.entity_id,r.lot,r.path,o.locator"""),
    )
    counts["existing_entities_with_new_values"] = scalar(
        db,
        """SELECT count(DISTINCT entity_id) FROM temp.s65_new_professional_fact
               JOIN baseline.commercial_entity USING(entity_id)""",
    )
    return counts


def batch_reports(db: sqlite3.Connection, reports: Path) -> dict:
    write_report(
        reports / "import_results_by_batch.csv",
        [
            "lot",
            "resources",
            "raw_observations",
            "exact_unique_payloads",
            "professional_rows",
            "professional_matches_s64",
            "professional_new",
            "professional_pending",
            "new_h",
            "aid_rows",
            "acts_rows",
            "relationships_rows",
        ],
        db.execute("""
            WITH raw AS (SELECT lot,count(DISTINCT resource_id) AS resources,
                          count(observation_id) AS observations,
                          count(DISTINCT payload_sha256) AS payloads
                         FROM s65_resource LEFT JOIN s65_observation USING(resource_id) GROUP BY lot),
                 pro AS (SELECT lot,count(*) AS rows,
                          sum(disposition='S64_match') AS existing,sum(disposition='new_identity') AS new,
                          sum(disposition='identity_review') AS pending
                         FROM s65_professional_decision JOIN s65_observation USING(observation_id)
                         JOIN s65_resource USING(resource_id) GROUP BY lot),
                 adm AS (SELECT lot,sum(administrative_kind='aid_observation') AS aid,
                          sum(administrative_kind='work_or_administrative_action') AS acts
                         FROM s65_administrative_observation JOIN s65_observation USING(observation_id)
                         JOIN s65_resource USING(resource_id) GROUP BY lot),
                 h AS (SELECT lot,count(*) AS added FROM s65_new_community n
                       JOIN s65_observation o ON o.observation_id=n.first_observation_id
                       JOIN s65_resource USING(resource_id) GROUP BY lot),
                 d AS (SELECT lot,count(*) AS rows FROM s65_documentary_relationship
                       JOIN s65_observation USING(observation_id)
                       JOIN s65_resource USING(resource_id) GROUP BY lot)
            SELECT lot,raw.resources,raw.observations,raw.payloads,
                   coalesce(pro.rows,0),coalesce(pro.existing,0),coalesce(pro.new,0),
                   coalesce(pro.pending,0),coalesce(h.added,0),
                   coalesce(adm.aid,0),coalesce(adm.acts,0),coalesce(d.rows,0)
            FROM raw LEFT JOIN pro USING(lot) LEFT JOIN adm USING(lot)
            LEFT JOIN h USING(lot) LEFT JOIN d USING(lot) ORDER BY lot
        """),
    )
    write_report(
        reports / "batch_overlap.csv",
        ["lot_a", "lot_b", "exact_payloads_shared", "professional_identities_shared"],
        db.execute("""
            WITH payload_lots AS (
                SELECT DISTINCT lot,payload_sha256 FROM s65_observation JOIN s65_resource USING(resource_id)
                WHERE lot LIKE 'Madrid_Rehab_%'
            ), prof_lots AS (
                SELECT DISTINCT lot,entity_id FROM s65_professional_decision
                JOIN s65_observation USING(observation_id) JOIN s65_resource USING(resource_id)
                WHERE entity_id IS NOT NULL AND lot LIKE 'Madrid_Rehab_%'
            ), pairs AS (
                SELECT DISTINCT a.lot AS a,b.lot AS b FROM s65_resource a JOIN s65_resource b
                ON a.lot<b.lot WHERE a.lot LIKE 'Madrid_Rehab_%' AND b.lot LIKE 'Madrid_Rehab_%'
            ), payload_overlap AS (
                SELECT a.lot AS a,b.lot AS b,count(*) AS n FROM payload_lots a JOIN payload_lots b
                ON a.lot<b.lot AND a.payload_sha256=b.payload_sha256 GROUP BY 1,2
            ), prof_overlap AS (
                SELECT a.lot AS a,b.lot AS b,count(*) AS n FROM prof_lots a JOIN prof_lots b
                ON a.lot<b.lot AND a.entity_id=b.entity_id GROUP BY 1,2
            )
            SELECT a,b,coalesce(x.n,0),coalesce(p.n,0) FROM pairs
            LEFT JOIN payload_overlap x USING(a,b) LEFT JOIN prof_overlap p USING(a,b) ORDER BY 1,2
        """),
    )
    return {
        "resources": scalar(db, "SELECT count(*) FROM s65_resource"),
        "package_observations": scalar(
            db,
            """SELECT count(*) FROM s65_observation
            JOIN s65_resource USING(resource_id) WHERE lot!='ACQUISITION'""",
        ),
        "package_exact_duplicate_payload_occurrences": scalar(
            db,
            """SELECT count(*)-
            count(DISTINCT payload_sha256) FROM s65_observation JOIN s65_resource USING(resource_id)
            WHERE lot!='ACQUISITION'""",
        ),
        "additional_acquisition_records": scalar(
            db,
            """SELECT count(*) FROM s65_observation
            JOIN s65_resource USING(resource_id) WHERE lot='ACQUISITION'""",
        ),
        "source_urls_in_record_fields": scalar(
            db, "SELECT count(DISTINCT url) FROM s65_source_occurrence"
        ),
    }


def table_names(db: sqlite3.Connection, schema: str) -> list[str]:
    return [
        row[0]
        for row in db.execute(
            f"SELECT name FROM {schema}.sqlite_schema WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    ]


def identifier(text: str) -> str:
    return '"' + text.replace('"', '""') + '"'


def has_missing_rows(db: sqlite3.Connection, name: str, source: str, target: str) -> bool:
    escaped = identifier(name)
    metadata = list(db.execute(f"PRAGMA {source}.table_info({escaped})"))
    keys = [identifier(row[1]) for row in metadata if row[5]]
    if keys:
        match = " AND ".join(f"a.{column} IS b.{column}" for column in keys)
        comparisons = " AND ".join(
            f"a.{identifier(row[1])} IS b.{identifier(row[1])}" for row in metadata
        )
        return (
            db.execute(
                f"""SELECT 1 FROM {source}.{escaped} a WHERE NOT EXISTS (
                 SELECT 1 FROM {target}.{escaped} b WHERE {match} AND {comparisons}
            ) LIMIT 1"""
            ).fetchone()
            is not None
        )
    cols = ",".join(identifier(row[1]) for row in metadata)
    query = f"""WITH expected AS (SELECT {cols},count(*) AS n FROM {source}.{escaped} GROUP BY {cols}),
                     found AS (SELECT {cols},count(*) AS n FROM {target}.{escaped} GROUP BY {cols})
                SELECT 1 FROM expected a LEFT JOIN found b ON """
    query += " AND ".join(f"a.{identifier(row[1])} IS b.{identifier(row[1])}" for row in metadata)
    return db.execute(query + " WHERE a.n>coalesce(b.n,0) LIMIT 1").fetchone() is not None


def check_database(db: sqlite3.Connection) -> dict:
    integrity = [row[0] for row in db.execute("PRAGMA main.integrity_check")]
    foreign = [list(row) for row in db.execute("PRAGMA main.foreign_key_check")]
    changed = db.execute("""SELECT name,type,sql FROM baseline.sqlite_schema WHERE sql IS NOT NULL
                            EXCEPT SELECT name,type,sql FROM main.sqlite_schema""").fetchall()
    tables = table_names(db, "baseline")
    preservation = {}
    for name in tables:
        if has_missing_rows(db, name, "baseline", "main"):
            preservation[name] = "missing or changed row"
    invalid_h = sum(
        not (nif.startswith("H") and normalize_nif(nif) == nif)
        for (nif,) in db.execute("SELECT nif FROM s65_new_community")
    )
    source_missing = scalar(
        db,
        """SELECT count(*) FROM commercial_entity_source s LEFT JOIN s65_observation o
            ON o.observation_id=s.source_record_id WHERE s.source_table='s65'
            AND (o.observation_id IS NULL OR o.source_url IS NULL)""",
    )
    duplicate_tax_ids = scalar(
        db,
        """SELECT count(*) FROM (SELECT tax_id FROM commercial_entity WHERE tax_id IS NOT NULL
               GROUP BY 1 HAVING count(*)>1 AND sum(first_source_table='s65')>0)""",
    )
    report = {
        "integrity_check": integrity,
        "foreign_key_violations": foreign,
        "preserved_original_tables": len(tables),
        "changed_original_schema_objects": [list(row) for row in changed],
        "missing_or_changed_original_rows": preservation,
        "invalid_new_h": invalid_h,
        "professional_sources_missing_lineage": source_missing,
        "duplicate_tax_keys_involving_new_entities": duplicate_tax_ids,
    }
    if integrity != ["ok"] or foreign or changed or preservation or invalid_h or source_missing:
        raise ValueError(f"S65 validation failed: {report}")
    return report


def import_all(
    db: sqlite3.Connection,
    staging: Path,
    archive: Path,
    acquisition: Path,
    processed: Path,
    reports: Path,
) -> dict:
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.execute("PRAGMA cache_size=-64000")
    ingest_staging(db, staging, archive, acquisition)
    professionals = import_professionals(db, reports)
    administrative = import_administrative(db, reports)
    db.commit()
    territorial = reconcile_territory(db, processed, reports)
    return {
        "professional_reconciliation": professionals,
        "administrative": administrative,
        "territorial_snapshot_comparison": territorial,
    }


def run(
    baseline: Path,
    output: Path,
    reports: Path,
    staging: Path,
    archive: Path,
    acquisition: Path,
    processed: Path,
    replay_check: bool = False,
) -> dict:
    copy_s63_to_s64(baseline.resolve(), output.resolve())
    return consolidate(
        output, baseline, reports, staging, archive, acquisition, processed, replay_check
    )


def consolidate(
    output: Path,
    baseline: Path,
    reports: Path,
    staging: Path,
    archive: Path,
    acquisition: Path,
    processed: Path,
    replay_check: bool,
) -> dict:
    reports.mkdir(parents=True, exist_ok=True, mode=0o700)
    with sqlite3.connect(output.resolve().as_uri(), uri=True) as db:
        attach_readonly(db, baseline, "baseline")
        metrics = import_all(db, staging, archive, acquisition, processed, reports)
        metrics.update(professional_counts(db))
        metrics["professional_new_values"] = professional_facts(db, reports)
        metrics["intake"] = batch_reports(db, reports)
        source_lineage(db, reports)
        metrics["validation"] = check_database(db)
        with baseline.open("rb") as file:
            metrics["baseline_copy_sha256"] = hashlib.file_digest(file, "sha256").hexdigest()
    if replay_check:
        metrics["validation"]["repeat_import"] = repeat_import(
            output, staging, archive, acquisition, processed
        )
    save_json(reports / "before_after_metrics.json", metrics)
    return metrics


def repeat_import(
    output: Path, staging: Path, archive: Path, acquisition: Path, processed: Path
) -> dict:
    with tempfile.TemporaryDirectory(prefix="s65-replay-", dir=output.parent) as temp:
        temp_dir = Path(temp)
        replay = temp_dir / "replay.sqlite"
        copy_s63_to_s64(output.resolve(), replay.resolve())
        with sqlite3.connect(replay.resolve().as_uri(), uri=True) as db:
            import_all(db, staging, archive, acquisition, processed, temp_dir)
            attach_readonly(db, output, "finaldb")
            tables = table_names(db, "finaldb")
            for name in tables:
                escaped = identifier(name)
                for source, target in (("main", "finaldb"), ("finaldb", "main")):
                    if has_missing_rows(db, name, source, target):
                        raise ValueError(f"Unexpected replay row in {name}")
                if scalar(db, f"SELECT count(*) FROM main.{escaped}") != scalar(
                    db, f"SELECT count(*) FROM finaldb.{escaped}"
                ):
                    raise ValueError(f"Unexpected replay cardinality in {name}")
    return {"tables_compared_both_directions": len(tables), "changed_tables": 0}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--reports", type=Path, required=True)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--acquisition", type=Path, required=True)
    parser.add_argument("--processed", type=Path, default=Path("data/processed"))
    parser.add_argument("--replay-check", action="store_true")
    args = parser.parse_args()
    run(
        args.baseline,
        args.output,
        args.reports,
        args.staging,
        args.archive,
        args.acquisition,
        args.processed,
        args.replay_check,
    )


if __name__ == "__main__":
    main()
