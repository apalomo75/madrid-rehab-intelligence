"""Consolidate Session 53 zone prospects against S51 evidence, privately."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import sqlite3
from datetime import date
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
PRIVATE = ROOT / "data/private/session_53"
MASTER = PRIVATE / "master_session53.sqlite"
S51_DB = ROOT / "data/private/session_51/master_06.sqlite"
BOUNDARIES = ROOT / "data/processed/geography/session_35_01/assignments.parquet"
S52_AREAS = ROOT / "data/private/session_52/prospecting_priority_areas.json"
OUT = ROOT / "reports/session_53"
CHECKED = date(2026, 12, 2).isoformat()

AREAS = [
    (
        "neighborhood:172",
        "San Cristóbal de los Ángeles",
        "A",
        "exact_official_neighborhood_context; aid perimeter narrower",
    ),
    (
        "program_area:fuencarral_pd_santa_ana",
        "Poblado Dirigido de Fuencarral-Santa Ana",
        "A",
        "specific_program_area; no barrio boundary crosswalk",
    ),
    (
        "program_area:puerto_chico",
        "Puerto Chico",
        "A",
        "specific_program_area; Aluche is broad context only",
    ),
    (
        "neighborhood:121",
        "Orcasitas",
        "B",
        "official_neighborhood; includes smaller historic program areas",
    ),
    ("neighborhood:104", "Aluche", "B", "official_neighborhood; Puerto Chico boundary not mapped"),
    (
        "neighborhood:086",
        "Valverde",
        "B",
        "official_neighborhood; Fuencarral programme boundary not mapped",
    ),
    ("neighborhood:164", "Pinar del Rey", "B", "official_neighborhood"),
    ("neighborhood:084", "Pilar", "B", "official_neighborhood"),
    ("neighborhood:203", "Amposta", "C", "official_neighborhood"),
    ("neighborhood:145", "Fontarrón", "C", "official_neighborhood"),
    ("neighborhood:146", "Vinateros", "C", "official_neighborhood"),
]
AREA_BY_CODE = {
    "172": ("neighborhood:172", "San Cristóbal de los Ángeles"),
    "121": ("neighborhood:121", "Orcasitas"),
    "104": ("neighborhood:104", "Aluche"),
    "086": ("neighborhood:086", "Valverde"),
    "164": ("neighborhood:164", "Pinar del Rey"),
    "084": ("neighborhood:084", "Pilar"),
    "203": ("neighborhood:203", "Amposta"),
    "145": ("neighborhood:145", "Fontarrón"),
    "146": ("neighborhood:146", "Vinateros"),
}


def load_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def stable_id(prefix: str, *parts: str) -> str:
    digest = hashlib.sha256("|".join(parts).encode()).hexdigest()[:20]
    return f"{prefix}:{digest}"


def _scalar(value: Any) -> str | None:
    if value is None:
        return None
    if isinstance(value, (list, tuple)):
        return "; ".join(str(v) for v in value if v)
    return str(value)


def collect_communities(db_path: Path, assignments_path: Path) -> list[dict[str, Any]]:
    import pandas as pd

    assignments = pd.read_parquet(assignments_path)
    assigned = {
        row["parcel_ref14"]: (
            str(row["neighborhood_code"]).zfill(3),
            str(row["district_code"]).zfill(2),
        )
        for row in assignments.to_dict("records")
        if row.get("status") == "assigned"
    }
    con = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    result: dict[str, dict[str, Any]] = {}
    query = """
        SELECT r.from_id AS nif, r.to_id AS property_id, p.label AS address,
               p.cadastral_reference AS parcel_ref, r.source, r.source_id,
               r.url AS source_url, r.checked_on, r.quality
        FROM relation r JOIN property p ON p.id=r.to_id
        WHERE r.type='community_property' AND r.quality='confirmed_parcel'
    """
    for row in con.execute(query):
        cp = row["parcel_ref"]
        territorial = assigned.get(cp)
        if not territorial:
            continue
        neighborhood_code, district_code = territorial
        area = AREA_BY_CODE.get(neighborhood_code)
        if not area:
            continue
        area_id, area_name = area
        item = result.setdefault(
            row["nif"],
            {
                "prospect_id": stable_id("community", row["nif"]),
                "nif": row["nif"],
                "name": None,
                "entity_type": "community_of_owners",
                "area_id": area_id,
                "area_name": area_name,
                "territorial_relationship": "confirmed_parcel_assigned_to_official_neighborhood",
                "territorial_precision": "parcel/neighborhood correspondence; not physical building confirmation",
                "address_status": "no street address is inferred from parcel reference; direct award-address observations are separate",
                "award_address_observations": [],
                "parcel_refs": [],
                "evidence": [],
                "award_observations": [],
                "bdns_grants": [],
                "checked_on": CHECKED,
                "reuse_scope": "private analytical use; source redistribution rights not assessed for reuse",
            },
        )
        if cp and cp not in item["parcel_refs"]:
            item["parcel_refs"].append(cp)
        evidence = {
            k: row[k]
            for k in (
                "property_id",
                "parcel_ref",
                "source",
                "source_id",
                "source_url",
                "checked_on",
                "quality",
            )
        }
        if evidence not in item["evidence"]:
            item["evidence"].append(evidence)

    # Add official beneficiary/award observations and canonical grant IDs only to the same NIF.
    for nif, item in result.items():
        community = con.execute("SELECT name FROM community WHERE nif=?", (nif,)).fetchone()
        item["name"] = community["name"] if community else None
        item["award_observations"] = [
            dict(r)
            for r in con.execute(
                "SELECT record_id,source_record_id,source_key,source_year,program,address,amount_cents,expediente_id,source_url,checked_on FROM session51_award WHERE nif=? ORDER BY source_year,source_key,source_record_id",
                (nif,),
            )
        ]
        item["award_address_observations"] = [
            {
                "address_as_published": award["address"],
                "year": award["source_year"],
                "program": award["program"],
                "expediente_id": award["expediente_id"],
                "source_url": award["source_url"],
                "note": "source-level award address; not automatically asserted as same parcel as the other grant relationship",
            }
            for award in item["award_observations"]
            if award.get("address")
        ]
        item["bdns_grants"] = [
            {
                "grant_id": r[0],
                "quality": r[1],
                "source": r[2],
                "source_id": r[3],
                "url": r[4],
                "checked_on": r[5],
            }
            for r in con.execute(
                "SELECT to_id,quality,source,source_id,url,checked_on FROM relation WHERE type='community_grant' AND from_id=? AND to_id LIKE 'bdns:%'",
                (nif,),
            )
        ]
        parcel_set = set(item["parcel_refs"])
        links: dict[tuple[str, str], dict[str, Any]] = {}
        for grant in con.execute(
            "SELECT to_id FROM relation WHERE type='community_grant' AND from_id=? AND to_id LIKE 'bdns:%'",
            (nif,),
        ):
            for matched in con.execute(
                """
                SELECT r.to_id AS property_id,p.cadastral_reference,r.source,r.source_id,r.url,r.checked_on,r.quality
                FROM relation r JOIN property p ON p.id=r.to_id
                WHERE r.type='grant_property' AND r.from_id=? AND p.cadastral_reference IS NOT NULL
                  AND r.quality='confirmed_parcel'
            """,
                (grant["to_id"],),
            ):
                if matched["cadastral_reference"] not in parcel_set:
                    continue
                key = (grant["to_id"], matched["cadastral_reference"])
                observations = [
                    dict(x)
                    for x in con.execute(
                        "SELECT source,source_id,call_id,amount_cents,granted_on,state,amount_kind FROM grant_observation WHERE grant_id=? AND nif=?",
                        (grant["to_id"], nif),
                    )
                ]
                links[key] = {
                    "grant_id": grant["to_id"],
                    "nif": nif,
                    "property_id": matched["property_id"],
                    "parcel_ref": matched["cadastral_reference"],
                    "source": matched["source"],
                    "source_record_id": matched["source_id"],
                    "source_url": matched["url"],
                    "checked_on": matched["checked_on"],
                    "quality": matched["quality"],
                    "grant_observations": observations,
                    "interpretation": "same canonical grant is linked to community NIF and same confirmed parcel; no proof of payment/completed work",
                }
        item["bdns_parcel_confirmed_links"] = list(links.values())
    con.close()
    return sorted(result.values(), key=lambda x: (x["area_name"], x["nif"]))


def existing_professionals(db_path: Path) -> dict[str, Any]:
    con = sqlite3.connect(f"file:{db_path.resolve()}?mode=ro", uri=True)
    con.row_factory = sqlite3.Row
    result: dict[str, Any] = {
        area_id: {"administrators": [], "rehabilitators": [], "projects": []}
        for area_id, *_ in AREAS
    }
    # Only projects that explicitly name one of the target areas in the source URL/record.
    target_tokens = {
        "neighborhood:104": ("aluche",),
        "neighborhood:121": ("orcasitas",),
    }
    for row in con.execute("""
        SELECT r.type,r.from_id,p.name,p.legal_name,p.company_tax_id,p.address,p.phone,p.email,p.website,
               pr.label AS project_label,r.quality,r.url,r.checked_on,r.occurred_on
        FROM relation r JOIN project pr ON pr.id=r.to_id
        JOIN professional p ON p.id=r.from_id
        WHERE r.type LIKE 'contractor_project:%'
    """):
        text = f"{row['project_label']} {row['url']}".lower()
        for area_id, tokens in target_tokens.items():
            if any(token in text for token in tokens):
                result[area_id]["projects"].append(
                    {
                        "professional_id": row["from_id"],
                        "company": row["name"],
                        "project": row["project_label"],
                        "relationship_type": row["type"],
                        "status": row["quality"],
                        "date": row["occurred_on"],
                        "source_url": row["url"],
                        "checked_on": row["checked_on"],
                        "evidence_note": "source names area; not necessarily a specific completed contract unless stated",
                    }
                )
    con.close()
    return result


def create_session_tables(db_path: Path) -> None:
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=ON")
    con.executescript("""
        CREATE TABLE IF NOT EXISTS session53_area(
          area_id TEXT PRIMARY KEY, area_name TEXT NOT NULL, group_code TEXT NOT NULL,
          boundary_precision TEXT NOT NULL, evidence_json TEXT NOT NULL, checked_on TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS session53_prospect(
          prospect_id TEXT PRIMARY KEY, entity_type TEXT NOT NULL, canonical_id TEXT,
          display_name TEXT NOT NULL, area_id TEXT, status TEXT NOT NULL,
          relationship_type TEXT NOT NULL, quality TEXT NOT NULL, source_url TEXT,
          checked_on TEXT NOT NULL, payload_json TEXT NOT NULL,
          FOREIGN KEY(area_id) REFERENCES session53_area(area_id)
        );
        CREATE TABLE IF NOT EXISTS session53_prospect_evidence(
          evidence_id TEXT PRIMARY KEY, prospect_id TEXT NOT NULL,
          source_url TEXT NOT NULL, source_date TEXT, evidence_type TEXT NOT NULL,
          evidence_text TEXT NOT NULL,
          FOREIGN KEY(prospect_id) REFERENCES session53_prospect(prospect_id)
        );
        CREATE TABLE IF NOT EXISTS session53_metrics(
          metric_name TEXT PRIMARY KEY, metric_value TEXT NOT NULL
        );
    """)
    for area_id, name, group, precision in AREAS:
        con.execute(
            "INSERT OR REPLACE INTO session53_area VALUES (?,?,?,?,?,?)",
            (area_id, name, group, precision, "{}", CHECKED),
        )
    con.commit()
    con.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--master", type=Path, default=MASTER)
    parser.add_argument("--s51-master", type=Path, default=S51_DB)
    parser.add_argument("--out-dir", type=Path, default=OUT)
    args = parser.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    communities = collect_communities(args.s51_master, BOUNDARIES)
    professionals = existing_professionals(args.s51_master)
    (PRIVATE / "community_evidence.json").write_text(
        json.dumps(
            {"checked_on": CHECKED, "source_master": "S51 read-only", "communities": communities},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    create_session_tables(args.master)
    _integrate_agent_results(args.master)
    _integrate_communities(args.master, communities)
    _integrate_admin_entities(args.master)
    _integrate_projects(args.master)
    summary = _summary(args.s51_master, args.master, communities, professionals)
    with (args.out_dir / "territorial_prospecting_summary.csv").open(
        "w", encoding="utf-8-sig", newline=""
    ) as handle:
        writer = csv.DictWriter(handle, fieldnames=list(summary[0]) if summary else [])
        writer.writeheader()
        writer.writerows(summary)
    (PRIVATE / "prospects.json").write_text(
        json.dumps(
            {
                "checked_on": CHECKED,
                "scope": "private, evidence ranked not propensity score",
                "areas": AREAS,
                "territorial_evidence_from_s52": [
                    item
                    for item in load_json(S52_AREAS).get("areas", [])
                    if item.get("territory_id")
                    in {area[0] for area in AREAS if area[0].startswith("neighborhood:")}
                ],
                "program_area_funding_notes": [
                    {
                        "territory_id": "program_area:fuencarral_pd_santa_ana",
                        "name": "Poblado Dirigido de Fuencarral-Santa Ana",
                        "status": "closed_call_execution_allocation_2027",
                        "annual_allocation_eur": 500000,
                        "new_applications_2027": False,
                        "eligibility_note": "Exact programme perimeter; not inferred from Valverde or another surrounding barrio.",
                        "source_url": "https://bocm.es/boletin/CM_Orden_BOCM/2026/06/15/BOCM-20260615-44.PDF",
                    },
                    {
                        "territory_id": "program_area:puerto_chico",
                        "name": "Puerto Chico",
                        "status": "closed_call_execution_allocation_2027",
                        "annual_allocation_eur": 500000,
                        "new_applications_2027": False,
                        "eligibility_note": "Exact programme perimeter; Aluche is context only.",
                        "source_url": "https://bocm.es/boletin/CM_Orden_BOCM/2026/06/15/BOCM-20260615-44.PDF",
                    },
                    {
                        "territory_id": "program_area:san_cristobal_transforma",
                        "name": "San Cristóbal de los Ángeles — Plan Transforma tu Barrio",
                        "status": "closed_call_execution_allocation_2027",
                        "annual_allocation_eur": 500000,
                        "new_applications_2027": False,
                        "eligibility_note": "Exact programme perimeter; barrio prospecting is contextual only.",
                        "source_url": "https://bocm.es/boletin/CM_Orden_BOCM/2026/06/15/BOCM-20260615-44.PDF",
                    },
                ],
                "community_prospects": communities,
                "professional_projects_existing": professionals,
                "agent_records": _load_agent_records(),
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (args.out_dir / "metrics.json").write_text(
        json.dumps(
            _metrics(args.s51_master, args.master, communities, summary),
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    _source_register()
    con = sqlite3.connect(args.master)
    con.execute(
        "INSERT OR REPLACE INTO session53_metrics VALUES (?,?)",
        ("latest", json.dumps(_metrics(args.s51_master, args.master, communities, summary))),
    )
    con.commit()
    print(
        json.dumps(
            _metrics(args.s51_master, args.master, communities, summary),
            ensure_ascii=False,
            indent=2,
        )
    )
    con.close()


def _load_agent_records() -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    area_names = {name.casefold(): area_id for area_id, name, *_ in AREAS}
    area_names.update(
        {
            "san cristóbal": "neighborhood:172",
            "san cristobal": "neighborhood:172",
            "poblado dirigido de fuencarral": "program_area:fuencarral_pd_santa_ana",
            "poblado dirigido de fuencarral-santa ana": "program_area:fuencarral_pd_santa_ana",
            "puerto chico (aluche)": "program_area:puerto_chico",
            "poblado dirigido de orcasitas": "neighborhood:121",
        }
    )

    def area_for(name: str) -> str | None:
        return area_names.get(name.strip().casefold())

    path = PRIVATE / "admins_ab/records.json"
    if path.exists():
        payload = load_json(path)
        for row in payload.get("records", []):
            name = row.get("name") or ""
            if not name or name.startswith("Administradores con servicio declarado"):
                continue
            for zone in row.get("target_zones", []):
                area_id = area_for(zone)
                if not area_id:
                    continue
                relation_type = row.get("relation_tier", "unknown")
                status = "existing_enriched" if row.get("new_vs_s51") is False else "new_verified"
                if "candidate" in relation_type:
                    status = "candidate_pending"
                if "lozano" in name.casefold():
                    status = "candidate_pending"
                records.append(
                    {
                        "source_record_id": f"admins_ab:{name}:{zone}",
                        "entity_type": "administrator",
                        "name": name,
                        "legal_name": row.get("legal_name"),
                        "company_tax_id": row.get("cif"),
                        "website": row.get("website"),
                        "phone": row.get("phone"),
                        "email": row.get("email"),
                        "address": row.get("office_address"),
                        "area_id": area_id,
                        "area_name": zone,
                        "territorial_relationship": relation_type,
                        "status": status,
                        "quality": row.get("confidence"),
                        "source_urls": row.get("evidence_urls", []),
                        "evidence": row.get("evidence"),
                        "checked_on": row.get("checked_on"),
                        "reuse_scope": "private_reference; no redistribution licence confirmed",
                        "entity_verified": status == "new_verified",
                        "canonical_entity": {
                            "name": name,
                            "legal_name": row.get("legal_name"),
                            "company_tax_id": row.get("cif"),
                            "address": row.get("office_address"),
                            "postal_code": None,
                            "phone": row.get("phone"),
                            "email": row.get("email"),
                            "website": row.get("website"),
                            "services": ["administración de comunidades"],
                        },
                    }
                )

    path = PRIVATE / "admins_c/administrators.json"
    if path.exists():
        payload = load_json(path)
        for row in payload.get("records", []):
            name = row.get("entity_name") or ""
            if not name:
                continue
            office = row.get("office") or {}
            contacts = row.get("contacts") or {}
            status = (
                "existing_enriched"
                if row.get("entity_status", "").startswith("existing")
                else (
                    "new_verified"
                    if row.get("entity_status") == "verified_administrator_business"
                    else "candidate_pending"
                )
            )
            relations = row.get("territorial_relations") or []
            linked = False
            office_location_quality = str(office.get("location_quality") or "")
            canonical_address = (
                None
                if any(
                    token in office_location_quality
                    for token in ("candidate", "historical", "unconfirmed", "uncorroborated")
                )
                else office.get("address")
            )
            for relation in relations:
                zone = str(relation.get("territory") or "")
                area_id = area_for(zone)
                rel_type = str(relation.get("relation") or "unknown")
                if not area_id or area_id == "program_area:puerto_chico" and zone != "Puerto Chico":
                    continue
                territorial_status = status
                if any(token in rel_type for token in ("candidate", "historical")):
                    territorial_status = "candidate_pending"
                records.append(
                    {
                        "source_record_id": f"admins_c:{row.get('record_id')}:{zone}",
                        "entity_type": "administrator",
                        "name": name,
                        "canonical_id": row.get("entity_id_s51"),
                        "legal_name": row.get("legal_name"),
                        "company_tax_id": row.get("cif"),
                        "website": contacts.get("website"),
                        "phone": _scalar(contacts.get("phone")),
                        "email": _scalar(contacts.get("email")),
                        "address": office.get("address")
                        or office.get("address_candidate")
                        or office.get("address_s51"),
                        "area_id": area_id,
                        "area_name": zone,
                        "territorial_relationship": rel_type,
                        "status": territorial_status,
                        "quality": row.get("evidence_quality"),
                        "source_urls": row.get("source_urls") or [relation.get("source_url")]
                        if relation.get("source_url")
                        else row.get("source_urls", []),
                        "evidence": relation.get("evidence"),
                        "checked_on": row.get("checked_on"),
                        "reuse_scope": row.get("reuse") or "private reference; terms not verified",
                        "entity_verified": row.get("entity_status")
                        == "verified_administrator_business",
                        "canonical_entity": {
                            "name": name,
                            "legal_name": row.get("legal_name"),
                            "company_tax_id": row.get("cif"),
                            "address": canonical_address,
                            "postal_code": office.get("postal_code"),
                            "phone": _scalar(contacts.get("phone")),
                            "email": _scalar(contacts.get("email")),
                            "website": contacts.get("website"),
                            "services": ["administración de comunidades"],
                        },
                    }
                )
                linked = True
            # Keep verified administrator entities with broad/unknown service as unscoped profiles.
            if not linked and status == "new_verified":
                records.append(
                    {
                        "source_record_id": f"admins_c:{row.get('record_id')}:unscoped",
                        "entity_type": "administrator",
                        "name": name,
                        "legal_name": row.get("legal_name"),
                        "company_tax_id": row.get("cif"),
                        "website": contacts.get("website"),
                        "phone": _scalar(contacts.get("phone")),
                        "email": _scalar(contacts.get("email")),
                        "address": office.get("address"),
                        "area_id": None,
                        "area_name": None,
                        "territorial_relationship": "service_area_or_local_office_not_confirmed_in_target_zone",
                        "status": status,
                        "quality": row.get("evidence_quality"),
                        "source_urls": row.get("source_urls", []),
                        "evidence": "verified administrator business; no target-zone relationship asserted",
                        "checked_on": row.get("checked_on"),
                        "reuse_scope": row.get("reuse"),
                        "entity_verified": True,
                        "canonical_entity": {
                            "name": name,
                            "legal_name": row.get("legal_name"),
                            "company_tax_id": row.get("cif"),
                            "address": canonical_address,
                            "postal_code": office.get("postal_code"),
                            "phone": _scalar(contacts.get("phone")),
                            "email": _scalar(contacts.get("email")),
                            "website": contacts.get("website"),
                            "services": ["administración de comunidades"],
                        },
                    }
                )

    rehab_path = PRIVATE / "rehabilitators/results.json"
    if rehab_path.exists():
        payload = load_json(rehab_path)
        id_map: dict[str, str] = {}
        for row in payload.get("entities", []):
            role = row.get("role")
            if role != "rehabilitation_contractor" and not str(role).startswith(
                "existing_s51_rehabilitation"
            ):
                continue
            name = row.get("name") or ""
            if not name:
                continue
            status = "existing_enriched" if str(role).startswith("existing_s51") else "new_verified"
            tid = f"professional:{row.get('entity_id')}"
            id_map[row.get("entity_id")] = tid
            relations = row.get("territorial_relationship") or {}
            zones = relations.get("areas") or []
            if not zones:
                records.append(
                    {
                        "source_record_id": f"rehab:{row.get('entity_id')}:unscoped",
                        "entity_type": "rehabilitator",
                        "name": name,
                        "canonical_id": row.get("entity_id"),
                        "legal_name": row.get("legal_name"),
                        "company_tax_id": row.get("tax_id"),
                        "website": row.get("website"),
                        "phone": _scalar(row.get("phone")),
                        "email": _scalar(row.get("email")),
                        "address": (row.get("office") or {}).get("address"),
                        "area_id": None,
                        "area_name": None,
                        "territorial_relationship": "no_target_area_relationship",
                        "status": status,
                        "quality": "company_or_association_activity_verified",
                        "source_urls": [x.get("url") for x in row.get("sources", [])],
                        "evidence": row.get("s51_match"),
                        "checked_on": payload.get("checked_on"),
                        "reuse_scope": row.get("re-use_limit"),
                        "entity_verified": True,
                        "canonical_entity": {
                            "name": name,
                            "legal_name": row.get("legal_name"),
                            "company_tax_id": row.get("tax_id"),
                            "address": (row.get("office") or {}).get("address"),
                            "postal_code": (row.get("office") or {}).get("postal_code"),
                            "phone": _scalar(row.get("phone")),
                            "email": _scalar(row.get("email")),
                            "website": row.get("website"),
                            "services": row.get("specialties", []),
                        },
                    }
                )
            for zone in zones:
                area_id = area_for(zone)
                if zone == "Poblado Dirigido de Fuencarral":
                    area_id = "program_area:fuencarral_pd_santa_ana"
                if not area_id:
                    continue
                records.append(
                    {
                        "source_record_id": f"rehab:{row.get('entity_id')}:{zone}",
                        "entity_type": "rehabilitator",
                        "name": name,
                        "canonical_id": row.get("s51_id") or row.get("entity_id"),
                        "legal_name": row.get("legal_name"),
                        "company_tax_id": row.get("tax_id"),
                        "website": row.get("website"),
                        "phone": _scalar(row.get("phone")),
                        "email": _scalar(row.get("email")),
                        "address": (row.get("office") or {}).get("address"),
                        "area_id": area_id,
                        "area_name": zone,
                        "territorial_relationship": relations.get(
                            "type", "documented_work_in_named_area"
                        ),
                        "status": status,
                        "quality": "area_specific_company_evidence; see attached work claim",
                        "source_urls": [x.get("url") for x in row.get("sources", [])],
                        "evidence": row.get("sources", [{}])[0].get("evidence"),
                        "checked_on": payload.get("checked_on"),
                        "reuse_scope": row.get("re-use_limit"),
                        "entity_verified": role == "rehabilitation_contractor",
                        "canonical_entity": {
                            "name": name,
                            "legal_name": row.get("legal_name"),
                            "company_tax_id": row.get("tax_id"),
                            "address": (row.get("office") or {}).get("address"),
                            "postal_code": (row.get("office") or {}).get("postal_code"),
                            "phone": _scalar(row.get("phone")),
                            "email": _scalar(row.get("email")),
                            "website": row.get("website"),
                            "services": row.get("specialties", []),
                        },
                    }
                )
        for work in payload.get("works", []):
            area_name = str(work.get("area") or "")
            area_id = area_for(area_name)
            if area_name.startswith("Poblado Dirigido de Fuencarral"):
                area_id = "program_area:fuencarral_pd_santa_ana"
            if area_name.startswith("Poblado Dirigido de Orcasitas"):
                area_id = "neighborhood:121"
            if area_name == "Puerto Chico (Aluche)":
                area_id = "program_area:puerto_chico"
            if not area_id:
                continue
            records.append(
                {
                    "source_record_id": f"work:{work.get('work_id')}",
                    "entity_type": "documented_project",
                    "name": str(work.get("work_id")),
                    "canonical_id": work.get("company_id"),
                    "area_id": area_id,
                    "area_name": area_name,
                    "territorial_relationship": "work_or_project_named_in_area",
                    "status": work.get("stage"),
                    "quality": work.get("quality"),
                    "source_urls": [work.get("evidence_url"), work.get("company_evidence_url")],
                    "project_class": "municipal_public_realm"
                    if work.get("responsible_entity")
                    else (
                        "neighborhood_engagement_not_construction"
                        if "initiative/engagement" in str(work.get("stage"))
                        else "development_not_community_rehabilitation"
                        if work.get("work_id", "").startswith("reaviva-")
                        else "residential_or_community_work_evidence"
                    ),
                    "company_source_id": work.get("company_id"),
                    "evidence": {
                        k: work.get(k)
                        for k in (
                            "address",
                            "community_or_buildings",
                            "work_scope",
                            "stage",
                            "budget_eur",
                            "contractor",
                        )
                    },
                    "checked_on": work.get("checked_on"),
                    "reuse_scope": "source-specific terms not verified; private analytical reference",
                }
            )
    # Exact duplicate evidence records are suppressed by source ID and area link.
    unique: dict[str, dict[str, Any]] = {}
    for row in records:
        key = stable_id(
            "prospect",
            row["entity_type"],
            str(row.get("website") or row.get("canonical_id") or row["name"]),
            str(row.get("area_id")),
            str(row.get("territorial_relationship")),
        )
        row["prospect_id"] = key
        prior = unique.get(key)
        if (
            not prior
            or row.get("status") == "new_verified"
            and prior.get("status") != "new_verified"
        ):
            unique[key] = row
    return list(unique.values())


def _integrate_agent_results(db_path: Path) -> None:
    con = sqlite3.connect(db_path)
    for record in _load_agent_records():
        role = str(record.get("entity_type") or record.get("role") or "").lower()
        if role not in {"administrator", "rehabilitator", "documented_project"}:
            continue
        entity_type = role
        name = str(
            record.get("name") or record.get("company") or record.get("commercial_name") or ""
        ).strip()
        if not name:
            continue
        area_name = str(record.get("area_name") or record.get("territory") or "")
        area_id = next((a[0] for a in AREAS if a[1].casefold() == area_name.casefold()), None)
        if not area_id and record.get("area_id"):
            area_id = str(record["area_id"])
        if (
            area_id
            and not con.execute(
                "SELECT 1 FROM session53_area WHERE area_id=?", (area_id,)
            ).fetchone()
        ):
            area_id = None
        prospect_id = str(
            record.get("prospect_id")
            or stable_id(entity_type, name, str(record.get("website") or record.get("url") or ""))
        )
        evidence_urls = record.get("source_urls") or [
            record.get("source_url") or record.get("url") or record.get("website")
        ]
        evidence_urls = [str(url) for url in evidence_urls if url]
        evidence_url = evidence_urls[0] if evidence_urls else ""
        checked_on = str(record.get("checked_on") or CHECKED)
        relationship_type = str(
            record.get("territorial_relationship") or record.get("relation_type") or "unknown"
        )
        quality = str(
            record.get("evidence_quality") or record.get("quality") or "candidate_unverified"
        )
        status = str(record.get("status") or "new_candidate")
        con.execute(
            """INSERT OR REPLACE INTO session53_prospect
          (prospect_id,entity_type,canonical_id,display_name,area_id,status,relationship_type,quality,source_url,checked_on,payload_json)
          VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                prospect_id,
                entity_type,
                record.get("canonical_id"),
                name,
                area_id,
                status,
                relationship_type,
                quality,
                evidence_url,
                checked_on,
                json.dumps(record, ensure_ascii=False),
            ),
        )
        for url in evidence_urls:
            con.execute(
                "INSERT OR REPLACE INTO session53_prospect_evidence VALUES (?,?,?,?,?,?)",
                (
                    stable_id("evidence", prospect_id, url),
                    prospect_id,
                    url,
                    record.get("source_date") or checked_on,
                    "professional_or_project_evidence",
                    str(record.get("evidence") or record.get("claim") or "source record"),
                ),
            )
        if (
            entity_type in {"administrator", "rehabilitator"}
            and record.get("entity_verified")
            and record.get("canonical_entity")
        ):
            entity = record["canonical_entity"]
            exists = None
            if entity.get("website"):
                from urllib.parse import urlparse

                domain = urlparse(entity["website"]).netloc.casefold().removeprefix("www.")
                for existing in con.execute(
                    "SELECT id,website FROM professional WHERE website<>''"
                ):
                    existing_domain = (
                        urlparse(existing[1]).netloc.casefold().removeprefix("www.")
                        if existing[1]
                        else ""
                    )
                    if domain and existing_domain == domain:
                        exists = (existing[0],)
                        break
            if not exists:
                exists = con.execute(
                    "SELECT id FROM professional WHERE lower(name)=lower(?) LIMIT 1",
                    (entity["name"],),
                ).fetchone()
            canonical_id = (
                exists[0]
                if exists
                else stable_id("s53-" + entity_type, entity.get("website") or entity["name"])
            )
            if not exists:
                con.execute(
                    "INSERT INTO professional VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        canonical_id,
                        "administrator" if entity_type == "administrator" else "contractor",
                        entity["name"],
                        entity.get("legal_name"),
                        entity.get("company_tax_id"),
                        entity.get("address"),
                        entity.get("postal_code"),
                        entity.get("phone"),
                        entity.get("email"),
                        entity.get("website") or "",
                        json.dumps(entity.get("services") or [], ensure_ascii=False),
                    ),
                )
            con.execute(
                "UPDATE session53_prospect SET canonical_id=? WHERE prospect_id=?",
                (canonical_id, prospect_id),
            )
            # Canonical entity evidence and its distinct territory relation have source provenance.
            if evidence_url:
                source_id = stable_id("profile", canonical_id, evidence_url)
                con.execute(
                    "INSERT OR IGNORE INTO observation VALUES (?,?,?,?,?,?,?,?,?)",
                    (
                        "session53_professional_review",
                        source_id,
                        "professional_profile",
                        canonical_id,
                        evidence_url,
                        checked_on,
                        checked_on,
                        "private_internal_reference; verify redistribution terms",
                        json.dumps(record, ensure_ascii=False),
                    ),
                )
                if area_id:
                    link_type = (
                        "professional_territory:declared_service"
                        if "service" in relationship_type
                        else "professional_territory:office"
                    )
                    con.execute(
                        "INSERT OR IGNORE INTO relation VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (
                            link_type,
                            canonical_id,
                            area_id,
                            quality,
                            "session53_professional_review",
                            source_id,
                            "professional_profile",
                            evidence_url,
                            checked_on,
                            None,
                        ),
                    )
        elif entity_type == "documented_project" and record.get("company_source_id"):
            source_company_id = record["company_source_id"]
            entity_payload = next(
                (
                    e
                    for e in load_json(PRIVATE / "rehabilitators/results.json").get("entities", [])
                    if e.get("entity_id") == source_company_id
                ),
                None,
            )
            if entity_payload:
                found = con.execute(
                    "SELECT id FROM professional WHERE lower(name)=lower(?) LIMIT 1",
                    (entity_payload.get("name"),),
                ).fetchone()
                if found:
                    con.execute(
                        "UPDATE session53_prospect SET canonical_id=? WHERE prospect_id=?",
                        (found[0], prospect_id),
                    )
        elif entity_type in {"administrator", "rehabilitator"}:
            canonical_id = record.get("canonical_id")
            if not canonical_id:
                entity = record.get("canonical_entity") or {}
                if entity.get("website"):
                    from urllib.parse import urlparse

                    domain = urlparse(entity["website"]).netloc.casefold().removeprefix("www.")
                    for existing in con.execute(
                        "SELECT id,website FROM professional WHERE website<>''"
                    ):
                        old_domain = (
                            urlparse(existing[1]).netloc.casefold().removeprefix("www.")
                            if existing[1]
                            else ""
                        )
                        if domain and old_domain == domain:
                            canonical_id = existing[0]
                            break
                if not canonical_id and name:
                    match = con.execute(
                        "SELECT id FROM professional WHERE lower(name)=lower(?) LIMIT 1", (name,)
                    ).fetchone()
                    canonical_id = match[0] if match else None
            if canonical_id:
                con.execute(
                    "UPDATE session53_prospect SET canonical_id=? WHERE prospect_id=?",
                    (canonical_id, prospect_id),
                )
                if status == "existing_enriched" and area_id and evidence_url:
                    source_id = stable_id("profile", canonical_id, evidence_url)
                    con.execute(
                        "INSERT OR IGNORE INTO observation VALUES (?,?,?,?,?,?,?,?,?)",
                        (
                            "session53_professional_review",
                            source_id,
                            "professional_profile",
                            canonical_id,
                            evidence_url,
                            checked_on,
                            checked_on,
                            "private_internal_reference; verify redistribution terms",
                            json.dumps(record, ensure_ascii=False),
                        ),
                    )
                    link_type = (
                        "professional_territory:declared_service"
                        if "service" in relationship_type
                        else "professional_territory:office"
                    )
                    con.execute(
                        "INSERT OR IGNORE INTO relation VALUES (?,?,?,?,?,?,?,?,?,?)",
                        (
                            link_type,
                            canonical_id,
                            area_id,
                            quality,
                            "session53_professional_review",
                            source_id,
                            "professional_profile",
                            evidence_url,
                            checked_on,
                            None,
                        ),
                    )
    con.commit()
    con.close()


