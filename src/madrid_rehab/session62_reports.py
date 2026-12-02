"""Private metrics and inventory reports for the S62 commercial catalog."""

from __future__ import annotations

import csv
import json
import os
import sqlite3
import tempfile
from pathlib import Path
from typing import Any

from madrid_rehab.session62_catalog import CatalogBuilder, build_catalog


def _count(db: sqlite3.Connection, query: str, params: tuple[Any, ...] = ()) -> int:
    return int(db.execute(query, params).fetchone()[0])


def _write_csv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _catalog_lists(db: sqlite3.Connection, out: Path) -> dict[str, Any]:
    entities: list[dict[str, Any]] = []
    for row in db.execute("""
        SELECT e.entity_id,e.entity_type,e.display_name,e.legal_name,e.tax_id,e.office_municipality,
          e.evidence_level,e.canonical,e.identity_basis,e.first_source_table,
          EXISTS(SELECT 1 FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id AND c.contact_type='phone') has_phone,
          EXISTS(SELECT 1 FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id AND c.contact_type='email') has_email,
          EXISTS(SELECT 1 FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id AND c.contact_type='website') has_website,
          (SELECT group_concat(DISTINCT value) FROM (SELECT c.contact_value value FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id AND c.contact_type='phone')) phone_values,
          (SELECT group_concat(DISTINCT value) FROM (SELECT c.contact_value value FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id AND c.contact_type='email')) email_values,
          (SELECT group_concat(DISTINCT value) FROM (SELECT c.contact_value value FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id AND c.contact_type='website')) website_values,
          (SELECT group_concat(DISTINCT municipality) FROM commercial_entity_office o WHERE o.entity_id=e.entity_id AND municipality IS NOT NULL) office_municipalities,
          (SELECT group_concat(DISTINCT area_label) FROM commercial_entity_service_area s WHERE s.entity_id=e.entity_id) service_areas,
          (SELECT group_concat(DISTINCT specialty) FROM commercial_entity_specialty s WHERE s.entity_id=e.entity_id) specialties,
          (SELECT count(*) FROM commercial_entity_source s WHERE s.entity_id=e.entity_id) source_count
        FROM commercial_entity e ORDER BY e.entity_type,e.display_name COLLATE NOCASE,e.entity_id
    """):
        entities.append(dict(row))
    admin_rows = [
        r for r in entities if r["entity_type"] in {"administrator", "administrator_individual"}
    ]
    rehab_rows = [r for r in entities if r["entity_type"] in {"rehabilitator", "auxiliary"}]
    fields = [
        "entity_id",
        "entity_type",
        "display_name",
        "legal_name",
        "tax_id",
        "office_municipality",
        "office_municipalities",
        "service_areas",
        "specialties",
        "phone_values",
        "email_values",
        "website_values",
        "has_phone",
        "has_email",
        "has_website",
        "evidence_level",
        "canonical",
        "identity_basis",
        "first_source_table",
        "source_count",
    ]
    _write_csv(out / "unique_administrators.csv", fields, admin_rows)
    _write_csv(out / "unique_rehabilitators.csv", fields, rehab_rows)

    offices = [
        dict(r)
        for r in db.execute("""
      SELECT o.office_id,o.entity_id,e.entity_type,e.display_name,o.address,o.postal_code,o.municipality,o.neighborhood,
             o.territorial_type,o.evidence_level,s.source_table,s.source_record_id,s.source_url
      FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id)
      LEFT JOIN commercial_entity_source s USING(source_link_id)
      ORDER BY e.entity_type,e.display_name,o.municipality,o.address
    """)
    ]
    _write_csv(
        out / "office_inventory.csv",
        [
            "office_id",
            "entity_id",
            "entity_type",
            "display_name",
            "address",
            "postal_code",
            "municipality",
            "neighborhood",
            "territorial_type",
            "evidence_level",
            "source_table",
            "source_record_id",
            "source_url",
        ],
        offices,
    )

    pending = [
        dict(r)
        for r in db.execute("""
      SELECT reference_id,entity_type,display_name,source_table,source_record_id,evidence_level,reason,source_url
      FROM commercial_reference_pending ORDER BY entity_type,source_table,display_name
    """)
    ]
    for r in db.execute("""SELECT c.candidate_id,c.entity_id_left,c.entity_id_right,c.basis,c.evidence_json,
          l.display_name left_name,l.entity_type left_type,r.display_name right_name
          FROM commercial_identity_candidate c JOIN commercial_entity l ON l.entity_id=c.entity_id_left
          JOIN commercial_entity r ON r.entity_id=c.entity_id_right ORDER BY l.entity_type,l.display_name"""):
        pending.append(
            {
                "reference_id": r[0],
                "entity_type": r[6],
                "display_name": f"{r[5]} ↔ {r[7]}",
                "source_table": "identity_candidate",
                "source_record_id": f"{r[1]} | {r[2]}",
                "evidence_level": "D",
                "reason": r[3],
                "source_url": "",
            }
        )
    _write_csv(
        out / "pending_identity_reviews.csv",
        [
            "reference_id",
            "entity_type",
            "display_name",
            "source_table",
            "source_record_id",
            "evidence_level",
            "reason",
            "source_url",
        ],
        pending,
    )
    return {
        "entities": entities,
        "admins": admin_rows,
        "rehabs": rehab_rows,
        "offices": offices,
        "pending": pending,
    }


