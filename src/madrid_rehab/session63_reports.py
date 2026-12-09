"""Reproducible private S63 growth and acquisition reports."""

from __future__ import annotations

import csv
import json
import sqlite3
from collections import defaultdict
from pathlib import Path
from typing import Any


def _write(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _one(db: sqlite3.Connection, query: str, args: tuple[Any, ...] = ()) -> int:
    return int(db.execute(query, args).fetchone()[0])


def _professional_metrics(db: sqlite3.Connection) -> dict[str, Any]:
    roles = {
        "administrator": ("administrator", "administrator_individual"),
        "rehabilitator": ("rehabilitator", "auxiliary"),
    }
    result: dict[str, Any] = {}
    for label, kinds in roles.items():
        marks = ",".join("?" for _ in kinds)
        contacts = {}
        for channel in ("phone", "email", "website"):
            contacts[channel] = _one(
                db,
                f"""SELECT count(DISTINCT e.entity_id) FROM commercial_entity e
                    JOIN commercial_entity_contact c USING(entity_id)
                    WHERE e.entity_type IN ({marks}) AND c.contact_type=?""",
                (*kinds, channel),
            )
        offices = _one(
            db,
            f"SELECT count(*) FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id) WHERE e.entity_type IN ({marks})",
            kinds,
        )
        result[label] = {
            "identified_entities": _one(
                db, f"SELECT count(*) FROM commercial_entity WHERE entity_type IN ({marks})", kinds
            ),
            "canonical_entities": _one(
                db,
                f"SELECT count(*) FROM commercial_entity WHERE canonical=1 AND entity_type IN ({marks})",
                kinds,
            ),
            "organizations_or_desks": _one(
                db,
                "SELECT count(*) FROM commercial_entity WHERE entity_type='administrator'"
                if label == "administrator"
                else "SELECT count(*) FROM commercial_entity WHERE entity_type IN ('rehabilitator','auxiliary')",
            ),
            "individual_professionals": _one(
                db,
                "SELECT count(*) FROM commercial_entity WHERE entity_type='administrator_individual'",
            )
            if label == "administrator"
            else 0,
            "with_phone": contacts["phone"],
            "with_email": contacts["email"],
            "with_website": contacts["website"],
            "with_any_contact": _one(
                db,
                f"SELECT count(DISTINCT e.entity_id) FROM commercial_entity e JOIN commercial_entity_contact c USING(entity_id) WHERE e.entity_type IN ({marks})",
                kinds,
            ),
            "without_contact": _one(
                db,
                f"SELECT count(*) FROM commercial_entity e WHERE e.entity_type IN ({marks}) AND NOT EXISTS(SELECT 1 FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id)",
                kinds,
            ),
            "office_observation_rows": offices,
            "municipalities_with_office": _one(
                db,
                f"SELECT count(DISTINCT o.municipality) FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id) WHERE e.entity_type IN ({marks}) AND o.municipality IS NOT NULL",
                kinds,
            ),
        }
    return result


def _source_records(acquisition_root: Path) -> list[dict[str, Any]]:
    rows = []
    for path in sorted(acquisition_root.glob("*/metrics.json")):
        try:
            metrics = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        rows.append({"batch": path.parent.name, "metrics_path": str(path), **metrics})
    return rows


def _source_access(acquisition_root: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    source_files = sorted(acquisition_root.glob("*/source_access.json")) + sorted(
        acquisition_root.glob("*/source_register.json")
    )
    for path in source_files:
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        items = (
            payload.get("sources", payload.get("items", []))
            if isinstance(payload, dict)
            else payload
        )
        if isinstance(items, list):
            for item in items:
                if isinstance(item, dict):
                    rows.append({"batch": path.parent.name, **item})
    rows.append(
        {
            "batch": "source_discovery",
            "name": "Soicar Madrid property-administrator directory",
            "url": "https://soicar.com/administradores-de-fincas-c425/comunidad-de-madrid-r33/",
            "category": "third_party_business_directory",
            "volume_claim": "417 Madrid-region listings (source search-index result; not independently enumerated)",
            "fields_observed": "Business name, location, website; directory describes contacts, hours and ratings",
            "status": "blocked_for_direct_reader_by_robots; no alternate access attempted",
            "reuse": "Bulk extraction/reuse terms not established",
            "manual_action": "Review terms and request an authorized CSV/API/export or permission before acquisition",
            "priority": "high if an authorized structured export is available",
        }
    )
    rows.append(
        {
            "batch": "source_discovery",
            "name": "Cylex Alcalá administrator listings",
            "url": "https://www.cylex.es/alcala-de-henares/administradores-de-fincas.html",
            "category": "third_party_business_directory",
            "volume_claim": "Search result indicated 55 listings; not independently validated",
            "status": "candidate source; reuse/automation terms not verified",
            "manual_action": "Check current directory terms or request permission; no mass extraction performed",
            "priority": "medium pending terms review",
        }
    )
    rows.extend(
        [
            {
                "batch": "source_discovery",
                "name": "ADMIFIN 2026 business directory / guide",
                "url": "https://www.admifin.es/guia_2026/ADMIFIN_2026_completo.pdf",
                "category": "sector_business_directory_pdf",
                "coverage": "Madrid listings and broader Spanish service-provider directory; exact administrator-only coverage not measured",
                "volume_claim": "ADMIFIN search result showed pages 631–660 of 25,902 broad-category listings; this is not an administrator count",
                "fields_observed": "Business names, categories, addresses, phones, emails and websites on selected PDF pages",
                "status": "public PDF inspected; no bulk extraction performed",
                "reuse": "No explicit open-data or bulk reuse licence confirmed",
                "manual_action": "Request an authorized CSV/API/export or written permission for internal acquisition; request administrator-only category and Madrid scope",
                "priority": "very high if permitted: potentially large, contact-rich sector directory",
            },
            {
                "batch": "source_discovery",
                "name": "Ayuntamiento de Madrid Oficina Verde partner network",
                "url": "https://www.madrid.es/portales/munimadrid/es/Inicio/Vivienda-urbanismo-y-obras/Vivienda/Oficina-verde/Entidades-colaboradoras/",
                "category": "official_partner_network",
                "coverage": "33 associations and professional colleges, said to represent more than 10,700 companies; member companies are not enumerated",
                "volume_claim": "10,700 represented companies is a network-level statement, not an available company dataset",
                "fields_observed": "Partner organizations only; no member-company roster located",
                "status": "no company-level records available to import",
                "reuse": "Official public information; no individual-company data in source",
                "manual_action": "Request an authorized member directory/export from the network or its associations",
                "priority": "high for a user-led access request, especially rehabilitators",
            },
            {
                "batch": "source_discovery",
                "name": "ReTra / Rehabilitación y Tratamientos SL",
                "url": "https://retra.es/aviso-legal/",
                "category": "first_party_rehabilitator_website",
                "status": "not incorporated; terms expressly restrict copying/recording without prior written authorization",
                "reuse": "Authorization required before recording the site's business content",
                "manual_action": "Request written authorization before adding the firm's profile from its site",
                "priority": "low-volume, high-quality single firm",
            },
        ]
    )
    return rows


def build_session63_reports(
    base_path: str | Path,
    master_path: str | Path,
    outdir: str | Path,
    acquisition_root: str | Path,
    s62_report_path: str | Path = "reports/session_62",
) -> dict[str, Any]:
    out, acquisition, s62_reports = Path(outdir), Path(acquisition_root), Path(s62_report_path)
    out.mkdir(parents=True, exist_ok=True)
    base = sqlite3.connect(f"file:{Path(base_path)}?mode=ro", uri=True)
    db = sqlite3.connect(master_path)
    db.row_factory = sqlite3.Row
    before_ids = {str(r[0]) for r in base.execute("SELECT entity_id FROM commercial_entity")}
    after_ids = {str(r[0]) for r in db.execute("SELECT entity_id FROM commercial_entity")}
    before_roles, after_roles = _professional_metrics(base), _professional_metrics(db)
    new_professionals = [
        dict(r)
        for r in db.execute("""SELECT e.*,s.source_table,s.source_record_id,s.source_url,s.checked_on,
        s.evidence_level AS source_evidence,s.admission_status,s.reuse_scope,
        group_concat(DISTINCT c.contact_type || ': ' || c.contact_value) AS contacts
        FROM commercial_entity_source s JOIN commercial_entity e USING(entity_id)
        LEFT JOIN commercial_entity_contact c ON c.entity_id=e.entity_id AND c.source_link_id=s.source_link_id
        WHERE s.source_table LIKE 's63_%' GROUP BY e.entity_id,s.source_table,s.source_record_id
        ORDER BY e.entity_type,e.display_name,s.source_table""")
    ]
    newly_added_ids = after_ids - before_ids
    admin_rows = [
        r
        for r in new_professionals
        if r["entity_type"] in {"administrator", "administrator_individual"}
        and r["entity_id"] in newly_added_ids
    ]
    rehab_rows = [
        r
        for r in new_professionals
        if r["entity_type"] in {"rehabilitator", "auxiliary"} and r["entity_id"] in newly_added_ids
    ]
    fields = [
        "entity_id",
        "entity_type",
        "display_name",
        "legal_name",
        "tax_id",
        "evidence_level",
        "canonical",
        "identity_basis",
        "office_municipality",
        "source_table",
        "source_record_id",
        "source_url",
        "checked_on",
        "source_evidence",
        "admission_status",
        "phone",
        "email",
        "website",
        "contacts",
        "reuse_scope",
    ]
    _write(out / "new_administrators.csv", fields, admin_rows)
    _write(out / "new_rehabilitators.csv", fields, rehab_rows)
    all_new_community = [
        dict(r)
        for r in db.execute(
            "SELECT * FROM session63_grant_source_observation ORDER BY record_type,beneficiary_nif"
        )
    ]
    community_refs = [
        {
            "source_observation_id": r["reference_id"],
            "record_type": (
                "community_excluded_application_reference_with_verified_h_nif"
                if r["nif_h"] and "excluded" in str(r["administrative_state"]).casefold()
                else "community_award_reference_with_verified_h_nif"
                if r["nif_h"]
                else "other_cif_beneficiary_reference"
                if "other_tax_id" in json.loads(r["raw_json"])
                else "invalid_published_h_nif_reference"
                if r["identity_status"] == "invalid_published_h_nif"
                else "residential_building_award_reference_no_community_identity"
                if r["identity_status"]
                == "residential_building_award_reference_no_community_identity"
                else "community_reference_no_nif"
            ),
            "beneficiary_nif": r["nif_h"],
            "beneficiary_name": r["name_as_published"],
            "municipality": r["municipality"],
            "address": r["address_as_published"],
            "application_case": r["program"],
            "amount_cents": round(r["amount_eur"] * 100) if r["amount_eur"] is not None else None,
            "administrative_state": r["administrative_state"],
            "existing_grant_id": None,
            "source_url": r["source_url"],
            "identity_status": r["identity_status"],
            "reuse_scope": r["reuse_scope"],
            "raw_json": r["raw_json"],
        }
        for r in db.execute(
            "SELECT * FROM session63_community_reference ORDER BY municipality,address_as_published"
        )
    ]
    all_new_community.extend(community_refs)
    _write(
        out / "new_communities.csv",
        [
            "source_observation_id",
            "record_type",
            "beneficiary_nif",
            "beneficiary_name",
            "municipality",
            "address",
            "application_case",
            "administrative_state",
            "existing_grant_id",
            "source_url",
            "identity_status",
            "reuse_scope",
            "raw_json",
        ],
        all_new_community,
    )
    _write(
        out / "new_grants.csv",
        [
            "source_observation_id",
            "record_type",
            "beneficiary_nif",
            "beneficiary_name",
            "municipality",
            "address",
            "application_case",
            "amount_cents",
            "administrative_state",
            "existing_grant_id",
            "source_url",
            "reuse_scope",
            "raw_json",
        ],
        all_new_community,
    )

    batch_metrics = _source_records(acquisition)
    batch_log = []
    for batch in batch_metrics:
        batch_log.append(
            {
                "batch": batch["batch"],
                "status": "completed_metrics_present",
                "metrics_path": batch["metrics_path"],
                "summary": json.dumps(batch, ensure_ascii=False, default=str),
            }
        )
    _write(out / "agent_batch_log.csv", ["batch", "status", "metrics_path", "summary"], batch_log)
    access_rows = _source_access(acquisition)
    _write(
        out / "source_discovery_register.csv",
        [
            "batch",
            "name",
            "url",
            "category",
            "coverage",
            "volume_claim",
            "fields",
            "fields_observed",
            "status",
            "access",
            "reuse",
            "manual_action",
            "priority",
            "records",
            "new_records",
            "limitations",
        ],
        access_rows,
    )
    (out / "source_access_register.json").write_text(
        json.dumps(
            {"checked_on": "2026-12-02", "sources": access_rows}, ensure_ascii=False, indent=2
        ),
        encoding="utf-8",
    )

    source_rows = []
    source_keys = {
        str(r[0])
        for r in db.execute(
            "SELECT DISTINCT source_table FROM commercial_entity_source WHERE source_table LIKE 's63_%'"
        )
    }
    source_keys.update(
        str(r[0])
        for r in db.execute(
            "SELECT DISTINCT source_table FROM commercial_reference_pending WHERE source_table LIKE 's63_%'"
        )
    )
    source_keys = sorted(source_keys)
    for source in source_keys:
        linked = _one(
            db, "SELECT count(*) FROM commercial_entity_source WHERE source_table=?", (source,)
        )
        ids = {
            str(r[0])
            for r in db.execute(
                "SELECT DISTINCT entity_id FROM commercial_entity_source WHERE source_table=?",
                (source,),
            )
        }
        pending = _one(
            db, "SELECT count(*) FROM commercial_reference_pending WHERE source_table=?", (source,)
        )
        new_ids = ids & newly_added_ids
        contact_ids = sum(
            1
            for entity_id in new_ids
            if db.execute(
                "SELECT 1 FROM commercial_entity_contact WHERE entity_id=? LIMIT 1", (entity_id,)
            ).fetchone()
        )
        source_rows.append(
            {
                "source": source,
                "records_linked": linked + pending,
                "distinct_entity_ids_touched": len(ids),
                "new_identity_ids": len(new_ids),
                "new_identity_ids_with_any_contact": contact_ids,
                "existing_ids_enriched": len(ids - newly_added_ids),
                "pending_D_references": pending,
            }
        )
    source_rows.sort(
        key=lambda row: (
            -int(row["new_identity_ids"]),
            -int(row["new_identity_ids_with_any_contact"]),
            row["source"],
        )
    )
    _write(
        out / "source_productivity.csv",
        [
            "source",
            "records_linked",
            "distinct_entity_ids_touched",
            "new_identity_ids",
            "new_identity_ids_with_any_contact",
            "existing_ids_enriched",
            "pending_D_references",
        ],
        source_rows,
    )

    candidate_rows = [
        dict(r)
        for r in db.execute("""SELECT c.candidate_id,c.entity_id_left,c.entity_id_right,c.basis,c.status,c.evidence_json,
        l.display_name AS left_name,l.entity_type AS left_type,r.display_name AS right_name,r.entity_type AS right_type
        FROM commercial_identity_candidate c JOIN commercial_entity l ON l.entity_id=c.entity_id_left
        JOIN commercial_entity r ON r.entity_id=c.entity_id_right ORDER BY l.entity_type,l.display_name""")
    ]
    _write(
        out / "identity_candidate_reviews.csv",
        [
            "candidate_id",
            "entity_id_left",
            "entity_id_right",
            "basis",
            "status",
            "left_name",
            "left_type",
            "right_name",
            "right_type",
            "evidence_json",
        ],
        candidate_rows,
    )

    territory = _territorial_coverage(db, s62_reports, out)
    access_path = s62_reports / "manual_source_backlog.csv"
    backlog = []
    if access_path.exists():
        with access_path.open(encoding="utf-8-sig", newline="") as handle:
            backlog = list(csv.DictReader(handle))
    backlog.extend(
        {
            "source": str(row.get("name") or row.get("source")),
            "url": str(row.get("url") or ""),
            "block": str(row.get("status") or row.get("reuse") or "terms pending"),
            "next_action": str(
                row.get("manual_action") or "Review access and reuse terms before acquisition"
            ),
        }
        for row in access_rows
        if row.get("batch") == "source_discovery"
    )
    _write(out / "manual_source_backlog.csv", ["source", "url", "block", "next_action"], backlog)

    # Concrete next lots are generated from currently unexamined municipal
    # entries plus known high-volume access requests; status is a research queue,
    # never a claim that those places lack professionals.
    queue_rows: list[dict[str, Any]] = []
    priority_municipalities = {
        "Rivas-Vaciamadrid": 1,
        "Arganda del Rey": 2,
        "Aranjuez": 3,
        "Collado Villalba": 4,
        "Colmenar Viejo": 5,
        "Navalcarnero": 6,
        "San Lorenzo de El Escorial": 7,
        "Guadarrama": 8,
        "Paracuellos de Jarama": 9,
        "Mejorada del Campo": 10,
    }
    with (out / "municipality_coverage.csv").open(encoding="utf-8-sig", newline="") as handle:
        municipal_queue = list(csv.DictReader(handle))
    for row in municipal_queue:
        municipality = str(row.get("municipality") or "")
        status = str(row.get("s63_search_status") or "")
        if status == "no_exact_municipality_in_s63_logs":
            queue_rows.append(
                {
                    "priority": priority_municipalities.get(municipality, 50),
                    "territory": municipality,
                    "territory_type": "municipality",
                    "status_at_s63": status,
                    "next_lot": "first-party administrator web search + municipal/sector directory review; record office separately from service",
                    "reason": "No exact municipality name was found in S63 search logs; grouped searches may exist and absence of records is not absence of firms",
                }
            )
    with (out / "madrid_neighborhood_coverage.csv").open(
        encoding="utf-8-sig", newline=""
    ) as handle:
        neighborhood_queue = list(csv.DictReader(handle))
    for row in neighborhood_queue:
        if row.get("s63_dedicated_neighborhood_search") == "no_exact_neighborhood_target_logged":
            queue_rows.append(
                {
                    "priority": 30,
                    "territory": row.get("neighborhood"),
                    "territory_type": "Madrid neighborhood",
                    "status_at_s63": "no_exact_neighborhood_target_logged",
                    "next_lot": "first-party administrator search with neighborhood and postal-code variants; separate office from service evidence",
                    "reason": "No exact neighborhood target logged in S63; grouped/district searches do not establish neighborhood coverage",
                }
            )
    for source in (
        "ADMIFIN 2026",
        "Oficina Verde partner network",
        "CAF Madrid",
        "PresidenteDeLaComunidad",
        "Brekiadata",
    ):
        queue_rows.append(
            {
                "priority": 1
                if source in {"ADMIFIN 2026", "Oficina Verde partner network"}
                else 20,
                "territory": "Comunidad de Madrid",
                "territory_type": "source_access",
                "status_at_s62": "manual_access_or_reuse_review",
                "next_lot": source,
                "reason": "Potential high-volume source; request export/license/authorization before bulk acquisition",
            }
        )
    queue_rows.sort(key=lambda row: (row["priority"], row["territory"]))
    _write(
        out / "next_acquisition_queue.csv",
        ["priority", "territory", "territory_type", "status_at_s63", "next_lot", "reason"],
        queue_rows,
    )

    community_h_before = _one(base, "SELECT count(*) FROM community WHERE nif LIKE 'H%'")
    community_h_after = _one(db, "SELECT count(*) FROM community WHERE nif LIKE 'H%'")
    bdns_before = _one(base, "SELECT count(DISTINCT id) FROM grant_event WHERE id LIKE 'bdns:%'")
    bdns_after = _one(db, "SELECT count(DISTINCT id) FROM grant_event WHERE id LIKE 'bdns:%'")
    new_admin_ids = {r["entity_id"] for r in admin_rows}
    new_rehab_ids = {r["entity_id"] for r in rehab_rows}
    candidate_entity_ids = {
        str(row[0])
        for row in db.execute(
            "SELECT entity_id_left FROM commercial_identity_candidate UNION SELECT entity_id_right FROM commercial_identity_candidate"
        )
    }
    possible_duplicate_new_ids = new_admin_ids & candidate_entity_ids
    new_admin_contact_ids = {
        entity_id
        for entity_id in new_admin_ids
        if db.execute(
            "SELECT 1 FROM commercial_entity_contact WHERE entity_id=? LIMIT 1", (entity_id,)
        ).fetchone()
    }
    current_metrics = {
        "checked_on": "2026-12-02",
        "base_s62": str(base_path),
        "master_s63": str(master_path),
        "s62_catalog": before_roles,
        "s63_catalog": after_roles,
        "s63_new_professional_entity_ids": len(newly_added_ids),
        "s63_new_administrator_entity_ids_added": len(new_admin_ids),
        "s63_new_administrator_entities": len(new_admin_ids - possible_duplicate_new_ids),
        "s63_new_administrator_possible_duplicate_ids": len(possible_duplicate_new_ids),
        "s63_new_administrator_ids_with_any_contact": len(new_admin_contact_ids),
        "s63_new_unambiguous_administrator_ids_with_any_contact": len(
            new_admin_contact_ids - possible_duplicate_new_ids
        ),
        "s63_new_administrator_ids_without_contact": len(new_admin_ids - new_admin_contact_ids),
        "s63_new_rehabilitator_entities": len(new_rehab_ids),
        "s63_source_observation_rows": _one(
            db, "SELECT count(*) FROM commercial_entity_source WHERE source_table LIKE 's63_%'"
        ),
        "borme_lifecycle_observations": {
            "total": _one(db, "SELECT count(*) FROM session63_lifecycle_observation"),
            "linked_to_catalog_entity": _one(
                db,
                "SELECT count(*) FROM session63_lifecycle_observation WHERE entity_id IS NOT NULL",
            ),
            "official_extinction_or_dissolution_mentions": _one(
                db,
                "SELECT count(*) FROM session63_lifecycle_observation WHERE lower(lifecycle_status || ' ' || summary) LIKE '%extinguish%' OR lower(lifecycle_status || ' ' || summary) LIKE '%extinction%' OR lower(lifecycle_status || ' ' || summary) LIKE '%dissolution%'",
            ),
        },
        "s63_community_reference_rows_without_nif": _one(
            db,
            "SELECT count(*) FROM session63_community_reference WHERE lower(identity_status) LIKE '%no_nif%'",
        ),
        "s63_new_canonical_h_community_entities": max(0, community_h_after - community_h_before),
        "s63_new_h_community_award_beneficiaries": _one(
            db,
            "SELECT count(*) FROM session63_community_reference WHERE identity_status='verified_h_community_beneficiary_reference' AND (lower(administrative_state) LIKE '%award%' OR lower(administrative_state) LIKE '%approved%' OR lower(administrative_state) LIKE '%concession%') AND lower(administrative_state) NOT LIKE '%excluded%'",
        ),
        "s63_new_h_community_excluded_applicants": _one(
            db,
            "SELECT count(*) FROM session63_community_reference WHERE identity_status='verified_h_community_beneficiary_reference' AND administrative_state LIKE 'excluded%'",
        ),
        "s63_community_reference_rows_with_verified_h_nif": _one(
            db,
            "SELECT count(*) FROM session63_community_reference WHERE identity_status='verified_h_community_beneficiary_reference'",
        ),
        "aranjuez_arru": {
            "approved_award_references": _one(
                db,
                "SELECT count(*) FROM session63_community_reference WHERE source_record_id LIKE 'aranjuez_las_aves_2019_%' AND administrative_state LIKE 'approved%'",
            ),
            "valid_h_nif_award_references": _one(
                db,
                "SELECT count(*) FROM session63_community_reference WHERE source_record_id LIKE 'aranjuez_las_aves_2019_%' AND identity_status='verified_h_community_beneficiary_reference' AND administrative_state LIKE 'approved%'",
            ),
            "excluded_application_references": _one(
                db,
                "SELECT count(*) FROM session63_community_reference WHERE source_record_id LIKE 'aranjuez_las_aves_2019_excluded_%'",
            ),
            "invalid_published_h_nif_references": _one(
                db,
                "SELECT count(*) FROM session63_community_reference WHERE identity_status='invalid_published_h_nif'",
            ),
            "other_e_cif_beneficiary_references": _one(
                db,
                "SELECT count(*) FROM session63_community_reference WHERE source_record_id LIKE 'aranjuez_las_aves_2019_%' AND json_extract(raw_json,'$.other_tax_id') IS NOT NULL",
            ),
            "dwellings_as_published": sum(
                int(json.loads(r[0]).get("raw_record", {}).get("dwellings", 0))
                for r in db.execute(
                    "SELECT raw_json FROM session63_community_reference WHERE source_record_id LIKE 'aranjuez_las_aves_2019_%' AND administrative_state LIKE 'approved%'"
                )
            ),
            "source_stated_award_total_eur": 2013482.13,
            "transcribed_award_rows_total_eur": round(
                float(
                    db.execute(
                        "SELECT coalesce(sum(amount_eur),0) FROM session63_community_reference WHERE source_record_id LIKE 'aranjuez_las_aves_2019_%' AND administrative_state LIKE 'approved%'"
                    ).fetchone()[0]
                ),
                2,
            ),
            "published_row_sum_difference_eur": 0.04,
            "payment_or_completion_confirmed": 0,
            "source_url": "https://www.comunidad.madrid/sites/default/files/doc/vivienda/arrur_aranjuez_orden_concesion_bocm-20230124-12.pdf",
        },
        "getafe_2012_award_reference_rows": _one(
            db,
            "SELECT count(*) FROM session63_community_reference WHERE source_record_id LIKE 'getafe_2012_%'",
        ),
        "getafe_2012_amount_eur_as_published": float(
            db.execute(
                "SELECT coalesce(sum(amount_eur),0) FROM session63_community_reference WHERE source_record_id LIKE 'getafe_2012_%'"
            ).fetchone()[0]
        ),
        "mostoles_arru_building_award_reference_rows": _one(
            db,
            "SELECT count(*) FROM session63_community_reference WHERE identity_status='residential_building_award_reference_no_community_identity'",
        ),
        "mostoles_arru_award_amount_eur_as_published": float(
            db.execute(
                "SELECT coalesce(sum(amount_eur),0) FROM session63_community_reference WHERE identity_status='residential_building_award_reference_no_community_identity'"
            ).fetchone()[0]
        ),
        "mostoles_arru_dwelling_count_as_published": sum(
            int(
                json.loads(r[0]).get("dwellings")
                or json.loads(r[0]).get("raw_record", {}).get("dwellings", 0)
            )
            for r in db.execute(
                "SELECT raw_json FROM session63_community_reference WHERE identity_status='residential_building_award_reference_no_community_identity'"
            )
        ),
        "s63_pending_reference_rows": _one(
            db, "SELECT count(*) FROM commercial_reference_pending WHERE source_table LIKE 's63_%'"
        ),
        "possible_duplicate_pairs_unresolved": _one(
            db, "SELECT count(*) FROM commercial_identity_candidate"
        ),
        "community_nif_h_canonical_before": community_h_before,
        "community_nif_h_canonical_after": community_h_after,
        "bdns_grants_canonical_before": bdns_before,
        "bdns_grants_canonical_after": bdns_after,
        "official_community_source_reconciliation": {
            "fuenlabrada_source_observations": _one(
                db, "SELECT count(*) FROM session63_grant_source_observation"
            ),
            "leganes_address_based_references_without_nif": _one(
                db,
                "SELECT count(*) FROM session63_community_reference WHERE lower(identity_status) LIKE '%no_nif%'",
            ),
            "other_cif_beneficiary_references": _one(
                db,
                "SELECT count(*) FROM session63_community_reference WHERE identity_status='other_cif_beneficiary_reference'",
            ),
            "award_rows_matching_existing_grants": sum(
                1
                for r in all_new_community
                if r["record_type"] == "community_grant_observation" and r["existing_grant_id"]
            ),
            "new_canonical_awards": sum(
                1
                for r in all_new_community
                if r["record_type"] == "community_grant_observation" and not r["existing_grant_id"]
            ),
            "excluded_application_references": sum(
                1
                for r in all_new_community
                if r["record_type"] == "community_application_reference"
            ),
            "new_community_h_nifs": len(
                {
                    r["beneficiary_nif"]
                    for r in all_new_community
                    if r.get("beneficiary_nif")
                    and not base.execute(
                        """SELECT 1 FROM community WHERE nif=?
                UNION SELECT 1 FROM session62_community_reference WHERE beneficiary_nif=? LIMIT 1""",
                        (r["beneficiary_nif"], r["beneficiary_nif"]),
                    ).fetchone()
                }
            ),
            "payments_or_work_completion_confirmed": 0,
        },
        "municipalities_with_office_observation": territory[
            "municipalities_with_office_observation"
        ],
        "search_coverage": territory["search_coverage"],
        "caveat": "Source-distinct catalog IDs are not a certified census; offices are not service areas; declared service is not community management; possible duplicate candidates are not auto-merged.",
    }
    (out / "before_after_metrics.json").write_text(
        json.dumps(current_metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    db.close()
    base.close()
    return current_metrics


def _territorial_coverage(db: sqlite3.Connection, s62_reports: Path, out: Path) -> dict[str, Any]:
    base_rows = []
    municipal_file = s62_reports / "municipality_coverage_cumulative.csv"
    if municipal_file.exists():
        with municipal_file.open(encoding="utf-8-sig", newline="") as handle:
            base_rows = list(csv.DictReader(handle))
    import unicodedata

    def norm_area(value: Any) -> str:
        raw = unicodedata.normalize("NFKD", str(value or ""))
        return " ".join("".join(c for c in raw if not unicodedata.combining(c)).casefold().split())

    neighborhood_rows = []
    neighborhood_file = s62_reports / "madrid_neighborhood_coverage.csv"
    if neighborhood_file.exists():
        with neighborhood_file.open(encoding="utf-8-sig", newline="") as handle:
            neighborhood_rows = list(csv.DictReader(handle))
    official_neighborhoods = {norm_area(row.get("neighborhood")): row for row in neighborhood_rows}
    municipal_names = {norm_area(row.get("municipality")): row for row in base_rows}
    acquisition_root = Path("data/private/session_63/acquisition")
    targeted_neighborhoods: set[str] = set()
    for metric_path in acquisition_root.glob("*/metrics.json"):
        try:
            metric = json.loads(metric_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        scope = metric.get("scope") if isinstance(metric.get("scope"), dict) else {}
        candidates: list[Any] = []
        for key in (
            "barrios_or_subareas_actually_targeted",
            "targeted_neighborhoods",
            "neighborhoods",
            "neighborhood_search_scope",
            "territories",
        ):
            value = scope.get(key, [])
            candidates.extend(value if isinstance(value, list) else [value])
        for key in ("territories_queried", "territories_examined", "neighborhoods_examined"):
            value = metric.get(key, [])
            candidates.extend(value if isinstance(value, list) else [value])
        for candidate in candidates:
            key = norm_area(candidate)
            if key in official_neighborhoods:
                targeted_neighborhoods.add(key)

    municipal_search_rows: dict[str, int] = defaultdict(int)
    logged_neighborhood_rows: dict[str, int] = defaultdict(int)
    total_search_rows = 0
    acquisition_logs = list(acquisition_root.glob("*/search_log.csv"))
    for log in acquisition_logs:
        try:
            with log.open(encoding="utf-8-sig", newline="") as handle:
                rows = list(csv.DictReader(handle))
        except OSError:
            continue
        for log_row in rows:
            total_search_rows += 1
            territories = [
                log_row.get(key)
                for key in ("municipality", "territory", "location", "area", "territory_name")
                if log_row.get(key)
            ]
            for territory in territories:
                normalized = norm_area(territory)
                if normalized in municipal_names:
                    municipal_search_rows[normalized] += 1
                    continue
                tail = normalized.rsplit(" - ", 1)[-1]
                if tail in official_neighborhoods:
                    logged_neighborhood_rows[tail] += 1
    office_counts: dict[str, dict[str, int]] = defaultdict(
        lambda: {"administrators": 0, "rehabilitators": 0, "individuals": 0}
    )
    for row in db.execute("""SELECT DISTINCT e.entity_id,e.entity_type,o.municipality FROM commercial_entity e
        JOIN commercial_entity_office o USING(entity_id) WHERE o.municipality IS NOT NULL"""):
        key = str(row[2]).casefold()
        field = (
            "individuals"
            if row[1] == "administrator_individual"
            else "administrators"
            if row[1] == "administrator"
            else "rehabilitators"
        )
        office_counts[key][field] += 1
    for row in base_rows:
        observed = office_counts.get(str(row.get("municipality", "")).casefold(), {})
        row["s63_administrator_entities_with_office"] = observed.get("administrators", 0)
        row["s63_individuals_with_office"] = observed.get("individuals", 0)
        row["s63_rehabilitators_with_office"] = observed.get("rehabilitators", 0)
        row["s63_search_log_rows_exact_municipality"] = municipal_search_rows.get(
            norm_area(row.get("municipality")), 0
        )
        row["s63_search_status"] = (
            "exact_municipality_in_search_log"
            if row["s63_search_log_rows_exact_municipality"]
            else "no_exact_municipality_in_s63_logs"
        )
    _write(
        out / "municipality_coverage.csv",
        list(base_rows[0].keys()) if base_rows else ["municipality"],
        base_rows,
    )

    # Agents often record grouped query areas in metrics rather than one row per
    # neighborhood. Match only exact official names; a district-level query is
    # not promoted to coverage for all of its neighborhoods.
    for row in neighborhood_rows:
        row["s63_office_observation_count"] = _one(
            db,
            """SELECT count(DISTINCT e.entity_id) FROM commercial_entity e
             JOIN commercial_entity_office o USING(entity_id) WHERE o.neighborhood=?""",
            (row.get("neighborhood"),),
        )
        key = norm_area(row.get("neighborhood"))
        if key in logged_neighborhood_rows:
            row["s63_dedicated_neighborhood_search"] = (
                "exact_neighborhood_in_search_log_non_exhaustive"
            )
        elif key in targeted_neighborhoods:
            row["s63_dedicated_neighborhood_search"] = "targeted_in_grouped_queries_non_exhaustive"
        else:
            row["s63_dedicated_neighborhood_search"] = "no_exact_neighborhood_target_logged"
        row["s63_neighborhood_search_log_rows"] = logged_neighborhood_rows.get(key, 0)
    _write(
        out / "madrid_neighborhood_coverage.csv",
        list(neighborhood_rows[0].keys()) if neighborhood_rows else ["neighborhood"],
        neighborhood_rows,
    )

    search = {
        "municipality_rows_available": len(base_rows),
        "municipalities_with_office_observation": sum(
            1 for counts in office_counts.values() if any(counts.values())
        ),
        "s62_prior_status_municipalities_not_yet_examined": sum(
            1 for row in base_rows if row.get("research_status") == "not_yet_examined"
        ),
        "s63_search_log_files": len(acquisition_logs),
        "s63_exact_municipalities_in_search_logs": len(municipal_search_rows),
        "s63_dedicated_neighborhood_targets_from_metrics": len(targeted_neighborhoods),
        "s63_exact_neighborhoods_in_search_logs": len(logged_neighborhood_rows),
        "s63_unique_neighborhoods_targeted_union": len(
            targeted_neighborhoods | set(logged_neighborhood_rows)
        ),
        "s63_search_log_rows": total_search_rows,
        "neighborhood_rows_available": len(neighborhood_rows),
        "interpretation": "Search coverage is reported only from actual batch/search logs; office presence and service declarations are separate and do not imply community relationships.",
    }
    search["cumulative_neighborhood_research_evidence"] = len(
        {
            norm_area(row.get("neighborhood"))
            for row in neighborhood_rows
            if row.get("investigation_status") == "partial_s60"
            or row.get("s61_query_target") == "yes"
        }
        | targeted_neighborhoods
        | set(logged_neighborhood_rows)
    )
    return {
        "municipalities_with_office_observation": search["municipalities_with_office_observation"],
        "search_coverage": search,
    }