def _integrate_communities(db_path: Path, communities: list[dict[str, Any]]) -> None:
    con = sqlite3.connect(db_path)
    for row in communities:
        row["canonical_bdns_grants"] = row.get("bdns_grants", [])
        row["area_context"] = row["area_name"]
        row["territorial_quality"] = row["territorial_precision"]
        prospect_id = row["prospect_id"]
        con.execute(
            """INSERT OR REPLACE INTO session53_prospect
          (prospect_id,entity_type,canonical_id,display_name,area_id,status,relationship_type,quality,source_url,checked_on,payload_json)
          VALUES (?,?,?,?,?,?,?,?,?,?,?)""",
            (
                prospect_id,
                "community",
                row["nif"],
                row.get("name") or row["nif"],
                row["area_id"],
                "existing_S51_community_with_confirmed_parcel",
                row["territorial_relationship"],
                row["territorial_quality"],
                row["evidence"][0]["source_url"],
                CHECKED,
                json.dumps(row, ensure_ascii=False),
            ),
        )
        for evidence in row["evidence"]:
            con.execute(
                "INSERT OR REPLACE INTO session53_prospect_evidence VALUES (?,?,?,?,?,?)",
                (
                    stable_id(
                        "community-evidence",
                        prospect_id,
                        evidence["source_url"],
                        evidence["source_id"],
                    ),
                    prospect_id,
                    evidence["source_url"],
                    evidence["checked_on"],
                    "official_award_or_parcel_relation",
                    json.dumps(evidence, ensure_ascii=False),
                ),
            )
        for link in row.get("bdns_parcel_confirmed_links", []):
            con.execute(
                "INSERT OR REPLACE INTO session53_prospect_evidence VALUES (?,?,?,?,?,?)",
                (
                    stable_id(
                        "community-bdns-parcel",
                        prospect_id,
                        link.get("grant_id", ""),
                        link.get("property_id", ""),
                    ),
                    prospect_id,
                    link.get("beneficiary_url")
                    or link.get("property_url")
                    or "https://www.infosubvenciones.es/bdnstrans/GE/es/concesiones/consulta",
                    link.get("property_checked"),
                    "same_canonical_grant_nif_and_confirmed_parcel",
                    json.dumps(link, ensure_ascii=False),
                ),
            )
    con.commit()
    con.close()


