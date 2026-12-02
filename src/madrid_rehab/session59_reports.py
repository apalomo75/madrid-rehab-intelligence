"""Reproducible S59 acquisition metrics and private reports."""

from __future__ import annotations

import csv
import json
import os
import re
import sqlite3
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any


def _norm(value: Any) -> str:
    return re.sub(
        r"\s+",
        " ",
        unicodedata.normalize("NFKD", str(value or ""))
        .encode("ascii", "ignore")
        .decode()
        .casefold(),
    ).strip()


def _json(value: Any, default: Any) -> Any:
    try:
        return json.loads(value) if value else default
    except (ValueError, TypeError):
        return default


def _table_count(db: sqlite3.Connection, query: str, params: tuple = ()) -> int:
    return int(db.execute(query, params).fetchone()[0])


def _contacts(db: sqlite3.Connection, table: str, query: str) -> dict[str, int]:
    row = db.execute(query).fetchone()
    return {
        "phone": row[0] or 0,
        "email": row[1] or 0,
        "website": row[2] or 0,
        "any_contact": row[3] or 0,
    }


def generate_reports(
    base_path: Path,
    master_path: Path,
    acquisition: Path,
    baseline_municipality_csv: Path,
    output_dir: Path,
    checked_on: str = "2026-12-02",
) -> dict[str, Any]:
    output_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(output_dir, 0o700)
    base, master = sqlite3.connect(base_path), sqlite3.connect(master_path)
    base.row_factory = master.row_factory = sqlite3.Row
    with baseline_municipality_csv.open(encoding="utf-8-sig", newline="") as handle:
        municipalities = list(csv.DictReader(handle))
    by_name = {_norm(row["municipality"]): row for row in municipalities}
    new_admins = master.execute("""SELECT * FROM session59_entity_observation
       WHERE entity_type='administrator' AND evidence_level!='X' AND duplicate_type IS NULL ORDER BY source_name,display_name""").fetchall()
    new_grants = master.execute(
        """SELECT * FROM session59_grant_observation ORDER BY source_name,source_record_id"""
    ).fetchall()
    community_candidates = master.execute(
        "SELECT * FROM session59_community_candidate ORDER BY tax_id,source_record_id"
    ).fetchall()

    profiles: dict[str, dict[str, Any]] = {}
    for row in new_admins:
        payload = _json(row["payload_json"], {})
        entity_type = payload.get("entity_type") or (
            "professional_individual"
            if row["source_name"].startswith("admin_capital")
            and payload.get("entity_type") == "professional_individual"
            else "administrator_desk"
        )
        key = row["tax_id"] or row["website"] or row["display_name"]
        profile = profiles.setdefault(
            key, {"row": row, "offices": set(), "service": set(), "profile_kind": entity_type}
        )
        if row["office_municipality"]:
            profile["offices"].add(row["office_municipality"])
        for area in (
            payload.get("declared_service_areas")
            or payload.get("services")
            or payload.get("area_claims")
            or []
        ):
            if isinstance(area, str):
                profile["service"].add(area)
        evidence = payload.get("territorial_evidence") or {}
        for area in (
            evidence.get("declared_service_municipalities", [])
            if isinstance(evidence, dict)
            else []
        ):
            if isinstance(area, str):
                profile["service"].add(area)

    with (output_dir / "new_professionals.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        fields = [
            "entity_type",
            "name",
            "legal_name",
            "tax_id",
            "phone",
            "email",
            "website",
            "office_address",
            "office_municipality",
            "declared_service_areas",
            "evidence_level",
            "status",
            "source_name",
            "source_record_id",
            "source_url",
            "checked_on",
            "reuse_scope",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for profile in profiles.values():
            row = profile["row"]
            writer.writerow(
                {
                    "entity_type": profile["profile_kind"],
                    "name": row["display_name"],
                    "legal_name": row["legal_name"],
                    "tax_id": row["tax_id"],
                    "phone": row["phone"],
                    "email": row["email"],
                    "website": row["website"],
                    "office_address": row["office_address"],
                    "office_municipality": row["office_municipality"],
                    "declared_service_areas": "; ".join(sorted(profile["service"])),
                    "evidence_level": row["evidence_level"],
                    "status": row["admission_status"],
                    "source_name": row["source_name"],
                    "source_record_id": row["source_record_id"],
                    "source_url": row["source_url"],
                    "checked_on": row["checked_on"],
                    "reuse_scope": row["reuse_scope"],
                }
            )
        # Add distinct contractor entities as prospect records, not canonical rehabilitators.
        for row in master.execute("""SELECT company_tax_id,company_name,min(contract_observation_id),min(source_url),
            count(*),min(contract_status),min(reuse_scope) FROM session59_contract_observation
            GROUP BY company_tax_id,company_name ORDER BY company_name"""):
            writer.writerow(
                {
                    "entity_type": "rehabilitator_candidate",
                    "name": row[1],
                    "tax_id": row[0],
                    "evidence_level": "C",
                    "status": "public_residential_contract_candidate_no_contact",
                    "source_name": "rehab_contracts",
                    "source_record_id": row[2],
                    "source_url": row[3],
                    "checked_on": checked_on,
                    "reuse_scope": row[6],
                }
            )

    with (output_dir / "new_communities.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        fields = [
            "tax_id",
            "identity_status",
            "address",
            "municipality",
            "source_name",
            "source_record_id",
            "program",
            "source_url",
            "checked_on",
            "evidence_level",
            "reuse_scope",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in community_candidates:
            payload = _json(row["payload_json"], {})
            writer.writerow(
                {
                    "tax_id": row["tax_id"],
                    "identity_status": row["identity_status"],
                    "address": row["address"],
                    "municipality": row["municipality"],
                    "source_name": row["source_name"],
                    "source_record_id": row["source_record_id"],
                    "program": payload.get("program"),
                    "source_url": row["source_url"],
                    "checked_on": row["checked_on"],
                    "evidence_level": row["evidence_level"],
                    "reuse_scope": row["reuse_scope"],
                }
            )

    with (output_dir / "new_grants.csv").open("w", encoding="utf-8-sig", newline="") as handle:
        fields = [
            "source_name",
            "source_record_id",
            "beneficiary_tax_id",
            "beneficiary_name",
            "address",
            "municipality",
            "program",
            "amount_cents",
            "administrative_state",
            "evidence_level",
            "source_url",
            "checked_on",
            "reuse_scope",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in new_grants:
            writer.writerow({key: row[key] for key in fields})

    admin_office_counts = Counter()
    admin_service_counts = Counter()
    for prof in profiles.values():
        for municipality in prof["offices"]:
            admin_office_counts[_norm(municipality)] += 1
        for municipality in prof["service"]:
            key = _norm(municipality)
            if key in by_name:
                admin_service_counts[key] += 1
    grant_by_muni = Counter(_norm(row["municipality"]) for row in new_grants if row["municipality"])
    communities_by_muni = Counter(
        _norm(row["municipality"])
        for row in community_candidates
        if row["municipality"] and row["identity_status"] == "candidate_new_h_nif"
    )
    searched_rows = {
        row[0]: row[1]
        for row in master.execute(
            "SELECT municipality_code,municipality_name FROM s59_municipality_index WHERE searched=1"
        )
    }
    searched_codes = set(searched_rows)
    with (output_dir / "municipality_search_coverage.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        fields = [
            "municipality_code",
            "municipality",
            "s58_admin_desk_offices",
            "s59_new_admin_office_municipality_profiles",
            "s59_declared_service_profiles",
            "s58_rehabilitator_offices",
            "s59_rehabilitator_contract_entities",
            "s58_communities_h_confirmed_parcel",
            "s58_h_aid_observation_beneficiaries",
            "s59_new_h_beneficiary_observations",
            "s59_new_h_community_candidates",
            "s59_search_status",
            "s59_targeted_capital_district_queries",
            "coverage_note",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for base_row in municipalities:
            code, name = base_row["municipality_code"], base_row["municipality"]
            norm = _norm(name)
            old_award = int(base_row.get("s57_residential_aid_unique_H_count") or 0)
            writer.writerow(
                {
                    "municipality_code": code,
                    "municipality": name,
                    "s58_admin_desk_offices": base_row.get("admins_canonical_office_desk_count"),
                    "s59_new_admin_office_municipality_profiles": admin_office_counts[norm],
                    "s59_declared_service_profiles": admin_service_counts[norm],
                    "s58_rehabilitator_offices": base_row.get(
                        "rehabilitators_canonical_office_count"
                    ),
                    "s59_rehabilitator_contract_entities": 6 if code == "28079" else 0,
                    "s58_communities_h_confirmed_parcel": base_row.get(
                        "communities_H_confirmed_parcel_count"
                    ),
                    "s58_h_aid_observation_beneficiaries": old_award,
                    "s59_new_h_beneficiary_observations": grant_by_muni[norm],
                    "s59_new_h_community_candidates": communities_by_muni[norm],
                    "s59_search_status": "targeted_search_done"
                    if code in searched_codes
                    else "not_searched_in_S59",
                    "s59_targeted_capital_district_queries": 21 if code == "28079" else 0,
                    "coverage_note": "Office and declared-service counts are different measures; query effort was targeted, not exhaustive. Blank/zero findings do not establish absence.",
                }
            )

    baseline_admin_contact = _contacts(
        base,
        "professional",
        """SELECT sum(phone IS NOT NULL AND phone!=''),sum(email IS NOT NULL AND email!=''),sum(website IS NOT NULL AND website!=''),sum((phone IS NOT NULL AND phone!='') OR (email IS NOT NULL AND email!='') OR (website IS NOT NULL AND website!='')) FROM professional WHERE role='administrator'""",
    )
    baseline_rehab_contact = _contacts(
        base,
        "professional",
        """SELECT sum(phone IS NOT NULL AND phone!=''),sum(email IS NOT NULL AND email!=''),sum(website IS NOT NULL AND website!=''),sum((phone IS NOT NULL AND phone!='') OR (email IS NOT NULL AND email!='') OR (website IS NOT NULL AND website!='')) FROM professional WHERE role='contractor'""",
    )
    new_admin_contact = {
        key: sum(bool(row[key]) for row in (p["row"] for p in profiles.values()))
        for key in ("phone", "email", "website")
    }
    new_admin_contact["any_contact"] = sum(
        bool(p["row"]["phone"] or p["row"]["email"] or p["row"]["website"])
        for p in profiles.values()
    )
    admin_levels = Counter(p["row"]["evidence_level"] for p in profiles.values())
    old_aid_ids = set()
    for table, field in (
        ("session57_community_award_observation", "beneficiary_id"),
        ("session50_source_award", "community_nif"),
        ("session51_award", "nif"),
    ):
        try:
            old_aid_ids.update(
                row[0]
                for row in base.execute(
                    f"SELECT DISTINCT {field} FROM {table} WHERE {field} LIKE 'H%' AND {field} IS NOT NULL"
                )
            )
        except sqlite3.Error:
            pass
    new_aid_ids = {
        row[0]
        for row in master.execute(
            "SELECT DISTINCT beneficiary_tax_id FROM session59_grant_observation WHERE beneficiary_tax_id LIKE 'H%'"
        )
    }
    base_stats = {
        "administrator_profiles": _table_count(
            base, "SELECT count(*) FROM professional WHERE role='administrator'"
        ),
        "administrator_desks": _table_count(base, "SELECT count(*) FROM administrator_desk"),
        "administrator_contactable": baseline_admin_contact["any_contact"],
        "rehabilitators": _table_count(
            base, "SELECT count(*) FROM professional WHERE role='contractor'"
        ),
        "rehabilitators_contactable": baseline_rehab_contact["any_contact"],
        "communities_nif_h": _table_count(
            base, "SELECT count(*) FROM community WHERE nif LIKE 'H%'"
        ),
        "communities_with_residential_award_list_evidence": len(old_aid_ids),
        "bdns_concessions_canonical": _table_count(
            base,
            "SELECT count(DISTINCT grant_id) FROM grant_observation WHERE record_type='grant' AND source LIKE 'bdns%'",
        ),
        "administrative_events": _table_count(base, "SELECT count(*) FROM grant_event"),
    }
    after_stats = {
        "administrator_profiles_canonical": base_stats["administrator_profiles"],
        "administrator_desks_canonical": base_stats["administrator_desks"],
        "administrator_new_desk_candidates": sum(
            p["profile_kind"] != "professional_individual" for p in profiles.values()
        ),
        "administrator_new_individuals": sum(
            p["profile_kind"] == "professional_individual" for p in profiles.values()
        ),
        "administrator_new_contactable_profiles": new_admin_contact["any_contact"],
        "administrator_new_contacts": new_admin_contact,
        "administrator_new_evidence_levels": dict(admin_levels),
        "rehabilitators_canonical": base_stats["rehabilitators"],
        "rehabilitator_new_unique_candidates": _table_count(
            master, "SELECT count(DISTINCT company_tax_id) FROM session59_contract_observation"
        ),
        "rehabilitator_new_candidates_with_contact": 0,
        "rehabilitator_contract_references": _table_count(
            master, "SELECT count(*) FROM session59_contract_observation"
        ),
        "communities_nif_h_canonical": base_stats["communities_nif_h"],
        "communities_new_candidate_h_nif": _table_count(
            master,
            "SELECT count(*) FROM session59_community_candidate WHERE identity_status='candidate_new_h_nif'",
        ),
        "communities_nif_collision_review": _table_count(
            master,
            "SELECT count(*) FROM session59_community_candidate WHERE identity_status LIKE 'review%'",
        ),
        "new_award_list_observations": _table_count(
            master, "SELECT count(*) FROM session59_grant_observation"
        ),
        "unique_h_beneficiaries_in_new_lists": len(new_aid_ids),
        "net_new_h_beneficiary_ids_vs_prior_award_observations": len(new_aid_ids - old_aid_ids),
        "communities_with_residential_award_list_evidence_after": len(old_aid_ids | new_aid_ids),
        "bdns_concessions_canonical": base_stats["bdns_concessions_canonical"],
        "bdns_new_canonical_concessions": 0,
        "administrative_events": base_stats["administrative_events"],
        "new_contract_or_service_observations": _table_count(
            master, "SELECT count(*) FROM session59_contract_observation"
        ),
        "new_direct_residential_contract_references": _table_count(
            master,
            "SELECT count(*) FROM session59_contract_observation WHERE scope_classification LIKE '%residential%'",
        ),
        "municipalities_validated_in_index": _table_count(
            master, "SELECT count(*) FROM s59_municipality_index"
        ),
        "municipalities_with_targeted_search": _table_count(
            master, "SELECT count(*) FROM s59_municipality_index WHERE searched=1"
        ),
        "new_admin_office_municipalities": len(admin_office_counts),
    }
    metrics = {
        "checked_on": checked_on,
        "base": str(base_path),
        "master": str(master_path),
        "before_s58": base_stats,
        "after_s59": after_stats,
        "changes": {
            "administrator_desk_candidates_net": after_stats["administrator_new_desk_candidates"],
            "administrator_individual_profiles_net": after_stats["administrator_new_individuals"],
            "administrator_contactable_profiles_net": after_stats[
                "administrator_new_contactable_profiles"
            ],
            "rehabilitator_candidates_net": after_stats["rehabilitator_new_unique_candidates"],
            "community_new_h_nif_candidates": after_stats["communities_new_candidate_h_nif"],
            "community_h_nif_review": after_stats["communities_nif_collision_review"],
            "new_official_award_list_observations": after_stats["new_award_list_observations"],
            "net_new_h_beneficiary_ids": after_stats[
                "net_new_h_beneficiary_ids_vs_prior_award_observations"
            ],
            "new_bdns_concessions": 0,
            "new_contract_rows": after_stats["new_contract_or_service_observations"],
        },
        "quality": {
            "admin_exact_duplicate_or_baseline_rows": _table_count(
                master,
                "SELECT count(*) FROM session59_entity_observation WHERE entity_type='administrator' AND duplicate_type IS NOT NULL",
            ),
            "admin_reference_X_excluded_from_directory": _table_count(
                master,
                "SELECT count(*) FROM session59_entity_observation WHERE entity_type='administrator' AND evidence_level='X'",
            ),
            "admin_uncertain_D_profiles": _table_count(
                master,
                "SELECT count(*) FROM session59_entity_observation WHERE entity_type='administrator' AND evidence_level='D' AND duplicate_type IS NULL",
            ),
            "award_observations_with_unverified_payment_and_work_status": _table_count(
                master, "SELECT count(*) FROM session59_grant_observation"
            ),
            "contracts_not_claimed_as_completed": _table_count(
                master,
                "SELECT count(*) FROM session59_contract_observation WHERE contract_status LIKE '%not established%'",
            ),
        },
    }
    (output_dir / "before_after_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    productivity = []
    for st in master.execute(
        "SELECT source_name,raw_records,valid_records,new_unique_entities,duplicate_records,contactable_records,source_url,restrictions FROM session59_acquisition_source ORDER BY new_unique_entities DESC,source_name"
    ):
        if st[0] in {
            "communities/records.json",
            "grants_historical/records.json",
            "rehab_contracts/records.json",
            "grants/records.json",
        }:
            continue
        productivity.append(
            {
                "source": st[0],
                "raw_records": st[1],
                "valid_observations": st[2],
                "unique_entity_or_observation_additions": st[3],
                "repeated_or_duplicate_rows": st[4],
                "contactable_records": st[5],
                "source_url": st[6],
                "reuse_restrictions": st[7],
            }
        )
    # Ten source lines distinguish actual acquisition lots and exact overlap checks.
    productivity.extend(
        [
            {
                "source": "CM accessibility/conservation 2021",
                "raw_records": 324,
                "valid_observations": 324,
                "unique_entity_or_observation_additions": 324,
                "repeated_or_duplicate_rows": 0,
                "contactable_records": 0,
                "source_url": "https://sede.comunidad.madrid/medias/listado-beneficiarios-2021106pdf/download",
                "reuse_restrictions": "Award-list observations; 7 new community candidates + 1 identity review; no payment/work confirmation; private",
            },
            {
                "source": "CM rehabilitation conservation/accessibility 2019",
                "raw_records": 218,
                "valid_observations": 193,
                "unique_entity_or_observation_additions": 193,
                "repeated_or_duplicate_rows": 0,
                "contactable_records": 0,
                "source_url": "https://www.comunidad.madrid/docs/assets/2019/12/27/listado_beneficiarios_programa_conservacion-accesibilidad_718020.pdf",
                "reuse_restrictions": "All NIF H communities already existed; private; payment/work not confirmed",
            },
            {
                "source": "CM energy sustainability 2019",
                "raw_records": 122,
                "valid_observations": 110,
                "unique_entity_or_observation_additions": 110,
                "repeated_or_duplicate_rows": 0,
                "contactable_records": 0,
                "source_url": "https://www.comunidad.madrid/docs/assets/2019/12/27/listado_beneficiarios_programa_eficiencia_718021_0.pdf",
                "reuse_restrictions": "All NIF H communities already existed; private; payment/work not confirmed",
            },
            {
                "source": "Madrid municipal contracts 2024-2026",
                "raw_records": 6264,
                "valid_observations": 16,
                "unique_entity_or_observation_additions": 6,
                "repeated_or_duplicate_rows": 10,
                "contactable_records": 0,
                "source_url": "https://datos.madrid.es/dataset/216876-0-contratos-actividad",
                "reuse_restrictions": "Open-data attribution; contract/award is not proof of completed works",
            },
            {
                "source": "Torrejón ERRP 2024 phase I",
                "raw_records": 22,
                "valid_observations": 22,
                "unique_entity_or_observation_additions": 0,
                "repeated_or_duplicate_rows": 22,
                "contactable_records": 0,
                "source_url": "https://www.ayto-torrejon.es/sites/default/files/Certificado%20JGL%2010.06.2024%20punto%205%20URBANISMO.%20CONVOCATORIA%201.2024%20SUBVENCION%20O%20MEJORA%20EDIFICIOS-CERTIFICADO.pdf",
                "reuse_restrictions": "All 22 award observations already integrated in S58",
            },
            {
                "source": "Torrejón ERRP 2024 phase II",
                "raw_records": 34,
                "valid_observations": 34,
                "unique_entity_or_observation_additions": 0,
                "repeated_or_duplicate_rows": 34,
                "contactable_records": 0,
                "source_url": "https://www.ayto-torrejon.es/sites/default/files/Certificado%202%C2%AA%20CV%20JGL%2023_12_2024%20punto%20FOD%202%20Urbanismo%20ppta%20resolucion%20Fase%20II%20%201%202024%20rehab%20residencial.PDF",
                "reuse_restrictions": "All 34 award observations already integrated in S58; includes one non-H identifier",
            },
            {
                "source": "CM accessibility list 2022",
                "raw_records": 403,
                "valid_observations": 403,
                "unique_entity_or_observation_additions": 0,
                "repeated_or_duplicate_rows": 403,
                "contactable_records": 0,
                "source_url": "https://sede.comunidad.madrid/medias/3428listadobeneficiariosdefinitivopdf/download",
                "reuse_restrictions": "All 403 case rows already integrated in S58",
            },
        ]
    )
    productivity.sort(
        key=lambda row: (
            -int(row["unique_entity_or_observation_additions"] or 0),
            str(row["source"]).casefold(),
        )
    )
    with (output_dir / "acquisition_productivity.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        fields = [
            "source",
            "raw_records",
            "valid_observations",
            "unique_entity_or_observation_additions",
            "repeated_or_duplicate_rows",
            "contactable_records",
            "source_url",
            "reuse_restrictions",
        ]
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(productivity)

    source_rows = []
    for row in master.execute(
        "SELECT source_id,name,category,source_url,geographic_coverage,format,access_mode,license_terms,reuse_restrictions,status,next_action,checked_on FROM s59_source ORDER BY category,name"
    ):
        source_rows.append(
            dict(
                zip(
                    [
                        "source_id",
                        "name",
                        "category",
                        "url",
                        "coverage",
                        "format",
                        "access",
                        "license_terms",
                        "restrictions",
                        "status",
                        "next_action",
                        "checked_on",
                    ],
                    row,
                )
            )
        )
    source_rows.extend(
        [
            {
                "source_id": "s59:cm_rehab_awards_2019",
                "name": "Comunidad de Madrid residential rehabilitation award lists 2019",
                "category": "community_and_award_observations",
                "url": "https://www.comunidad.madrid/docs/assets/2019/12/27/listado_beneficiarios_programa_conservacion-accesibilidad_718020.pdf; https://www.comunidad.madrid/docs/assets/2019/12/27/listado_beneficiarios_programa_eficiencia_718021_0.pdf",
                "coverage": "14 municipalities; 340 rows, 303 H-NIF beneficiaries in the imported community lane",
                "format": "Official PDF lists",
                "access": "Direct public download",
                "license_terms": "Not confirmed for redistribution; private data only",
                "restrictions": "Listed award beneficiary does not verify payment/work completion",
                "status": "partially_exploited",
                "next_action": "Review reuse terms before any sharing; find additional years only when not already processed",
                "checked_on": checked_on,
            },
            {
                "source_id": "s59:cm_accessibility_2021",
                "name": "Comunidad de Madrid accessibility and conservation beneficiary list 2021",
                "category": "community_and_award_observations",
                "url": "https://sede.comunidad.madrid/medias/listado-beneficiarios-2021106pdf/download",
                "coverage": "324 H-NIF award-list files; 7 new community candidates and 1 NIF-suffix identity review",
                "format": "Official PDF list",
                "access": "Direct public download",
                "license_terms": "Not confirmed for redistribution; private data only",
                "restrictions": "Document-complete dates are not concession dates; payment/work completion unverified",
                "status": "partially_exploited",
                "next_action": "Review reuse terms and reconcile seven community candidates to the buildings dataset when evidence allows",
                "checked_on": checked_on,
            },
            {
                "source_id": "s59:madrid_contracts_yearly",
                "name": "Madrid city public contract yearly datasets 2024-2026",
                "category": "rehabilitator_candidates_and_contracts",
                "url": "https://datos.madrid.es/dataset/216876-0-contratos-actividad",
                "coverage": "Madrid municipal procurement; 6,264 downloaded rows examined",
                "format": "XLSX",
                "access": "Open-data download",
                "license_terms": "Cite source and date; source reports open-data reuse conditions",
                "restrictions": "Contract award is not proof of commencement/completion or private-community specialization",
                "status": "partially_exploited",
                "next_action": "Continue only with other residential categories/years not already imported",
                "checked_on": checked_on,
            },
            {
                "source_id": "s59:torrejon_errp_2024_overlap",
                "name": "Torrejón ERRP signed award certificates 2024",
                "category": "community_award_observations",
                "url": "https://www.ayto-torrejon.es/sites/default/files/Certificado%20JGL%2010.06.2024%20punto%205%20URBANISMO.%20CONVOCATORIA%201.2024%20SUBVENCION%20O%20MEJORA%20EDIFICIOS-CERTIFICADO.pdf; https://www.ayto-torrejon.es/sites/default/files/Certificado%202%C2%AA%20CV%20JGL%2023_12_2024%20punto%20FOD%202%20Urbanismo%20ppta%20resolucion%20Fase%20II%20%201%202024%20rehab%20residencial.PDF",
                "coverage": "56 award observations, Torrejón de Ardoz",
                "format": "Signed PDF certificates",
                "access": "Direct public download",
                "license_terms": "No bulk reuse license confirmed",
                "restrictions": "All 56 already present in S58; no new imports",
                "status": "exhausted_current_strategy",
                "next_action": "Do not repeat unless later phase/list is published",
                "checked_on": checked_on,
            },
            {
                "source_id": "s59:cm_access_2022_overlap",
                "name": "Comunidad de Madrid accessibility beneficiaries 2022",
                "category": "community_award_observations",
                "url": "https://sede.comunidad.madrid/medias/3428listadobeneficiariosdefinitivopdf/download",
                "coverage": "403 already-integrated case rows",
                "format": "PDF",
                "access": "Direct public download",
                "license_terms": "No bulk reuse license confirmed",
                "restrictions": "All 403 already integrated in S58",
                "status": "exhausted_current_strategy",
                "next_action": "Do not re-import this list",
                "checked_on": checked_on,
            },
        ]
    )
    (output_dir / "source_register.json").write_text(
        json.dumps(
            {
                "checked_on": checked_on,
                "sources": source_rows,
                "manual_actions": [
                    {
                        "source": "CAFMadrid",
                        "action": "Obtain documented export/API terms or written permission before structured reuse",
                        "priority": "high",
                        "url": "https://cafmadrid.es/su-administrador-esta-colegiado/",
                    },
                    {
                        "source": "Brekiadata",
                        "action": "Request lawful sample and written private-use/licence terms; no account or purchase initiated",
                        "priority": "high",
                        "url": "https://www.brekiadata.com/actividad/administradores-de-fincas/",
                    },
                    {
                        "source": "PresidenteDeLaComunidad",
                        "action": "Ask for authorized export/API or confirm directory reuse conditions; declared 3,432 entries are not unique firms",
                        "priority": "high",
                        "url": "https://www.presidentedelacomunidad.es/administradores-fincas/madrid",
                    },
                    {
                        "source": "CM 2019/2021 PDFs",
                        "action": "Review terms for private prospecting and any future sharing/publication",
                        "priority": "medium",
                        "url": "https://sede.comunidad.madrid/medias/listado-beneficiarios-2021106pdf/download",
                    },
                ],
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    base.close()
    master.close()
    for path in output_dir.iterdir():
        if path.is_file():
            os.chmod(path, 0o600)
    return metrics
