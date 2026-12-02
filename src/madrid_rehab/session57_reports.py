"""Generate private, reproducible acquisition and coverage metrics for S57."""

from __future__ import annotations

import csv
import argparse
import json
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from madrid_rehab.session56_commercial_queries import list_professionals
from madrid_rehab.session57_master import ACQ, MASTER, ROOT

REPORTS = ROOT / "reports/session_57"


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _rows(path: Path) -> list[dict[str, Any]]:
    value = _read(path)
    if isinstance(value, dict):
        return value.get("records", [])
    return value


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def generate(master: Path = MASTER, output: Path = REPORTS) -> dict[str, Any]:
    master = Path(master).resolve()
    output = Path(output)
    if not master.is_file():
        raise FileNotFoundError(master)
    output.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(f"file:{master.resolve()}?mode=ro", uri=True)
    db.row_factory = sqlite3.Row
    baseline = sqlite3.connect(
        f"file:{(ROOT / 'data/private/session_56/master_session56_final_04.sqlite').resolve()}?mode=ro",
        uri=True,
    )
    baseline.row_factory = sqlite3.Row
    baseline_professionals = {
        kind: list_professionals(baseline, role=kind) for kind in ("administrator", "rehabilitator")
    }
    baseline_counts = {
        "admins": baseline.execute(
            "SELECT count(*) FROM professional WHERE role='administrator'"
        ).fetchone()[0],
        "rehabilitators": baseline.execute(
            "SELECT count(*) FROM professional WHERE role='contractor'"
        ).fetchone()[0],
        "communities_h": baseline.execute(
            "SELECT count(*) FROM community WHERE nif LIKE 'H%'"
        ).fetchone()[0],
        "grants": baseline.execute(
            "SELECT count(DISTINCT grant_id) FROM grant_observation WHERE record_type='grant' AND source LIKE 'bdns%'"
        ).fetchone()[0],
        "all_event_ids": baseline.execute("SELECT count(*) FROM grant_event").fetchone()[0],
        "admin_contacts": sum(
            r["contact_available"] for r in baseline_professionals["administrator"]
        ),
        "admin_phone": sum(bool(r.get("phone")) for r in baseline_professionals["administrator"]),
        "admin_email": sum(bool(r.get("email")) for r in baseline_professionals["administrator"]),
        "admin_website": sum(
            bool(r.get("website")) for r in baseline_professionals["administrator"]
        ),
        "rehab_contacts": sum(
            r["contact_available"] for r in baseline_professionals["rehabilitator"]
        ),
        "rehab_phone": sum(bool(r.get("phone")) for r in baseline_professionals["rehabilitator"]),
        "rehab_email": sum(bool(r.get("email")) for r in baseline_professionals["rehabilitator"]),
        "rehab_website": sum(
            bool(r.get("website")) for r in baseline_professionals["rehabilitator"]
        ),
    }
    after_counts = {
        "admins": db.execute(
            "SELECT count(*) FROM professional WHERE role='administrator'"
        ).fetchone()[0],
        "rehabilitators": db.execute(
            "SELECT count(*) FROM professional WHERE role='contractor'"
        ).fetchone()[0],
        "communities_h": db.execute(
            "SELECT count(*) FROM community WHERE nif LIKE 'H%'"
        ).fetchone()[0],
        "grants": db.execute(
            "SELECT count(DISTINCT grant_id) FROM grant_observation WHERE record_type='grant' AND source LIKE 'bdns%'"
        ).fetchone()[0],
        "all_event_ids": db.execute("SELECT count(*) FROM grant_event").fetchone()[0],
    }
    observations = [
        dict(r)
        for r in db.execute(
            "SELECT * FROM session57_professional_observation ORDER BY entity_type,display_name"
        )
    ]
    admins = [r for r in observations if r["entity_type"] == "administrator"]
    rehab = [r for r in observations if r["entity_type"] == "rehabilitator"]
    admin_levels = Counter(r["evidence_level"] for r in admins)
    rehab_levels = Counter(r["evidence_level"] for r in rehab)
    tor_rows = db.execute(
        "SELECT count(*) FROM session57_community_award_observation WHERE source_name LIKE 'Torrej%'"
    ).fetchone()[0]
    city_rows = db.execute(
        "SELECT count(*) FROM session57_community_award_observation WHERE source_name LIKE 'Ayuntamiento de Madrid%'"
    ).fetchone()[0]
    source_nifs = db.execute(
        "SELECT count(DISTINCT beneficiary_id) FROM session57_community_award_observation WHERE beneficiary_id LIKE 'H%'"
    ).fetchone()[0]
    new_nifs = after_counts["communities_h"] - baseline_counts["communities_h"]
    crosswalk_unique = db.execute(
        "SELECT count(*) FROM session57_grant_crosswalk_candidate WHERE candidate_count=1"
    ).fetchone()[0]
    crosswalk_ambiguous = db.execute(
        "SELECT count(*) FROM session57_grant_crosswalk_candidate WHERE candidate_count>1"
    ).fetchone()[0]
    bdns_checkpoint_path = ACQ / "bdns_targeted/checkpoint.json"
    bdns_progress = (
        _read(bdns_checkpoint_path)
        if bdns_checkpoint_path.exists()
        else {"completed": {}, "failures": {}, "previously_attempted_excluded": []}
    )
    summary = {
        "session": 57,
        "created_on": "2026-12-02",
        "database": str(master.relative_to(ROOT)),
        "baseline_database": "data/private/session_56/master_session56_final_04.sqlite",
        "before_after": {
            "administrators_canonical": {
                "s56": baseline_counts["admins"],
                "new_canonical_s57": after_counts["admins"] - baseline_counts["admins"],
                "s57": after_counts["admins"],
            },
            "administrators_commercial_observations": {
                "source_observations": len(admins),
                "new_unique_domain_or_source_leads": sum(r["duplicate_of"] is None for r in admins),
                "A_to_C_new_contactable": sum(
                    r["evidence_level"] in {"A", "B", "C"}
                    and r["duplicate_of"] is None
                    and bool(r["phone"] or r["email"] or r["website"])
                    for r in admins
                ),
                "enriched_existing_s56_domain": sum(
                    str(r["duplicate_of"] or "").startswith("s56-domain:") for r in admins
                ),
                "level_counts": dict(admin_levels),
                "s56_contactable": baseline_counts["admin_contacts"],
                "s57_contactable_total_estimate": baseline_counts["admin_contacts"]
                + sum(
                    r["evidence_level"] in {"A", "B", "C"}
                    and r["duplicate_of"] is None
                    and bool(r["phone"] or r["email"] or r["website"])
                    for r in admins
                ),
                "new_phone": sum(
                    bool(r["phone"])
                    for r in admins
                    if r["evidence_level"] != "D" and r["duplicate_of"] is None
                ),
                "new_email": sum(
                    bool(r["email"])
                    for r in admins
                    if r["evidence_level"] != "D" and r["duplicate_of"] is None
                ),
                "new_website": sum(
                    bool(r["website"])
                    for r in admins
                    if r["evidence_level"] != "D" and r["duplicate_of"] is None
                ),
                "s57_phone_total_estimate": baseline_counts["admin_phone"]
                + sum(
                    bool(r["phone"])
                    for r in admins
                    if r["evidence_level"] != "D" and r["duplicate_of"] is None
                ),
                "s57_email_total_estimate": baseline_counts["admin_email"]
                + sum(
                    bool(r["email"])
                    for r in admins
                    if r["evidence_level"] != "D" and r["duplicate_of"] is None
                ),
                "s57_website_total_estimate": baseline_counts["admin_website"]
                + sum(
                    bool(r["website"])
                    for r in admins
                    if r["evidence_level"] != "D" and r["duplicate_of"] is None
                ),
                "possible_weak_identity_review": 1,
            },
            "rehabilitators_canonical": {
                "s56": baseline_counts["rehabilitators"],
                "new_canonical_s57": after_counts["rehabilitators"]
                - baseline_counts["rehabilitators"],
                "s57": after_counts["rehabilitators"],
            },
            "rehabilitator_commercial_observations": {
                "source_observations": len(rehab),
                "new_unique_leads": sum(
                    r["duplicate_of"] is None and r["evidence_level"] != "D" for r in rehab
                ),
                "s56_contactable": baseline_counts["rehab_contacts"],
                "s57_contactable_total_estimate": baseline_counts["rehab_contacts"]
                + sum(
                    r["duplicate_of"] is None
                    and r["evidence_level"] != "D"
                    and bool(r["phone"] or r["email"] or r["website"])
                    for r in rehab
                ),
                "contact_channels": {
                    "new_phone": sum(
                        bool(r["phone"])
                        for r in rehab
                        if r["evidence_level"] != "D" and r["duplicate_of"] is None
                    ),
                    "new_email": sum(
                        bool(r["email"])
                        for r in rehab
                        if r["evidence_level"] != "D" and r["duplicate_of"] is None
                    ),
                    "new_website": sum(
                        bool(r["website"])
                        for r in rehab
                        if r["evidence_level"] != "D" and r["duplicate_of"] is None
                    ),
                    "s57_phone_total_estimate": baseline_counts["rehab_phone"]
                    + sum(
                        bool(r["phone"])
                        for r in rehab
                        if r["evidence_level"] != "D" and r["duplicate_of"] is None
                    ),
                    "s57_email_total_estimate": baseline_counts["rehab_email"]
                    + sum(
                        bool(r["email"])
                        for r in rehab
                        if r["evidence_level"] != "D" and r["duplicate_of"] is None
                    ),
                    "s57_website_total_estimate": baseline_counts["rehab_website"]
                    + sum(
                        bool(r["website"])
                        for r in rehab
                        if r["evidence_level"] != "D" and r["duplicate_of"] is None
                    ),
                },
                "levels": dict(rehab_levels),
                "pending_D_reference": sum(r["evidence_level"] == "D" for r in rehab),
            },
            "communities_H": {
                "s56": baseline_counts["communities_h"],
                "new": new_nifs,
                "s57": after_counts["communities_h"],
            },
            "communities_with_residential_award_source_evidence": {
                "distinct_H_across_S57_award_sources": source_nifs,
                "madrid_plan_rehabilita_distinct_H": 533,
                "torrejon_errp_distinct_H": 55,
                "caveat": "Source-specific concession records, not evidence of payment or completed works; source beneficiary sets are deduplicated by H-NIF.",
            },
            "canonical_grants": {
                "s56": baseline_counts["grants"],
                "new_canonical_s57": after_counts["grants"] - baseline_counts["grants"],
                "s57": after_counts["grants"],
            },
            "targeted_bdns_queries": {
                "new_verified_H_nifs_queried": len(bdns_progress.get("completed", {})),
                "previously_attempted_excluded": len(
                    bdns_progress.get("previously_attempted_excluded", [])
                ),
                "failures": len(bdns_progress.get("failures", {})),
                "remaining": bdns_progress.get("pending_after_run", 0),
                "unique_concessions_returned": db.execute(
                    "SELECT count(*) FROM session57_bdns_grant_observation"
                ).fetchone()[0],
                "new_canonical_concessions": db.execute(
                    "SELECT count(*) FROM grant_observation WHERE source='bdns_s57'"
                ).fetchone()[0],
                "program_breakdown": dict(
                    db.execute(
                        "SELECT program,count(*) FROM session57_bdns_grant_observation GROUP BY program ORDER BY program"
                    ).fetchall()
                ),
            },
            "source_award_observations": {
                "madrid_unique_source_awards": city_rows,
                "torrejon_rows": tor_rows,
                "torrejon_not_exactly_present_in_s56": 54,
                "do_not_sum_as_unique_BDNS_grants": True,
            },
            "city_to_bdns_candidates": {
                "one_to_one_source_row_candidates": crosswalk_unique,
                "ambiguous_candidates": crosswalk_ambiguous,
                "confirmed_links": 0,
                "address_candidates_not_geocoded": 12,
            },
            "events_administrative": {
                "s56": baseline_counts["all_event_ids"],
                "new_bdns_events_s57": after_counts["all_event_ids"]
                - baseline_counts["all_event_ids"],
                "s57": after_counts["all_event_ids"],
            },
            "contacts_s56_reference": {
                "administrator_directory_contactable": baseline_counts["admin_contacts"],
                "administrator_phone": baseline_counts["admin_phone"],
                "administrator_email": baseline_counts["admin_email"],
                "administrator_website": baseline_counts["admin_website"],
                "rehabilitator_directory_contactable": baseline_counts["rehab_contacts"],
                "rehabilitator_phone": baseline_counts["rehab_phone"],
                "rehabilitator_email": baseline_counts["rehab_email"],
                "rehabilitator_website": baseline_counts["rehab_website"],
                "note": "S56 values use session56_commercial_queries and strong-identifier/domain deduplication.",
            },
        },
        "building_age_coverage": _read(ACQ / "structured/metrics.json")["source_coverage"],
        "territorial_observation_counts": {
            "indicator_rows": db.execute(
                "SELECT count(*) FROM session57_territorial_indicator"
            ).fetchone()[0],
            "2001_building_stock_rows": db.execute(
                "SELECT count(*) FROM session57_territorial_indicator WHERE reference_year=2001"
            ).fetchone()[0],
            "2021_dwelling_stock_rows": db.execute(
                "SELECT count(*) FROM session57_territorial_indicator WHERE reference_year=2021"
            ).fetchone()[0],
        },
        "limitations": [
            "Commercial observations are private prospecting leads, not canonical desk additions.",
            "A lead with declared service is not proof of managed communities.",
            "No work was independently verified as complete in the rehab acquisition batch.",
            "Award rows do not establish payment or works completion.",
            "The 2001 and 2021 census indicators are municipal context, not building-level need or eligibility.",
        ],
    }
    (output / "before_after_metrics.json").write_text(
        json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    ready = []
    for r in observations:
        ready.append(
            {
                "entity_type": r["entity_type"],
                "name": r["display_name"],
                "legal_name": r["legal_name"],
                "evidence_level": r["evidence_level"],
                "status": r["admission_status"],
                "municipality_of_office": r["office_municipality"],
                "address": r["office_address"],
                "phone": r["phone"],
                "email": r["email"],
                "website": r["website"],
                "source": r["source_name"],
                "source_url": r["source_url"],
                "source_record_id": r["source_id"],
                "territory_json": r["territorial_json"],
                "specialties_json": r["specialties_json"],
                "canonical_match": r["canonical_match"],
                "duplicate_of": r["duplicate_of"],
            }
        )
    _write_csv(
        output / "commercial_readiness.csv",
        ready,
        list(ready[0]) if ready else ["entity_type", "name"],
    )

    age_rows = {}
    with (ACQ / "structured/buildings_2001_by_construction_period.csv").open(
        encoding="utf-8-sig", newline=""
    ) as f:
        for r in csv.DictReader(f, delimiter=";"):
            age_rows[r["territory_name"]] = r.get("source_territory_code")
    muni_metrics: dict[str, dict[str, Any]] = {
        n: {
            "territory_code_source_2001": code,
            "new_admin_office_records": 0,
            "new_rehab_office_records": 0,
            "distinct_H_award_beneficiaries": 0,
            "madrid_plan_rehabilita_award_rows": 0,
            "torrejon_award_rows": 0,
        }
        for n, code in age_rows.items()
    }

    def bump(municipality: str | None, key: str) -> None:
        if municipality and municipality in muni_metrics:
            muni_metrics[municipality][key] += 1

    for r in admins:
        if r["duplicate_of"] is None and r["evidence_level"] != "D":
            bump(r["office_municipality"], "new_admin_office_records")
    for r in rehab:
        if r["duplicate_of"] is None and r["evidence_level"] != "D":
            bump(r["office_municipality"], "new_rehab_office_records")
    for r in db.execute(
        "SELECT municipality,source_name,beneficiary_id FROM session57_community_award_observation"
    ):
        key = (
            "torrejon_award_rows"
            if str(r["source_name"]).startswith("Torrejón")
            else "madrid_plan_rehabilita_award_rows"
        )
        bump(r["municipality"], key)
    h_by_municipality: dict[str, set[str]] = defaultdict(set)
    for r in db.execute(
        "SELECT municipality,beneficiary_id FROM session57_community_award_observation WHERE beneficiary_id LIKE 'H%'"
    ):
        if r["municipality"] in muni_metrics and r["beneficiary_id"]:
            h_by_municipality[r["municipality"]].add(r["beneficiary_id"])
    for municipality, nifs in h_by_municipality.items():
        muni_metrics[municipality]["distinct_H_award_beneficiaries"] = len(nifs)
    coverage = [
        {
            "municipality": m,
            **vals,
            "scope_note": "Counts are S57 acquired observations only; zero does not mean no existing professionals or rehabilitation activity.",
        }
        for m, vals in sorted(muni_metrics.items())
    ]
    _write_csv(output / "territorial_coverage.csv", coverage, list(coverage[0]))
    sources = [
        {
            "source": "Madrid capital first-party professional websites",
            "raw_records": 19,
            "unique_candidates": 18,
            "newly_added": 18,
            "contact_channels": "19 source rows, 18 net leads after one exact S56-domain match; 19 rows have a published channel",
            "source_url": "company first-party URLs in private source register",
            "quality": "16 A, 3 B",
            "limitations": "Private internal prospecting; individual terms/reuse review before external marketing.",
        },
        {
            "source": "Metropolitan first-party administrator pages",
            "raw_records": 27,
            "unique_candidates": 26,
            "newly_added": 26,
            "contact_channels": "27 any; 23 phone; 19 email; 27 websites",
            "source_url": "first-party URLs per municipality in agents' source list",
            "quality": "18 A, 2 B, 6 C, 1 D; 26 A-C contacts and one weak name collision retained",
            "limitations": "Office and declared coverage are separate; no managed communities inferred.",
        },
        {
            "source": "Rehabilitation company pages / public registries",
            "raw_records": 19,
            "unique_candidates": 19,
            "newly_added": 18,
            "contact_channels": "18 actionable A-C leads: 17 phone, 16 email, 18 websites; 1 D reference",
            "source_url": "first-party URLs in rehabilitation source register",
            "quality": "1 A, 13 B, 4 C, 1 D",
            "limitations": "No independently verified completed works; source/license and conflicting fields pending review.",
        },
        {
            "source": "Torrejón municipal JGL award certificates",
            "raw_records": 56,
            "unique_candidates": 55,
            "newly_added": 52,
            "contact_channels": "55 H beneficiaries; 52 new H community identities; 54 awards not exact same-concession matches in S56",
            "source_url": "https://www.ayto-torrejon.es/sites/default/files/Certificado%20JGL%2010.06.2024%20punto%205%20URBANISMO.%20CONVOCATORIA%201.2024%20SUBVENCION%20O%20MEJORA%20EDIFICIOS-CERTIFICADO.pdf",
            "quality": "A official source, approved proposed concessions",
            "limitations": "Do not infer payment or completed work; two grant overlaps in S56; no bulk reuse license found.",
        },
        {
            "source": "BDNS official API targeted NIF queries",
            "raw_records": len(bdns_progress.get("completed", {})),
            "unique_candidates": db.execute(
                "SELECT count(*) FROM session57_bdns_grant_observation"
            ).fetchone()[0],
            "newly_added": db.execute(
                "SELECT count(*) FROM grant_observation WHERE source='bdns_s57'"
            ).fetchone()[0],
            "contact_channels": "n/a",
            "source_url": "https://www.infosubvenciones.es/bdnstrans/api/concesiones/busqueda",
            "quality": "Official query, 52 newly verified H NIFs, all complete, zero failures",
            "limitations": "64 concessions; no address/parcel inferred; 3 previously queried NIFs excluded; distinct grant IDs only.",
        },
        {
            "source": "Madrid open grants Plan Rehabilita dataset",
            "raw_records": 1696,
            "unique_candidates": 818,
            "newly_added": 818,
            "contact_channels": "533 unique H beneficiaries, all already in S56 community table",
            "source_url": "https://datos.madrid.es/dataset/300349-0-subvenciones",
            "quality": "CC BY 4.0; 818 published community concession records",
            "limitations": "Not payment/completion; 527 unique one-to-one BDNS candidates plus one ambiguous; 12 textual address candidates not geocoded.",
        },
        {
            "source": "CM/INE 2001 residential building census",
            "raw_records": 2506,
            "unique_candidates": 2506,
            "newly_added": 2506,
            "contact_channels": "n/a",
            "source_url": "https://datos.comunidad.madrid/dataset/4698b955-79c6-47e3-bfa4-2f9880a4bf36",
            "quality": "CC BY 4.0; municipal historical building stock",
            "limitations": "2001 vintage; summary categories overlap; not building-level condition.",
        },
        {
            "source": "CM/INE 2021 family dwellings census",
            "raw_records": 2148,
            "unique_candidates": 2148,
            "newly_added": 2148,
            "contact_channels": "n/a",
            "source_url": "https://datos.comunidad.madrid/dataset/8a594474-a275-4c74-8d2f-8f864e6d3d45",
            "quality": "CC BY 4.0; municipality-period counts",
            "limitations": "28 municipalities suppressed; counts rounded to multiples of 3; dwellings not buildings.",
        },
    ]
    _write_csv(output / "acquisition_by_source.csv", sources, list(sources[0]))
    _source_access(output)
    db.close()
    baseline.close()
    return summary


def _source_access(output: Path) -> None:
    entries = [
        {
            "source": "CAFMadrid — directory of administrators",
            "url": "https://cafmadrid.es/su-administrador-esta-colegiado/",
            "class": "D_access_or_reuse_restricted_pending",
            "owner": "Colegio Profesional de Administradores de Fincas de Madrid",
            "coverage": "Madrid; individual members/desks; full regional coverage and volume not established",
            "fields": ["name", "collegiate status", "professional contact if displayed"],
            "blocker": "No documented bulk export/API permission confirmed; individual public search is not blanket extraction license.",
            "manual_action": "Request a licensed/exportable member or office list with permitted internal use and fields; do not share credentials.",
            "expected_value": "High-quality verified administrators and member identity; unknown coverage and entity/person distinction.",
            "priority": "high",
        },
        {
            "source": "PresidenteDeLaComunidad",
            "url": "https://www.presidentedelacomunidad.es/administradores-fincas/madrid",
            "class": "D_access_or_reuse_restricted_pending",
            "owner": "PresidenteDeLaComunidad",
            "coverage": "Page declares 3,432 entries in 98 Madrid municipalities; unique desks not established.",
            "fields": [
                "business name",
                "municipality/page attributes",
                "potential contact/profile fields",
            ],
            "blocker": "No authorized bulk export/API or reuse permission confirmed; count is directory entries, not unique entities.",
            "manual_action": "Ask operator for export/API or written authorization for private internal use; obtain data dictionary and deduplication identifiers.",
            "expected_value": "Potentially broad provincial footprint if an authorized export exists.",
            "priority": "high",
        },
        {
            "source": "Brekiadata",
            "url": "https://www.brekiadata.com/actividad/administradores-de-fincas/",
            "class": "C_paid",
            "owner": "Brekiadata",
            "coverage": "Page declares 1,037 Madrid companies; unique/current firms and actual municipalities require sample validation.",
            "fields": [
                "company identifiers/contact/business fields per provider offer; exact schema not confirmed"
            ],
            "blocker": "Paid product or account likely; no purchase/account created; public sample/schema not confirmed.",
            "manual_action": "Request a sample, exact field list, license and internal-use terms; review price before purchase decision.",
            "expected_value": "Potential hundreds of deduplicable business leads and identifiers.",
            "priority": "high if sample quality/terms pass",
        },
        {
            "source": "Ayuntamiento de Madrid open grants",
            "url": "https://datos.madrid.es/dataset/300349-0-subvenciones",
            "class": "Integrated_open",
            "owner": "Ayuntamiento de Madrid",
            "coverage": "Madrid municipal grant records; current query returned 1,696 API rows, 818 unique publicable Plan Rehabilita community awards.",
            "fields": [
                "published beneficiary id/name",
                "call",
                "amount",
                "award date",
                "project text",
            ],
            "blocker": "None for CC BY API use; fields do not verify payment/works or parcel location.",
            "manual_action": "None for use with attribution; keep data publication conditions and personal-data review in force.",
            "expected_value": "High: historical community awards and projects; 533 H beneficiaries.",
            "priority": "integrated/high",
        },
        {
            "source": "Torrejón JGL grant certificates",
            "url": "https://www.ayto-torrejon.es/sites/default/files/Certificado%20JGL%2010.06.2024%20punto%205%20URBANISMO.%20CONVOCATORIA%201.2024%20SUBVENCION%20O%20MEJORA%20EDIFICIOS-CERTIFICADO.pdf",
            "class": "B_official_source_reuse_terms_unknown",
            "owner": "Ayuntamiento de Torrejón de Ardoz",
            "coverage": "Two municipal concession phases, 56 rows, 55 H identifiers, 52 H identities new vs S56.",
            "fields": ["beneficiary NIF/name/address", "call/BDNS", "decision date", "amount"],
            "blocker": "Official PDF visible through public search indexing; direct PDF fetch returned 403; no reuse license stated. No access control bypass attempted.",
            "manual_action": "Use municipal transparency/contact channel to request accessible copies and internal-use/reuse terms if this dataset will be reused beyond internal analysis.",
            "expected_value": "High: named residential beneficiaries and addresses in three ERRP zones.",
            "priority": "high",
        },
        {
            "source": "ANERR member and collaborator directories",
            "url": "https://www.anerr.es/empresas-asociadas/",
            "class": "B_authorization_or_manual_review",
            "owner": "Asociación Nacional de Empresas de Rehabilitación y Reforma",
            "coverage": "Sectorial; Madrid coverage and member count not established from a reusable export.",
            "fields": ["member company identity", "services/specialties potentially shown"],
            "blocker": "No licensed bulk export or API permission confirmed; visible directory is not an export license.",
            "manual_action": "Request a Madrid member list or written permission for an internal export, including update date and reuse terms.",
            "expected_value": "High relevance for rehabilitation companies, but residential specialization and geography need screening.",
            "priority": "high",
        },
        {
            "source": "ANETVA company catalogue",
            "url": "https://www.anetva.org/empresas/",
            "class": "B_manual_or_permission_pending",
            "owner": "Asociación Nacional de Empresas de Trabajos Verticales",
            "coverage": "Spainwide rope-access firms; catalogue includes a 2025 PDF, Madrid-specific count not verified.",
            "fields": ["company", "contact/location as published in catalogue"],
            "blocker": "Downloadable catalogue exists, but bulk reuse rights and completeness are unverified; rope access does not prove residential rehabilitation.",
            "manual_action": "Review catalogue terms and ask ANETVA whether internal prospecting use is permitted; screen firms for facade/roof residential services.",
            "expected_value": "Medium-high for facade, roof and access work; not a general rehabilitation census.",
            "priority": "medium-high",
        },
        {
            "source": "Comunidad de Madrid RERA asbestos-risk companies register",
            "url": "https://www.comunidad.madrid/sites/default/files/contenidos_compuestos/rera_actualizado_2025.pdf",
            "class": "A_official_download_manual_screening",
            "owner": "Comunidad de Madrid",
            "coverage": "Regional list of RERA companies, not all rehabilitation firms; current list vintage 2025.",
            "fields": ["company names and register details as published"],
            "blocker": "No blocking access observed; relevance is indirect and residential specialization is not established by registration alone.",
            "manual_action": "Screen relevant Madrid entries, then verify services and contacts on first-party pages before admission.",
            "expected_value": "Medium for asbestos removal during refurbishment; low as a general rehab source.",
            "priority": "medium",
        },
        {
            "source": "Comunidad de Madrid protected rehabilitation statistics",
            "url": "https://datos.comunidad.madrid/dataset/rehabilitacion_protegida_vivienda",
            "class": "E_evaluated_not_integrated",
            "owner": "Comunidad de Madrid",
            "coverage": "Regional/national aggregates with historical values; no individual communities or municipal rows in the evaluated extract.",
            "fields": ["aggregate counts/statistics"],
            "blocker": "Current extract cannot improve municipal or prospect-level coverage.",
            "manual_action": "Ask for municipal disaggregation only if an analytical series is needed; do not treat aggregate totals as local allocations.",
            "expected_value": "Low for commercial prospecting; potentially useful for regional context.",
            "priority": "low",
        },
    ]
    payload = {
        "checked_on": "2026-12-02",
        "entries": entries,
        "note": "No accounts, purchases, requests, or external contacts were made. Private-use availability does not itself authorize publication or unsolicited marketing.",
    }
    (output / "source_access_register.json").write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--master", type=Path, default=MASTER)
    parser.add_argument("--output-dir", type=Path, default=REPORTS)
    args = parser.parse_args()
    print(json.dumps(generate(args.master, args.output_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