def _integrate_admin_entities(db_path: Path) -> None:
    import re
    import unicodedata

    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=ON")
    profiles = list(
        con.execute(
            "SELECT id,name,legal_name,company_tax_id,address,postal_code,phone,email,website,services_json FROM professional WHERE role='administrator' AND id LIKE 's53-administrator:%'"
        )
    )
    for profile in profiles:
        (
            professional_id,
            name,
            legal_name,
            tax_id,
            address,
            postal_code,
            phone,
            email,
            website,
            services,
        ) = profile
        desk_id = "desk:" + professional_id
        con.execute(
            "INSERT OR IGNORE INTO administrator_desk VALUES (?,?,?,?,?,?,?,?)",
            (
                desk_id,
                professional_id,
                name,
                "business_entity_form_not_classified",
                legal_name,
                tax_id,
                website,
                CHECKED,
            ),
        )
        payload_row = con.execute(
            "SELECT payload_json FROM session53_prospect WHERE canonical_id=? AND entity_type='administrator' ORDER BY area_id LIMIT 1",
            (professional_id,),
        ).fetchone()
        payload = json.loads(payload_row[0]) if payload_row else {}
        source_urls = payload.get("source_urls") or []
        source_url = source_urls[0] if source_urls else website
        for field, value in (
            ("phone", phone),
            ("email", email),
            ("website", website),
            ("legal_name", legal_name),
            ("tax_id", tax_id),
            ("services", services),
        ):
            if not value:
                continue
            con.execute(
                "INSERT OR IGNORE INTO administrator_observation VALUES (?,?,?,?,?,?,?)",
                (
                    desk_id,
                    stable_id("s53-admin-observation", professional_id, field),
                    field,
                    json.dumps(value, ensure_ascii=False),
                    source_url,
                    CHECKED,
                    "first_party_or_association_published; see evidence URL",
                ),
            )
        if address:
            normalized = (
                unicodedata.normalize("NFKD", address).encode("ascii", "ignore").decode().casefold()
            )
            address_key = re.sub(r"[^a-z0-9]+", " ", normalized).strip()
            existing_office = con.execute(
                "SELECT office_id FROM administrator_office WHERE address_key=?", (address_key,)
            ).fetchone()
            office_id = (
                existing_office[0] if existing_office else stable_id("office:s53", address_key)
            )
            if not existing_office:
                con.execute(
                    "INSERT OR IGNORE INTO property VALUES (?,?,?,?,?)",
                    (
                        office_id,
                        "administrator_office",
                        address,
                        "28079" if "madrid" in address.casefold() else None,
                        None,
                    ),
                )
                con.execute(
                    "INSERT OR IGNORE INTO administrator_office VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        office_id,
                        address_key,
                        address,
                        postal_code,
                        "28079" if "madrid" in address.casefold() else None,
                        None,
                        None,
                        None,
                        None,
                        CHECKED,
                        source_url,
                        None,
                        "published_office_address; no parcel geocode asserted",
                    ),
                )
            con.execute(
                "INSERT OR IGNORE INTO administrator_desk_office VALUES (?,?,?,?,?,?)",
                (
                    desk_id,
                    office_id,
                    stable_id("s53-office-link", professional_id, office_id),
                    "first_party_address" if source_url else "address_observed",
                    source_url,
                    CHECKED,
                ),
            )
    # Text service claims for both existing and newly added desks, never inferred from office location.
    for professional_id, desk_id, area_id, rel_type, rel_quality, rel_url in con.execute("""
        SELECT p.canonical_id,d.desk_id,p.area_id,p.relationship_type,p.quality,p.source_url
        FROM session53_prospect p JOIN administrator_desk d ON d.source_professional_id=p.canonical_id
        WHERE p.entity_type='administrator' AND p.area_id IS NOT NULL
    """).fetchall():
        if "service" not in str(rel_type):
            continue
        area_name = next((a[1] for a in AREAS if a[0] == area_id), area_id)
        service_id = stable_id("s53-service", professional_id, area_id, rel_url or "")
        con.execute(
            "INSERT OR IGNORE INTO administrator_service_area VALUES (?,?,?,?,?,?,?,?)",
            (
                service_id,
                desk_id,
                "text_only",
                area_name,
                None,
                rel_quality or "company_declared_service",
                rel_url or "",
                CHECKED,
            ),
        )
    con.commit()
    con.close()