def build_reports(
    base_path: str | Path, master_path: str | Path, outdir: str | Path, acquisition_dir: str | Path
) -> dict[str, Any]:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    build_result = build_catalog(str(master_path), acquisition_dir)
    base = sqlite3.connect(f"file:{Path(base_path)}?mode=ro", uri=True)
    db = sqlite3.connect(master_path)
    db.row_factory = sqlite3.Row
    community_acquisition = _integrate_community_acquisition(
        db, Path(acquisition_dir) / "communities" / "records.json"
    )
    # Persist the private observation lanes: without this commit the reports
    # would include the imported rows while connection close rolled them back.
    db.commit()
    catalog = _catalog_lists(db, out)
    baseline_catalog = _baseline_catalog_summary(base_path)
    after_catalog = _catalog_summary(db)

    def base_metrics(conn: sqlite3.Connection) -> dict[str, int]:
        return {
            "canonical_administrators": _count(
                conn, "SELECT count(*) FROM professional WHERE role='administrator'"
            ),
            "canonical_administrator_desks": _count(
                conn, "SELECT count(*) FROM administrator_desk"
            ),
            "canonical_rehabilitators": _count(
                conn, "SELECT count(*) FROM professional WHERE role='contractor'"
            ),
            "communities_nif_h": _count(conn, "SELECT count(*) FROM community WHERE nif LIKE 'H%'"),
            "bdns_canonical_grants": _count(
                conn, "SELECT count(DISTINCT id) FROM grant_event WHERE id LIKE 'bdns:%'"
            ),
        }

    baseline = base_metrics(base)
    after = base_metrics(db)
    contact_counts = {}
    for role, labels in (
        ("administrator", ["administrator", "administrator_individual"]),
        ("rehabilitator", ["rehabilitator", "auxiliary"]),
    ):
        placeholders = ",".join("?" for _ in labels)
        contact_counts[role] = {
            "identified_after_strong_dedup": _count(
                db,
                f"SELECT count(*) FROM commercial_entity WHERE entity_type IN ({placeholders})",
                tuple(labels),
            ),
            "canonical_profiles": _count(
                db,
                "SELECT count(*) FROM commercial_entity WHERE canonical=1 AND entity_type IN ("
                + placeholders
                + ")",
                tuple(labels),
            ),
            "with_phone": _count(
                db,
                f"SELECT count(DISTINCT e.entity_id) FROM commercial_entity e JOIN commercial_entity_contact c USING(entity_id) WHERE e.entity_type IN ({placeholders}) AND c.contact_type='phone'",
                tuple(labels),
            ),
            "with_email": _count(
                db,
                f"SELECT count(DISTINCT e.entity_id) FROM commercial_entity e JOIN commercial_entity_contact c USING(entity_id) WHERE e.entity_type IN ({placeholders}) AND c.contact_type='email'",
                tuple(labels),
            ),
            "with_website": _count(
                db,
                f"SELECT count(DISTINCT e.entity_id) FROM commercial_entity e JOIN commercial_entity_contact c USING(entity_id) WHERE e.entity_type IN ({placeholders}) AND c.contact_type='website'",
                tuple(labels),
            ),
            "with_any_contact": _count(
                db,
                f"SELECT count(DISTINCT e.entity_id) FROM commercial_entity e JOIN commercial_entity_contact c USING(entity_id) WHERE e.entity_type IN ({placeholders})",
                tuple(labels),
            ),
            "without_any_contact": _count(
                db,
                f"SELECT count(*) FROM commercial_entity e WHERE e.entity_type IN ({placeholders}) AND NOT EXISTS(SELECT 1 FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id)",
                tuple(labels),
            ),
            "with_A_or_B_contact_evidence": _count(
                db,
                f"""SELECT count(DISTINCT e.entity_id) FROM commercial_entity e
                JOIN commercial_entity_contact c USING(entity_id) WHERE e.entity_type IN ({placeholders}) AND c.evidence_level IN ('A','B')""",
                tuple(labels),
            ),
            "with_C_or_D_contact_evidence_only": _count(
                db,
                f"""SELECT count(DISTINCT e.entity_id) FROM commercial_entity e
                JOIN commercial_entity_contact c USING(entity_id) WHERE e.entity_type IN ({placeholders}) AND c.evidence_level IN ('C','D')
                AND NOT EXISTS(SELECT 1 FROM commercial_entity_contact c2 WHERE c2.entity_id=e.entity_id AND c2.evidence_level IN ('A','B'))""",
                tuple(labels),
            ),
        }
    acquisition = {}
    for source in (
        "s62_admins",
        "s62_admins_capital",
        "s62_rehabilitators",
        "s62_rehabilitators_additional",
    ):
        acquisition[source] = {
            "source_observations": _count(
                db, "SELECT count(*) FROM commercial_entity_source WHERE source_table=?", (source,)
            ),
            "distinct_entities_touched": _count(
                db,
                "SELECT count(DISTINCT entity_id) FROM commercial_entity_source WHERE source_table=?",
                (source,),
            ),
            "net_new_entity_ids": _count(
                db,
                """SELECT count(DISTINCT x.entity_id) FROM commercial_entity_source x
              WHERE x.source_table=? AND NOT EXISTS(SELECT 1 FROM commercial_entity_source y WHERE y.entity_id=x.entity_id AND y.source_table<>?)""",
                (source, source),
            ),
            "enriched_existing_entity_ids": _count(
                db,
                """SELECT count(DISTINCT x.entity_id) FROM commercial_entity_source x
              WHERE x.source_table=? AND EXISTS(SELECT 1 FROM commercial_entity_source y WHERE y.entity_id=x.entity_id AND y.source_table<>?)""",
                (source, source),
            ),
            "net_new_entity_ids_by_type": {
                str(r[0]): int(r[1])
                for r in db.execute(
                    """SELECT e.entity_type,count(DISTINCT e.entity_id)
              FROM commercial_entity_source x JOIN commercial_entity e USING(entity_id)
              WHERE x.source_table=? AND NOT EXISTS(SELECT 1 FROM commercial_entity_source y WHERE y.entity_id=x.entity_id AND y.source_table NOT LIKE 's62_%')
              GROUP BY e.entity_type""",
                    (source,),
                )
            },
            "net_new_ids_with_any_published_channel": _count(
                db,
                """SELECT count(DISTINCT x.entity_id) FROM commercial_entity_source x
              JOIN commercial_entity_contact c USING(entity_id) WHERE x.source_table=? AND NOT EXISTS
              (SELECT 1 FROM commercial_entity_source y WHERE y.entity_id=x.entity_id AND y.source_table NOT LIKE 's62_%')""",
                (source,),
            ),
            "net_new_ids_with_A_or_B_channel": _count(
                db,
                """SELECT count(DISTINCT x.entity_id) FROM commercial_entity_source x
              JOIN commercial_entity_contact c USING(entity_id) WHERE x.source_table=? AND c.evidence_level IN ('A','B') AND NOT EXISTS
              (SELECT 1 FROM commercial_entity_source y WHERE y.entity_id=x.entity_id AND y.source_table NOT LIKE 's62_%')""",
                (source,),
            ),
        }
    acquisition_rollup = {}
    for role, sources in (
        ("administrator", ("s62_admins", "s62_admins_capital")),
        ("rehabilitator", ("s62_rehabilitators", "s62_rehabilitators_additional")),
    ):
        marks = ",".join("?" for _ in sources)
        acquisition_rollup[role] = {
            "source_observations": _count(
                db,
                f"SELECT count(*) FROM commercial_entity_source WHERE source_table IN ({marks})",
                sources,
            ),
            "distinct_entities_touched": _count(
                db,
                f"SELECT count(DISTINCT entity_id) FROM commercial_entity_source WHERE source_table IN ({marks})",
                sources,
            ),
            "net_new_entities_vs_pre_S62_sources": _count(
                db,
                f"""SELECT count(DISTINCT x.entity_id) FROM commercial_entity_source x
                WHERE x.source_table IN ({marks}) AND NOT EXISTS(SELECT 1 FROM commercial_entity_source y WHERE y.entity_id=x.entity_id AND y.source_table NOT LIKE 's62_%')""",
                sources,
            ),
            "net_new_entities_with_any_channel": _count(
                db,
                f"""SELECT count(DISTINCT x.entity_id) FROM commercial_entity_source x
                JOIN commercial_entity_contact c USING(entity_id) WHERE x.source_table IN ({marks}) AND NOT EXISTS
                (SELECT 1 FROM commercial_entity_source y WHERE y.entity_id=x.entity_id AND y.source_table NOT LIKE 's62_%')""",
                sources,
            ),
            "net_new_entities_with_A_B_channel": _count(
                db,
                f"""SELECT count(DISTINCT x.entity_id) FROM commercial_entity_source x
                JOIN commercial_entity_contact c USING(entity_id) WHERE x.source_table IN ({marks}) AND c.evidence_level IN ('A','B') AND NOT EXISTS
                (SELECT 1 FROM commercial_entity_source y WHERE y.entity_id=x.entity_id AND y.source_table NOT LIKE 's62_%')""",
                sources,
            ),
            "net_new_entities_by_type": {
                str(r[0]): int(r[1])
                for r in db.execute(
                    f"""SELECT e.entity_type,count(DISTINCT e.entity_id)
                FROM commercial_entity_source x JOIN commercial_entity e USING(entity_id) WHERE x.source_table IN ({marks}) AND NOT EXISTS
                (SELECT 1 FROM commercial_entity_source y WHERE y.entity_id=x.entity_id AND y.source_table NOT LIKE 's62_%') GROUP BY e.entity_type""",
                    sources,
                )
            },
        }
    community_metrics = {
        "canonical_nif_h": after["communities_nif_h"],
        "s61_h_reference_rows": _count(
            db, "SELECT count(DISTINCT nif) FROM session61_community_reference WHERE nif LIKE 'H%'"
        ),
        "s62_new_unique_h_nifs_vs_s61_including_excluded_applicants": community_acquisition[
            "new_unique_h_nifs_vs_s61"
        ],
        "s62_new_unique_h_nifs_with_award_evidence": community_acquisition[
            "new_award_h_nifs_vs_s61"
        ],
        "accumulated_unique_h_nif_identities_including_references": _count(
            db,
            """SELECT count(DISTINCT nif) FROM (
            SELECT nif FROM community WHERE nif LIKE 'H%'
            UNION SELECT nif FROM session61_community_reference WHERE nif LIKE 'H%'
            UNION SELECT beneficiary_nif AS nif FROM session62_community_reference WHERE beneficiary_nif LIKE 'H%'
        )""",
        ),
        "s62_community_reference_rows": community_acquisition["community_reference_rows"],
        "s62_new_concession_observations": community_acquisition["new_errp_concessions"],
        "s62_approved_arrur_observations": community_acquisition["arrur_approved_award_rows"],
        "s62_excluded_application_references": community_acquisition[
            "excluded_application_references"
        ],
        "s61_award_observations": _count(db, "SELECT count(*) FROM session61_award_observation"),
        "s61_approved_arrur_observations": _count(
            db,
            "SELECT count(*) FROM session61_award_observation WHERE administrative_state='approved_beneficiary_list_not_payment'",
        ),
        "s55b_named_community_observations": _count(
            db, "SELECT count(*) FROM session55b_prospect WHERE entity_type='community'"
        ),
        "bdns_grants_canonical": after["bdns_canonical_grants"],
    }
    _write_csv(
        out / "new_communities.csv",
        [
            "reference_id",
            "record_type",
            "nif",
            "name",
            "municipality",
            "address",
            "program",
            "administrative_state",
            "source_url",
            "reuse_scope",
        ],
        [
            dict(r)
            for r in db.execute("""SELECT reference_id,record_type,beneficiary_nif nif,beneficiary_name name,
                   municipality,address,program,administrative_state,source_url,reuse_scope
                   FROM session62_community_reference ORDER BY record_type,municipality,beneficiary_nif""")
        ],
    )
    _write_csv(
        out / "new_grants.csv",
        [
            "observation_id",
            "nif",
            "beneficiary_name",
            "municipality",
            "address",
            "program",
            "concession_id",
            "application_case",
            "amount_cents",
            "awarded_on",
            "administrative_state",
            "payment_status",
            "works_status",
            "source_url",
            "reuse_scope",
        ],
        [
            dict(r)
            for r in db.execute("""SELECT observation_id,beneficiary_nif nif,beneficiary_name,municipality,address,program,
                    concession_id,application_case,amount_cents,awarded_on,administrative_state,payment_status,works_status,source_url,reuse_scope
                    FROM session62_award_observation ORDER BY municipality,program,concession_id""")
        ],
    )
    _write_csv(
        out / "rehabilitation_project_observations.csv",
        [
            "project_observation_id",
            "entity_id",
            "company",
            "project_label",
            "municipality",
            "address",
            "specialty",
            "project_stage",
            "reported_date",
            "evidence_level",
            "source_url",
        ],
        [
            dict(r)
            for r in db.execute("""SELECT p.project_observation_id,p.entity_id,e.display_name company,p.project_label,
                   p.municipality,p.address,p.specialty,p.project_stage,p.reported_date,p.evidence_level,s.source_url
                   FROM commercial_entity_project_observation p JOIN commercial_entity e USING(entity_id)
                   LEFT JOIN commercial_entity_source s USING(source_link_id) ORDER BY e.display_name,p.project_label""")
        ],
    )
    new_entities = []
    for source, row in acquisition.items():
        for ent in db.execute(
            """SELECT DISTINCT e.entity_id,e.entity_type,e.display_name,e.office_municipality,e.evidence_level,
             e.canonical,e.identity_basis FROM commercial_entity e JOIN commercial_entity_source s USING(entity_id)
             WHERE s.source_table=? ORDER BY e.display_name""",
            (source,),
        ):
            had_prior_source = bool(
                db.execute(
                    "SELECT 1 FROM commercial_entity_source WHERE entity_id=? AND source_table NOT LIKE 's62_%' LIMIT 1",
                    (ent["entity_id"],),
                ).fetchone()
            )
            new_entities.append(
                {"source": source, **dict(ent), "net_new_in_s62": not had_prior_source}
            )
    _write_csv(
        out / "new_entities.csv",
        [
            "source",
            "entity_id",
            "entity_type",
            "display_name",
            "office_municipality",
            "evidence_level",
            "canonical",
            "identity_basis",
            "net_new_in_s62",
        ],
        new_entities,
    )

    source_inventory = []
    for (table,) in db.execute(
        "SELECT name FROM sqlite_master WHERE type='table' AND (name LIKE 'session%professional%' OR name LIKE 'session%candidate%' OR name LIKE 'session%prospect%' OR name LIKE 'session%observation%' OR name LIKE 'session%community%') ORDER BY name"
    ):
        count = _count(db, f'SELECT count(*) FROM "{table}"')
        source_inventory.append(
            {
                "session_table": table,
                "raw_rows": count,
                "catalog_entity_sources": _count(
                    db,
                    "SELECT count(*) FROM commercial_entity_source WHERE source_table=?",
                    (table,),
                ),
                "pending_rows": _count(
                    db,
                    "SELECT count(*) FROM commercial_reference_pending WHERE source_table=?",
                    (table,),
                ),
                "artifact": "S61 master table",
                "note": "Observation count is not unique entities; cross-source strong matches are reconciled in the private catalog.",
            }
        )
    for path in sorted(Path("data/private").glob("session_*/**/*")):
        if (
            not path.is_file()
            or path.suffix.casefold() not in {".json", ".csv"}
            or "session_62" in str(path)
        ):
            continue
        if path.name.casefold() not in {
            "records.json",
            "administrators.json",
            "contractors.json",
            "professionals.json",
            "prospects.json",
            "recovered_prospects.json",
            "community_prospects.json",
            "official_community_awards.json",
            "new_grants.json",
            "agent_a_admins.json",
            "agent_b_rehabilitators.json",
            "agent_c_rehabilitators.json",
            "rehabilitators.json",
            "admins.json",
            "prospects_enriched.json",
        }:
            continue
        row_count = 0
        if path.suffix.casefold() == ".json":
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(payload, list):
                    row_count = len(payload)
                elif isinstance(payload, dict):
                    for key in (
                        "records",
                        "items",
                        "observations",
                        "candidates",
                        "professionals",
                        "administrators",
                        "contractors",
                    ):
                        if isinstance(payload.get(key), list):
                            row_count = len(payload[key])
                            break
            except (OSError, json.JSONDecodeError):
                row_count = -1
        else:
            try:
                with path.open(encoding="utf-8-sig", newline="") as handle:
                    row_count = max(0, sum(1 for _ in csv.DictReader(handle)))
            except OSError:
                row_count = -1
        source_inventory.append(
            {
                "session_table": "historical_file_artifact",
                "raw_rows": row_count,
                "catalog_entity_sources": 0,
                "pending_rows": 0,
                "artifact": str(path),
                "note": "Historical source artifact remains preserved; not re-imported as a new entity solely from file presence.",
            }
        )
    _write_csv(
        out / "historical_source_inventory.csv",
        ["session_table", "raw_rows", "catalog_entity_sources", "pending_rows", "artifact", "note"],
        source_inventory,
    )

    _write_cumulative_coverage(db, out)
    _write_source_productivity(db, out)
    _write_manual_backlog(out)
    _write_source_access_register(Path(acquisition_dir), out)
    metrics = {
        "checked_on": "2026-12-02",
        "baseline_database": str(base_path),
        "master_database": str(master_path),
        "s61_base_counts": baseline,
        "s62_base_counts": after,
        "commercial_catalog_s61_before": baseline_catalog,
        "commercial_catalog_s62_after": after_catalog,
        "commercial_catalog_growth": {
            key: after_catalog.get(key, 0) - baseline_catalog.get(key, 0)
            for key in (
                "administrator_firms_or_desk_candidates",
                "administrator_individuals",
                "administrators_including_individuals",
                "rehabilitators",
                "admins_with_any_contact",
                "rehabilitators_with_any_contact",
                "office_observation_rows",
                "community_nif_h_canonical",
                "bdns_grants_canonical",
            )
        },
        "commercial_universe_after_strong_dedup": {
            "administrator_entities_including_individuals": contact_counts["administrator"],
            "administrator_office_observation_rows": len(catalog["offices"]),
            "unique_office_locations_by_entity": len(
                {
                    (
                        r["entity_id"],
                        (r["address"] or "").casefold(),
                        (r["postal_code"] or "").casefold(),
                        (r["municipality"] or "").casefold(),
                        (r["neighborhood"] or "").casefold(),
                    )
                    for r in catalog["offices"]
                }
            ),
            "administrator_firm_entities_only": _count(
                db, "SELECT count(*) FROM commercial_entity WHERE entity_type='administrator'"
            ),
            "administrator_individuals": _count(
                db,
                "SELECT count(*) FROM commercial_entity WHERE entity_type='administrator_individual'",
            ),
            "rehabilitator_entities": contact_counts["rehabilitator"],
            "possible_duplicate_pairs_unresolved": _count(
                db, "SELECT count(*) FROM commercial_identity_candidate"
            ),
            "possible_duplicate_pairs_by_type": {
                str(r[0]): int(r[1])
                for r in db.execute("""SELECT e.entity_type,count(*) FROM commercial_identity_candidate c
                JOIN commercial_entity e ON e.entity_id=c.entity_id_left GROUP BY e.entity_type""")
            },
            "ambiguous_references_pending": _count(
                db, "SELECT count(*) FROM commercial_reference_pending"
            ),
            "observation_links": _count(db, "SELECT count(*) FROM commercial_entity_source"),
            "project_observations": _count(
                db, "SELECT count(*) FROM commercial_entity_project_observation"
            ),
            "project_observations_by_stage": {
                str(r[0]): int(r[1])
                for r in db.execute(
                    "SELECT project_stage,count(*) FROM commercial_entity_project_observation GROUP BY project_stage"
                )
            },
            "warning": "Entity IDs are merged only by exact tax ID, corporate domain, explicit foreign key, or full name+address+municipality. Unresolved name-only candidates may include duplicate companies; these counts are a conservative catalog of distinct source identities, not a verified census of all Madrid firms.",
        },
        "contact_counts": contact_counts,
        "s62_acquisition": acquisition,
        "s62_acquisition_rollup": acquisition_rollup,
        "community_and_grant_metrics": community_metrics,
        "catalog_build": build_result,
        "community_acquisition": community_acquisition,
        "territorial_coverage": _territorial_summary(db),
    }
    (out / "commercial_universe_before_after.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    db.close()
    base.close()
    return metrics


def _catalog_summary(db: sqlite3.Connection) -> dict[str, int]:
    role_counts = {
        str(r[0]): int(r[1])
        for r in db.execute(
            "SELECT entity_type,count(*) FROM commercial_entity GROUP BY entity_type"
        )
    }
    admin_roles = ("administrator", "administrator_individual")
    rehab_roles = ("rehabilitator", "auxiliary")

    def contacts(roles: tuple[str, ...]) -> int:
        marks = ",".join("?" for _ in roles)
        return _count(
            db,
            f"SELECT count(DISTINCT e.entity_id) FROM commercial_entity e JOIN commercial_entity_contact c USING(entity_id) WHERE e.entity_type IN ({marks})",
            roles,
        )

    office_keys = set()
    for r in db.execute(
        "SELECT entity_id,address,postal_code,municipality,neighborhood FROM commercial_entity_office"
    ):
        office_keys.add(tuple(str(x or "").casefold() for x in r))
    return {
        "administrator_firms_or_desk_candidates": role_counts.get("administrator", 0),
        "administrator_individuals": role_counts.get("administrator_individual", 0),
        "administrators_including_individuals": role_counts.get("administrator", 0)
        + role_counts.get("administrator_individual", 0),
        "administrators_canonical_profiles": _count(
            db,
            "SELECT count(*) FROM commercial_entity WHERE canonical=1 AND entity_type='administrator'",
        ),
        "admins_with_any_contact": contacts(admin_roles),
        "rehabilitators": role_counts.get("rehabilitator", 0) + role_counts.get("auxiliary", 0),
        "rehabilitators_canonical_profiles": _count(
            db,
            "SELECT count(*) FROM commercial_entity WHERE canonical=1 AND entity_type='rehabilitator'",
        ),
        "rehabilitators_with_any_contact": contacts(rehab_roles),
        "office_observation_rows": _count(db, "SELECT count(*) FROM commercial_entity_office"),
        "unique_office_locations_by_entity": len(office_keys),
        "possible_duplicate_pairs": _count(
            db, "SELECT count(*) FROM commercial_identity_candidate"
        ),
        "ambiguous_references_pending": _count(
            db, "SELECT count(*) FROM commercial_reference_pending"
        ),
        "community_nif_h_canonical": _count(
            db, "SELECT count(*) FROM community WHERE nif LIKE 'H%'"
        ),
        "bdns_grants_canonical": _count(
            db, "SELECT count(DISTINCT id) FROM grant_event WHERE id LIKE 'bdns:%'"
        ),
        "professional_source_observation_links": _count(
            db, "SELECT count(*) FROM commercial_entity_source"
        ),
    }


def _baseline_catalog_summary(base_path: str | Path) -> dict[str, int]:
    """Apply the same consolidation rules to S61 on a private temporary copy."""
    handle, temp_path = tempfile.mkstemp(prefix="mri_s61_catalog_", suffix=".sqlite")
    os.close(handle)
    os.chmod(temp_path, 0o600)
    source = sqlite3.connect(f"file:{Path(base_path)}?mode=ro", uri=True)
    target = sqlite3.connect(temp_path)
    try:
        source.backup(target)
        target.execute("PRAGMA foreign_keys=ON")
        CatalogBuilder(target).build()
        target.commit()
        return _catalog_summary(target)
    finally:
        target.close()
        source.close()
        os.unlink(temp_path)


def _integrate_community_acquisition(db: sqlite3.Connection, path: Path) -> dict[str, Any]:
    db.executescript("""
      CREATE TABLE IF NOT EXISTS session62_community_reference (
        reference_id TEXT PRIMARY KEY, source_record_id TEXT NOT NULL UNIQUE,
        record_type TEXT NOT NULL, beneficiary_nif TEXT, beneficiary_name TEXT,
        address TEXT, municipality TEXT, program TEXT, administrative_state TEXT,
        source_url TEXT NOT NULL, reuse_scope TEXT, payload_json TEXT NOT NULL
      );
      CREATE TABLE IF NOT EXISTS session62_award_observation (
        observation_id TEXT PRIMARY KEY, source_record_id TEXT NOT NULL UNIQUE,
        beneficiary_nif TEXT, beneficiary_name TEXT, municipality TEXT, address TEXT,
        program TEXT NOT NULL, call_id TEXT, concession_id TEXT, application_case TEXT,
        amount_cents INTEGER, eligible_cost_cents INTEGER, dwellings INTEGER,
        awarded_on TEXT, administrative_state TEXT NOT NULL,
        payment_status TEXT, works_status TEXT, source_url TEXT NOT NULL,
        reuse_scope TEXT, payload_json TEXT NOT NULL
      );
    """)
    db.execute("DELETE FROM session62_award_observation")
    db.execute("DELETE FROM session62_community_reference")
    records: list[dict[str, Any]] = []
    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
        records = payload if isinstance(payload, list) else payload.get("records", [])
    for row in records:
        if not isinstance(row, dict) or not row.get("record_id"):
            continue
        record_id = str(row["record_id"])
        nif = row.get("beneficiary_nif") or row.get("nif")
        name = row.get("beneficiary_name") or row.get("beneficiary_source_text") or row.get("name")
        address = row.get("address_as_published") or row.get("address")
        url = str(row.get("source_url") or row.get("source_page_url") or "")
        typ = str(row.get("record_type") or "reference")
        db.execute(
            "INSERT OR IGNORE INTO session62_community_reference VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
            (
                "s62-community:" + record_id,
                record_id,
                typ,
                nif,
                name,
                address,
                row.get("municipality"),
                row.get("program"),
                row.get("administrative_state"),
                url,
                row.get("reuse_scope"),
                json.dumps(row, ensure_ascii=False, default=str),
            ),
        )
        if typ == "community_grant_observation":
            db.execute(
                """INSERT OR IGNORE INTO session62_award_observation VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    "s62-award:" + record_id,
                    record_id,
                    nif,
                    name,
                    row.get("municipality"),
                    address,
                    row.get("program") or "Unknown",
                    row.get("call_id"),
                    row.get("concession_id"),
                    row.get("application_case"),
                    row.get("amount_cents") or row.get("approved_subsidy_cents"),
                    row.get("eligible_cost_cents"),
                    row.get("dwellings"),
                    row.get("granted_on") or row.get("awarded_on"),
                    row.get("administrative_state") or "listed",
                    row.get("payment_status"),
                    row.get("works_status"),
                    url,
                    row.get("reuse_scope"),
                    json.dumps(row, ensure_ascii=False, default=str),
                ),
            )
    new_nifs = {
        str(r[0])
        for r in db.execute(
            "SELECT DISTINCT beneficiary_nif FROM session62_community_reference WHERE beneficiary_nif LIKE 'H%'"
        )
    }
    award_nifs = {
        str(r[0])
        for r in db.execute(
            "SELECT DISTINCT beneficiary_nif FROM session62_community_reference WHERE beneficiary_nif LIKE 'H%' AND record_type='community_grant_observation'"
        )
    }
    s61_nifs = {str(r[0]) for r in db.execute("SELECT nif FROM community WHERE nif LIKE 'H%'")}
    s61_nifs.update(
        str(r[0])
        for r in db.execute("SELECT nif FROM session61_community_reference WHERE nif LIKE 'H%'")
    )
    s62_new = new_nifs - s61_nifs
    s62_award_new = award_nifs - s61_nifs
    return {
        "community_reference_rows": _count(
            db, "SELECT count(*) FROM session62_community_reference"
        ),
        "award_rows": _count(db, "SELECT count(*) FROM session62_award_observation"),
        "new_errp_concessions": _count(
            db,
            "SELECT count(DISTINCT concession_id) FROM session62_award_observation WHERE concession_id IS NOT NULL AND program LIKE '%ERRP%'",
        ),
        "arrur_approved_award_rows": _count(
            db,
            "SELECT count(*) FROM session62_award_observation WHERE administrative_state LIKE 'beneficiary_list_approved%'",
        ),
        "excluded_application_references": _count(
            db,
            "SELECT count(*) FROM session62_community_reference WHERE record_type='excluded_application_reference'",
        ),
        "unique_h_nifs_in_award_rows": len(award_nifs),
        "new_unique_h_nifs_vs_s61": len(s62_new),
        "new_award_h_nifs_vs_s61": len(s62_award_new),
        "new_unique_h_nifs_without_name": _count(
            db,
            "SELECT count(DISTINCT beneficiary_nif) FROM session62_community_reference WHERE beneficiary_nif IN (%s) AND coalesce(beneficiary_name,'')=''"
            % (",".join("?" for _ in s62_new) or "NULL"),
            tuple(s62_new),
        ),
        "payment_confirmed_rows": _count(
            db,
            "SELECT count(*) FROM session62_award_observation WHERE lower(coalesce(payment_status,'')) LIKE '%confirm%' AND lower(payment_status) NOT LIKE '%not_confirmed%'",
        ),
        "works_completion_confirmed_rows": _count(
            db,
            "SELECT count(*) FROM session62_award_observation WHERE lower(coalesce(works_status,'')) LIKE '%confirm%' AND lower(works_status) NOT LIKE '%not_confirmed%'",
        ),
        "excluded_nifs_not_counted_as_awarded_communities": True,
    }


def _write_cumulative_coverage(db: sqlite3.Connection, out: Path) -> None:
    source = Path("reports/session_61/municipality_coverage_cumulative.csv")
    if source.exists():
        with source.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
    else:
        rows = []
    # Count located offices, not service territories.
    counts = {
        str(r[0]).casefold(): r[1]
        for r in db.execute("""SELECT municipality,count(DISTINCT entity_id)
       FROM commercial_entity_office WHERE municipality IS NOT NULL GROUP BY municipality""")
    }
    s62_search = set()
    metrics_path = Path("data/private/session_62/acquisition/admins/metrics.json")
    if metrics_path.exists():
        try:
            s62_search = {
                str(x).casefold()
                for x in json.loads(metrics_path.read_text(encoding="utf-8")).get(
                    "search_scope_municipalities", []
                )
            }
        except (OSError, json.JSONDecodeError):
            pass
    capital_metrics = Path("data/private/session_62/acquisition/admins_capital/metrics.json")
    if capital_metrics.exists():
        try:
            capital_json = json.loads(capital_metrics.read_text(encoding="utf-8"))
            s62_search.update(
                str(x).casefold() for x in capital_json.get("municipalities_with_new_records", [])
            )
        except (OSError, json.JSONDecodeError):
            pass
    for row in rows:
        row["s62_catalog_entities_with_office"] = str(
            counts.get(str(row.get("municipality", "")).casefold(), 0)
        )
        row["s62_search_status"] = (
            "municipality_search_batch_examined"
            if str(row.get("municipality", "")).casefold() in s62_search
            else "not_examined_in_S62"
        )
    _write_csv(
        out / "municipality_coverage_cumulative.csv",
        list(rows[0].keys()) if rows else ["municipality", "s62_catalog_entities_with_office"],
        rows,
    )
    neighborhoods_source = Path("reports/session_61/madrid_neighborhood_coverage.csv")
    if neighborhoods_source.exists():
        with neighborhoods_source.open(encoding="utf-8-sig", newline="") as handle:
            nrows = list(csv.DictReader(handle))
        searched_districts = set()
        search_log = Path("data/private/session_62/acquisition/admins_capital/search_log.csv")
        if search_log.exists():
            with search_log.open(encoding="utf-8-sig", newline="") as handle:
                for search in csv.DictReader(handle):
                    searched_districts.add(str(search.get("district_or_zone", "")).casefold())
        for row in nrows:
            row["s62_search_status"] = "no_new_barrier_specific_search_logged"
            row["s62_district_batch_examined"] = (
                "yes" if str(row.get("district", "")).casefold() in searched_districts else "no"
            )
        _write_csv(out / "madrid_neighborhood_coverage.csv", list(nrows[0].keys()), nrows)


def _territorial_summary(db: sqlite3.Connection) -> dict[str, Any]:
    per_municipality = [
        dict(r)
        for r in db.execute("""SELECT municipality,
       count(DISTINCT CASE WHEN entity_type='administrator' THEN entity_id END) administrator_firms_with_office,
       count(DISTINCT CASE WHEN entity_type='administrator_individual' THEN entity_id END) individual_professionals_with_office,
       count(DISTINCT CASE WHEN entity_type='rehabilitator' THEN entity_id END) rehabilitators_with_office
       FROM commercial_entity_office JOIN commercial_entity USING(entity_id)
       WHERE municipality IS NOT NULL GROUP BY municipality ORDER BY municipality""")
    ]
    district_batches = set()
    search_path = Path("data/private/session_62/acquisition/admins_capital/search_log.csv")
    if search_path.exists():
        with search_path.open(encoding="utf-8-sig", newline="") as handle:
            district_batches = {
                str(r.get("district_or_zone", "")).casefold()
                for r in csv.DictReader(handle)
                if r.get("district_or_zone")
            }
    return {
        "municipalities_with_any_professional_office_observation": len(per_municipality),
        "top_20_municipalities_by_office_entities": sorted(
            per_municipality,
            key=lambda row: row["administrator_firms_with_office"]
            + row["individual_professionals_with_office"]
            + row["rehabilitators_with_office"],
            reverse=True,
        )[:20],
        "office_coverage_definition": "Distinct entity IDs with at least one source-backed office/sede observation; not service territory and not proof of community management.",
        "cumulative_search_units": {
            "municipalities_in_S61_coverage_file": 179,
            "Madrid_neighborhoods_in_S61_coverage_file": 131,
            "new_dedicated_neighborhood_searches_in_S62": 0,
            "district_search_batches_in_S62": len(district_batches),
            "districts_in_S62_search_log": sorted(district_batches),
        },
        "municipality_rows": per_municipality,
    }


def _write_source_productivity(db: sqlite3.Connection, out: Path) -> None:
    rows = []
    s62_sources = (
        "s62_admins",
        "s62_admins_capital",
        "s62_rehabilitators",
        "s62_rehabilitators_additional",
    )
    first_s62_source: dict[str, str] = {}
    placeholders = ",".join("?" for _ in s62_sources)
    for entity_id, source_table in db.execute(
        f"""SELECT entity_id,source_table FROM commercial_entity_source
         WHERE source_table IN ({placeholders}) GROUP BY entity_id,source_table ORDER BY entity_id,source_table""",
        s62_sources,
    ):
        if not db.execute(
            "SELECT 1 FROM commercial_entity_source WHERE entity_id=? AND source_table NOT LIKE 's62_%' LIMIT 1",
            (entity_id,),
        ).fetchone():
            first_s62_source.setdefault(str(entity_id), str(source_table))
    new_by_first_source: dict[str, int] = {}
    for source in first_s62_source.values():
        new_by_first_source[source] = new_by_first_source.get(source, 0) + 1
    for (
        source,
        obs,
        ents,
        url,
    ) in db.execute("""SELECT s.source_table,count(*),count(DISTINCT s.entity_id),
         min(s.source_url) FROM commercial_entity_source s GROUP BY s.source_table ORDER BY count(DISTINCT s.entity_id) DESC,s.source_table"""):
        is_s62 = source in s62_sources
        net_new = new_by_first_source.get(source, 0) if is_s62 else ""
        source_new_ids = [
            entity_id for entity_id, first in first_s62_source.items() if first == source
        ]
        if is_s62 and source_new_ids:
            net_new_contacts = _count(
                db,
                f"""SELECT count(DISTINCT e.entity_id) FROM commercial_entity e
                JOIN commercial_entity_contact c USING(entity_id)
                WHERE e.entity_id IN ({",".join("?" for _ in source_new_ids)})""",
                tuple(source_new_ids),
            )
        else:
            net_new_contacts = 0 if is_s62 else ""
        rows.append(
            {
                "source": source,
                "records_linked": obs,
                "distinct_entity_ids_touched": ents,
                "net_new_unique_entities_S62": net_new,
                "net_new_with_any_contact_S62": net_new_contacts,
                "example_source_url": url,
                "interpretation": "Historical acquisition source; entity count can overlap other source rows.",
            }
        )
    community_rows = (
        _count(db, "SELECT count(*) FROM session62_community_reference")
        if db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='session62_community_reference'"
        ).fetchone()
        else 0
    )
    if community_rows:
        rows.append(
            {
                "source": "S62 ERRP/SNPSAP + BOCM ARRUR community acquisition",
                "records_linked": community_rows,
                "distinct_entity_ids_touched": _count(
                    db,
                    "SELECT count(DISTINCT beneficiary_nif) FROM session62_community_reference WHERE beneficiary_nif LIKE 'H%'",
                ),
                "example_source_url": db.execute(
                    "SELECT min(source_url) FROM session62_community_reference"
                ).fetchone()[0],
                "interpretation": "Source observation rows include grants and excluded applications; unique NIF H count includes awarded and excluded references, not all are beneficiaries.",
            }
        )
    _write_csv(
        out / "source_productivity.csv",
        [
            "source",
            "records_linked",
            "distinct_entity_ids_touched",
            "net_new_unique_entities_S62",
            "net_new_with_any_contact_S62",
            "example_source_url",
            "interpretation",
        ],
        rows,
    )


def _write_manual_backlog(out: Path) -> None:
    path = Path("reports/session_61/manual_source_backlog.csv")
    if path.exists():
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        _write_csv(
            out / "manual_source_backlog.csv", list(rows[0].keys()) if rows else ["source"], rows
        )
    else:
        _write_csv(out / "manual_source_backlog.csv", ["source", "url", "block", "next_action"], [])


def _write_source_access_register(acquisition: Path, out: Path) -> None:
    sources: list[dict[str, Any]] = []
    for path in (
        Path("reports/session_61/source_access_register.json"),
        *acquisition.glob("*/source_access.json"),
    ):
        if not path.exists():
            continue
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        entries = (
            payload.get("sources", payload.get("items", [])) if isinstance(payload, dict) else []
        )
        if isinstance(entries, list):
            for entry in entries:
                if isinstance(entry, dict):
                    sources.append({**entry, "register_origin": str(path)})
        if isinstance(payload, dict) and isinstance(payload.get("blocked_or_limited"), list):
            for entry in payload["blocked_or_limited"]:
                if isinstance(entry, dict):
                    sources.append({**entry, "register_origin": str(path)})
    # Keep manual actions deduplicated by exact name/URL, retaining the newest
    # recorded detail as a single inspectable record.
    unique: dict[tuple[str, str], dict[str, Any]] = {}
    for item in sources:
        key = (
            str(item.get("name") or item.get("source") or "").casefold(),
            str(item.get("url") or item.get("source_url") or ""),
        )
        unique[key] = item
    (out / "source_access_register.json").write_text(
        json.dumps(
            {"checked_on": "2026-12-02", "sources": list(unique.values())},
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