def _integrate_projects(db_path: Path) -> None:
    con = sqlite3.connect(db_path)
    con.execute("PRAGMA foreign_keys=ON")
    rows = list(
        con.execute(
            "SELECT prospect_id,canonical_id,quality,source_url,checked_on,payload_json FROM session53_prospect WHERE entity_type='documented_project'"
        )
    )
    for prospect_id, company_id, quality, source_url, checked_on, payload_text in rows:
        payload = json.loads(payload_text)
        project_id = stable_id("project:s53", prospect_id)
        label = str(payload.get("name") or prospect_id)
        con.execute("INSERT OR IGNORE INTO project VALUES (?,?)", (project_id, label))
        evidence_url = (payload.get("source_urls") or [source_url])[0]
        if not evidence_url:
            continue
        source_id = stable_id("s53-project-source", project_id, evidence_url)
        con.execute(
            "INSERT OR IGNORE INTO observation VALUES (?,?,?,?,?,?,?,?,?)",
            (
                "session53_project_evidence",
                source_id,
                "project_evidence",
                project_id,
                evidence_url,
                checked_on,
                checked_on,
                "private_internal_reference; site-specific reuse terms not verified",
                payload_text,
            ),
        )
        project_class = payload.get("project_class")
        relation_type = None
        if project_class == "residential_or_community_work_evidence":
            relation_type = (
                "contractor_project:started_work"
                if "started" in str(payload.get("status", "")).casefold()
                else "contractor_project:documented_project"
            )
        elif project_class == "neighborhood_engagement_not_construction":
            relation_type = "contractor_project:initiative_engagement"
        if (
            company_id
            and relation_type
            and con.execute(
                "SELECT 1 FROM professional WHERE id=? AND role='contractor'", (company_id,)
            ).fetchone()
        ):
            con.execute(
                "INSERT OR IGNORE INTO relation VALUES (?,?,?,?,?,?,?,?,?,?)",
                (
                    relation_type,
                    company_id,
                    project_id,
                    quality or "documented",
                    "session53_project_evidence",
                    source_id,
                    "project_evidence",
                    evidence_url,
                    checked_on,
                    None,
                ),
            )
    con.commit()
    con.close()


def _summary(
    s51_db: Path, master: Path, communities: list[dict[str, Any]], projects: dict[str, Any]
) -> list[dict[str, Any]]:
    old = sqlite3.connect(f"file:{s51_db.resolve()}?mode=ro", uri=True)
    old.row_factory = sqlite3.Row
    new = sqlite3.connect(f"file:{master.resolve()}?mode=ro", uri=True)
    rows = []
    community_counts: dict[str, int] = {}
    for community in communities:
        community_counts[community["area_id"]] = community_counts.get(community["area_id"], 0) + 1
    s52 = load_json(S52_AREAS)
    area_reason = {item["territory_id"]: item for item in s52.get("areas", [])}
    for area_id, area_name, group, precision in AREAS:
        existed = old.execute(
            "SELECT count(*) FROM professional WHERE role='administrator'"
        ).fetchone()[0]
        rehab_existed = old.execute(
            "SELECT count(*) FROM professional WHERE role='contractor'"
        ).fetchone()[0]
        admin_rows = list(
            new.execute(
                "SELECT canonical_id,status,relationship_type,payload_json FROM session53_prospect WHERE area_id=? AND entity_type='administrator'",
                (area_id,),
            )
        )
        rehab_rows = list(
            new.execute(
                "SELECT canonical_id,status,relationship_type,payload_json FROM session53_prospect WHERE area_id=? AND entity_type='rehabilitator'",
                (area_id,),
            )
        )
        project_rows = list(
            new.execute(
                "SELECT prospect_id,canonical_id,status FROM session53_prospect WHERE area_id=? AND entity_type='documented_project'",
                (area_id,),
            )
        )

        def ids(rows: list[sqlite3.Row], status: str) -> set[str]:
            return {str(r[0]) for r in rows if r[1] == status and r[0]}

        new_admins = ids(admin_rows, "new_verified")
        existing_admins = ids(admin_rows, "existing_enriched")
        candidate_admins = ids(admin_rows, "candidate_pending")

        def ids_by_relation(rows: list[sqlite3.Row], status: str, token: str) -> set[str]:
            return {
                str(r[0]) for r in rows if r[1] == status and r[0] and token in str(r[2]).casefold()
            }

        new_admin_offices = ids_by_relation(admin_rows, "new_verified", "office")
        new_admin_services = ids_by_relation(admin_rows, "new_verified", "service")
        existing_admin_offices = ids_by_relation(admin_rows, "existing_enriched", "office")
        existing_admin_services = ids_by_relation(admin_rows, "existing_enriched", "service")
        new_rehab = ids(rehab_rows, "new_verified")
        existing_rehab = ids(rehab_rows, "existing_enriched")
        project_data = [
            json.loads(r[0])
            for r in new.execute(
                "SELECT payload_json FROM session53_prospect WHERE area_id=? AND entity_type='documented_project'",
                (area_id,),
            )
        ]
        projects_n = len(project_rows)
        private_work_n = sum(
            item.get("project_class") == "residential_or_community_work_evidence"
            for item in project_data
        )
        public_work_n = sum(
            item.get("project_class") == "municipal_public_realm" for item in project_data
        )
        bdns_grants = {
            link.get("grant_id")
            for community in communities
            if community["area_id"] == area_id
            for link in community.get("bdns_parcel_confirmed_links", [])
        }
        contact_ids = {
            str(r[0])
            for r in new.execute(
                "SELECT canonical_id FROM session53_prospect WHERE area_id=? AND entity_type IN ('administrator','rehabilitator') AND (json_extract(payload_json,'$.phone') IS NOT NULL OR json_extract(payload_json,'$.email') IS NOT NULL OR json_extract(payload_json,'$.website') IS NOT NULL)",
                (area_id,),
            )
            if r[0]
        }
        rows.append(
            {
                "area_id": area_id,
                "area": area_name,
                "group": group,
                "boundary_precision": precision,
                "administrators_existing_in_S51": len(existing_admins),
                "administrators_new_verified": len(new_admins),
                "administrators_new_with_office_in_area": len(new_admin_offices),
                "administrators_new_with_service_declared_in_area": len(new_admin_services),
                "administrators_existing_with_office_in_area": len(existing_admin_offices),
                "administrators_existing_with_service_declared_in_area": len(
                    existing_admin_services
                ),
                "administrators_candidate_or_area_link_unconfirmed": len(candidate_admins),
                "administrators_profiles_in_S51_total_not_zone_specific": existed,
                "rehabilitators_existing_with_zone_evidence": len(existing_rehab),
                "rehabilitators_new_verified": len(new_rehab),
                "rehabilitator_profiles_in_S51_total_not_zone_specific": rehab_existed,
                "community_nifs_with_confirmed_parcel_in_area": community_counts.get(area_id, 0),
                "community_nifs_with_same_grant_to_confirmed_parcel_BDNS": len(
                    {
                        c["nif"]
                        for c in communities
                        if c["area_id"] == area_id
                        for link in c.get("bdns_parcel_confirmed_links", [])
                        if link.get("grant_id")
                    }
                ),
                "unique_bdns_grants_linked_to_community_and_parcel": len(bdns_grants),
                "documented_project_or_area_evidence_records": projects_n,
                "private_residential_or_community_work_evidence_records": private_work_n,
                "municipal_public_realm_projects_not_private_building_work": public_work_n,
                "unique_professionals_with_published_contact_in_area": len(contact_ids),
                "funding_or_need_note": area_reason.get(area_id, {}).get("justification", []),
                "source_and_evidence_quality": "see private prospects.json and source URLs; territory links not inferred by proximity",
                "access_blockers": "see source_access_register.json; local evidence only",
            }
        )
    old.close()
    new.close()
    return rows


def _metrics(
    s51_db: Path, master: Path, communities: list[dict[str, Any]], summary: list[dict[str, Any]]
) -> dict[str, Any]:
    c = sqlite3.connect(f"file:{master.resolve()}?mode=ro", uri=True)
    totals = {
        role: c.execute("SELECT count(*) FROM professional WHERE role=?", (role,)).fetchone()[0]
        for role in ("administrator", "contractor")
    }
    new_profiles = {
        "administrator": c.execute(
            "SELECT count(*) FROM professional WHERE role='administrator' AND id LIKE 's53-administrator:%'"
        ).fetchone()[0],
        "rehabilitator": c.execute(
            "SELECT count(*) FROM professional WHERE role='contractor' AND id LIKE 's53-rehabilitator:%'"
        ).fetchone()[0],
    }
    candidate_count = c.execute(
        "SELECT count(DISTINCT prospect_id) FROM session53_prospect WHERE status='candidate_pending'"
    ).fetchone()[0]
    candidate_names = [
        r[0].casefold()
        for r in c.execute(
            "SELECT DISTINCT display_name FROM session53_prospect WHERE status='candidate_pending'"
        )
    ]
    candidate_keys = set()
    for name in candidate_names:
        compact = "".join(ch for ch in name if ch.isalnum())
        if "fincasley" in compact:
            candidate_keys.add("fincasley")
        elif "donate" in compact:
            candidate_keys.add("administracionesdonate")
        elif "lozano" in compact or "masipe" in compact:
            candidate_keys.add("lozanomasipe")
        else:
            candidate_keys.add(compact)
    new_desks = c.execute(
        "SELECT count(*) FROM administrator_desk WHERE desk_id LIKE 'desk:s53-administrator:%'"
    ).fetchone()[0]
    new_admin_area_entities = c.execute("""
        SELECT count(DISTINCT canonical_id) FROM session53_prospect
        WHERE entity_type='administrator' AND status='new_verified' AND area_id IS NOT NULL
    """).fetchone()[0]
    new_admin_area_links = c.execute("""
        SELECT count(*) FROM (
          SELECT DISTINCT canonical_id,area_id FROM session53_prospect
          WHERE entity_type='administrator' AND status='new_verified' AND area_id IS NOT NULL
        )
    """).fetchone()[0]
    new_admin_unconfirmed_area_entities = c.execute("""
        SELECT count(DISTINCT canonical_id) FROM session53_prospect
        WHERE entity_type='administrator' AND canonical_id LIKE 's53-administrator:%'
          AND status='candidate_pending'
    """).fetchone()[0]
    new_rehab_entities = c.execute("""
        SELECT count(DISTINCT canonical_id) FROM session53_prospect
        WHERE entity_type='rehabilitator' AND status='new_verified'
    """).fetchone()[0]
    admin_contact = c.execute("""
        SELECT count(DISTINCT id) FROM professional WHERE role='administrator'
          AND id LIKE 's53-administrator:%' AND coalesce(phone,'')<>''
    """).fetchone()[0]
    admin_email = c.execute("""
        SELECT count(DISTINCT id) FROM professional WHERE role='administrator'
          AND id LIKE 's53-administrator:%' AND coalesce(email,'')<>''
    """).fetchone()[0]
    admin_web = c.execute("""
        SELECT count(DISTINCT id) FROM professional WHERE role='administrator'
          AND id LIKE 's53-administrator:%' AND coalesce(website,'')<>''
    """).fetchone()[0]
    c.close()
    same_grant_links = [
        link
        for community in communities
        for link in community.get("bdns_parcel_confirmed_links", [])
    ]
    return {
        "checked_on": CHECKED,
        "s51_baseline": {"administrators": 70, "rehabilitators": 57, "communities_h": 2633},
        "session53_master": totals,
        "new_verified_professionals_integrated": new_profiles,
        "new_administrator_entities_with_verified_business_identity": new_profiles["administrator"],
        "new_administrator_entities_with_zone_relation_not_pending": new_admin_area_entities,
        "new_administrator_entity_area_links": new_admin_area_links,
        "new_administrator_businesses_with_zone_link_pending": new_admin_unconfirmed_area_entities,
        "new_rehabilitator_entities": new_rehab_entities,
        "new_administrator_profiles_with_published_phone": admin_contact,
        "new_administrator_profiles_with_published_business_email": admin_email,
        "new_administrator_profiles_with_website": admin_web,
        "new_prospect_records_pending_review": candidate_count,
        "candidate_entities_pending_review": len(candidate_keys),
        "new_administrator_desk_entities_integrated": new_desks,
        "administrator_profile_vs_desk_note": "S51 had 70 administrator-role professional rows but 62 normalized administrator_desk entities; these are different counting units.",
        "communities_with_confirmed_parcel_in_selected_neighborhoods": len(communities),
        "unique_community_nifs": len({x["nif"] for x in communities}),
        "communities_with_same_BDNS_grant_to_confirmed_parcel": len(
            {link["nif"] for link in same_grant_links}
        ),
        "unique_BDNS_grants_with_community_and_parcel_link": len(
            {link["grant_id"] for link in same_grant_links}
        ),
        "same_grant_nif_parcel_links": len(same_grant_links),
        "area_count": len(AREAS),
        "bdns_queries_executed": 0,
        "note": "Counts are evidence-bounded; neighborhood context is not exact special-program perimeter, and a confirmed parcel link is not proof of completed works.",
    }


def _source_register() -> None:
    old_path = ROOT / "reports/session_51/source_access_register.json"
    old = load_json(old_path) if old_path.exists() else {"sources": []}
    if isinstance(old, list):
        sources = old
        categories = {"legacy_list": sources}
    else:
        categories = old.get("categories", {})
        sources = old.get("sources", old.get("register", []))
    data = {
        "checked_on": CHECKED,
        "scope": "Session 51 access blockers reused; no accounts, paid access, or external contact in S53",
        "categories": categories,
        "sources": sources,
        "manual_actions": [
            {
                "source": "CAFMadrid",
                "url": "https://cafmadrid.es/su-administrador-esta-colegiado/",
                "action": "Request an authorized internal export with colegiado–desk–office model, service areas, update date and usage terms.",
                "potential": "High provincial administrator coverage; no public export/API verified in S51.",
            },
            {
                "source": "PresidenteDeLaComunidad",
                "url": "https://www.presidentedelacomunidad.es/administradores-fincas/madrid",
                "action": "Request CSV/JSON and internal-use permission; distinguish listed entries from unique firms.",
                "potential": "Potential high volume across municipalities; declared entries are not unique desks.",
            },
            {
                "source": "Brekiadata",
                "url": "https://www.brekiadata.com/actividad/administradores-de-fincas/madrid/",
                "action": "Request sample, provenance and written license; no purchase made.",
                "potential": "Potential 1,037 records declared by provider; paid and provenance/retention terms need confirmation.",
            },
        ],
    }
    (OUT / "source_access_register.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
