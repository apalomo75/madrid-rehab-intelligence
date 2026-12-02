"""Generate private S58 before/after, acquisition, and coverage reports."""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from collections import Counter
from pathlib import Path
from typing import Any

from madrid_rehab.session58_commercial_queries import list_professionals
from madrid_rehab.session58_master import MASTER, ROOT

REPORTS = ROOT / "reports/session_58"
PRIVATE = ROOT / "data/private/session_58"
BASE = ROOT / "data/private/session_57/master_session57.sqlite"


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}


def _rows(path: Path) -> list[dict[str, Any]]:
    value = _read(path)
    if isinstance(value, dict):
        value = value.get("records", [])
    return value if isinstance(value, list) else []


def _write_json(path: Path, payload: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    path.chmod(0o600)


def _write_csv(path: Path, rows: list[dict[str, Any]], fields: list[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    path.chmod(0o600)


def _db(path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{path.resolve()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _professional_metrics(db: sqlite3.Connection) -> dict[str, Any]:
    out = {}
    for role, label in (("administrator", "administrators"), ("rehabilitator", "rehabilitators")):
        rows = list_professionals(db, role=role)
        out[label] = {
            "commercial_query_profiles": len(rows),
            "with_any_contact": sum(bool(r.get("contact_available")) for r in rows),
            "with_phone": sum(bool(r.get("phone")) for r in rows),
            "with_email": sum(bool(r.get("email")) for r in rows),
            "with_website": sum(bool(r.get("website")) for r in rows),
            "canonical_verified": sum(r.get("status") == "verified_canonical" for r in rows),
            "by_evidence_level": dict(Counter(str(r.get("evidence_level") or "unknown") for r in rows)),
        }
    return out


def generate(master: Path = MASTER, output: Path = REPORTS) -> dict[str, Any]:
    master, output = Path(master), Path(output)
    if not BASE.is_file() or not master.is_file():
        raise FileNotFoundError("S57 baseline and S58 master must exist")
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    before, after = _db(BASE), _db(master)
    before_prof, after_prof = _professional_metrics(before), _professional_metrics(after)
    before_counts = {
        "admins_canonical": before.execute("SELECT count(*) FROM professional WHERE role='administrator'").fetchone()[0],
        "rehabilitators_canonical": before.execute("SELECT count(*) FROM professional WHERE role='contractor'").fetchone()[0],
        "communities_nif_h": before.execute("SELECT count(*) FROM community WHERE nif LIKE 'H%'").fetchone()[0],
        "bdns_concessions_unique": before.execute("SELECT count(DISTINCT grant_id) FROM grant_observation WHERE record_type='grant' AND source LIKE 'bdns%'").fetchone()[0],
        "grant_event_ids": before.execute("SELECT count(*) FROM grant_event").fetchone()[0],
        "residential_award_source_rows": before.execute("SELECT count(*) FROM session57_community_award_observation WHERE source_name LIKE 'Ayuntamiento de Madrid%' OR source_name LIKE 'Torrej%'").fetchone()[0],
        "residential_award_H_beneficiaries": before.execute("SELECT count(DISTINCT beneficiary_id) FROM session57_community_award_observation WHERE beneficiary_id LIKE 'H%' AND (source_name LIKE 'Ayuntamiento de Madrid%' OR source_name LIKE 'Torrej%')").fetchone()[0],
    }
    after_counts = {
        "admins_canonical": after.execute("SELECT count(*) FROM professional WHERE role='administrator'").fetchone()[0],
        "rehabilitators_canonical": after.execute("SELECT count(*) FROM professional WHERE role='contractor'").fetchone()[0],
        "communities_nif_h": after.execute("SELECT count(*) FROM community WHERE nif LIKE 'H%'").fetchone()[0],
        "bdns_concessions_unique": after.execute("SELECT count(DISTINCT grant_id) FROM grant_observation WHERE record_type='grant' AND source LIKE 'bdns%'").fetchone()[0],
        "grant_event_ids": after.execute("SELECT count(*) FROM grant_event").fetchone()[0],
        "residential_award_source_rows": after.execute("SELECT count(*) FROM session57_community_award_observation WHERE source_name LIKE 'Ayuntamiento de Madrid%' OR source_name LIKE 'Torrej%'").fetchone()[0],
        "residential_award_H_beneficiaries": after.execute("SELECT count(DISTINCT beneficiary_id) FROM session57_community_award_observation WHERE beneficiary_id LIKE 'H%' AND (source_name LIKE 'Ayuntamiento de Madrid%' OR source_name LIKE 'Torrej%')").fetchone()[0],
        "acquisition_observations": after.execute("SELECT count(*) FROM session58_acquisition_observation").fetchone()[0],
        "acquisition_unique_nonduplicate": after.execute("SELECT count(*) FROM session58_acquisition_observation WHERE duplicate_of IS NULL").fetchone()[0],
        "public_asset_action_context_rows": after.execute("SELECT count(*) FROM session58_acquisition_observation WHERE entity_type='public_action_reference'").fetchone()[0],
        "public_housing_contract_references": after.execute("SELECT count(*) FROM session58_relation_observation WHERE relation_type='contract_award_attributed'").fetchone()[0],
    }
    # S57 direct geographic links are preserved; S58 adds no new private-residential parcel join.
    def rel_count(db: sqlite3.Connection, typ: str) -> int:
        return db.execute("SELECT count(*) FROM relation WHERE type=? AND quality='confirmed_parcel'", (typ,)).fetchone()[0]
    before_links = {"community_property_confirmed_parcel_rows": rel_count(before, "community_property"),
                    "grant_property_confirmed_parcel_rows": rel_count(before, "grant_property")}
    after_links = {"community_property_confirmed_parcel_rows": rel_count(after, "community_property"),
                   "grant_property_confirmed_parcel_rows": rel_count(after, "grant_property")}
    new_admin_obs = after.execute("SELECT count(*) FROM session58_acquisition_observation WHERE entity_type='administrator' AND duplicate_of IS NULL").fetchone()[0]
    new_admin_contact = after.execute("SELECT count(*) FROM session58_acquisition_observation WHERE entity_type='administrator' AND duplicate_of IS NULL AND (phone IS NOT NULL OR email IS NOT NULL OR website IS NOT NULL)").fetchone()[0]
    new_rehab_obs = after.execute("SELECT count(*) FROM session58_acquisition_observation WHERE entity_type='rehabilitator' AND duplicate_of IS NULL").fetchone()[0]
    new_rehab_contact = after.execute("SELECT count(*) FROM session58_acquisition_observation WHERE entity_type='rehabilitator' AND duplicate_of IS NULL AND (phone IS NOT NULL OR email IS NOT NULL OR website IS NOT NULL)").fetchone()[0]
    metrics = {
        "session": 58, "checked_on": "2026-12-02", "baseline": "S57 master_session57.sqlite",
        "master": str(master), "before_after": {"S57": before_counts, "S58": after_counts},
        "professional_query_before": before_prof, "professional_query_after": after_prof,
        "net_growth": {
            "administrators_canonical": after_counts["admins_canonical"] - before_counts["admins_canonical"],
            "administrator_contactable_query_profiles": after_prof["administrators"]["with_any_contact"] - before_prof["administrators"]["with_any_contact"],
            "new_administrator_observation_records": new_admin_obs,
            "new_administrator_observations_with_contact": new_admin_contact,
            "rehabilitators_canonical": after_counts["rehabilitators_canonical"] - before_counts["rehabilitators_canonical"],
            "rehabilitator_contactable_query_profiles": after_prof["rehabilitators"]["with_any_contact"] - before_prof["rehabilitators"]["with_any_contact"],
            "rehabilitator_C_candidates": new_rehab_obs,
            "rehabilitator_candidates_with_contact": new_rehab_contact,
            "communities_nif_h": after_counts["communities_nif_h"] - before_counts["communities_nif_h"],
            "residential_award_H_beneficiaries": after_counts["residential_award_H_beneficiaries"] - before_counts["residential_award_H_beneficiaries"],
            "bdns_concessions_unique": after_counts["bdns_concessions_unique"] - before_counts["bdns_concessions_unique"],
            "confirmed_community_parcel_link_rows": after_links["community_property_confirmed_parcel_rows"] - before_links["community_property_confirmed_parcel_rows"],
            "confirmed_grant_parcel_link_rows": after_links["grant_property_confirmed_parcel_rows"] - before_links["grant_property_confirmed_parcel_rows"],
            "public_action_context_rows": after_counts["public_asset_action_context_rows"],
            "public_housing_award_contract_refs": after_counts["public_housing_contract_references"],
        },
        "linkage_before_after": {"S57": before_links, "S58": after_links},
        "quality_notes": [
            "S58 contactable counts use the S56 flexible query plus S57/S58 acquisitions; they are query profiles, not an official census.",
            "Canonical administrators increased by one. The new S58 contractor businesses remain C-level procurement prospects, not verified private-community rehabilitation specialists.",
            "The 35 S58 European-funds records are public-asset project context, not grants to private communities.",
            "Contract award references do not establish work start/completion; no new community/aid-to-parcel relation was created.",
        ],
    }
    _write_json(output / "before_after_metrics.json", metrics)

    admins = _rows(PRIVATE / "acquisition/admins/records.json")
    rehabs = _rows(PRIVATE / "acquisition/rehab/records.json")
    new_entities = []
    for kind, records in (("administrator", admins), ("rehabilitator_candidate", rehabs)):
        for r in records:
            contact = r.get("contact") or {}
            office = r.get("office") or {}
            new_entities.append({
                "entity_type": kind, "name": r.get("display_name") or r.get("name"),
                "legal_name": r.get("legal_name"), "tax_id": r.get("tax_id"),
                "phone": r.get("phone") or contact.get("phone"), "email": r.get("email") or contact.get("email"),
                "website": r.get("website") or contact.get("website"),
                "office_municipality": office.get("municipality") or r.get("municipality"),
                "evidence_level": r.get("evidence_level") or r.get("admission_level"),
                "status": r.get("category") or r.get("admission_status") or "verified_administrator",
                "source_url": r.get("source_url"), "source_record_id": r.get("source_record_id") or r.get("record_id"),
                "checked_on": r.get("checked_on"),
            })
    _write_csv(output / "new_entities.csv", new_entities,
               ["entity_type", "name", "legal_name", "tax_id", "phone", "email", "website",
                "office_municipality", "evidence_level", "status", "source_url", "source_record_id", "checked_on"])

    source_rows = [
        {"source": "CM RAIN real-estate-agent registry + first-party company verification", "raw_rows_examined": 920,
         "relevant_source_records": 1, "new_unique_entities": 1, "new_contactable": 1,
         "new_observations_retained": 1, "potential_priority": "P2",
         "quality": "A; RAIN identity only, admin activity verified on company website",
         "reuse_and_limits": "RAIN CC BY per catalog; contact fields from first-party site held private pending reuse review; not an admin census"},
        {"source": "Ayuntamiento de Madrid open contract dataset (2026 public-housing repairs)", "raw_rows_examined": 2856,
         "relevant_source_records": 89, "new_unique_entities": 7, "new_contactable": 1,
         "new_observations_retained": 89, "potential_priority": "P1 targeted recurring export",
         "quality": "C public-housing contract candidates; award record only",
         "reuse_and_limits": "Open-data reuse with attribution; not private community specialization or work completion"},
        {"source": "Ayuntamiento de Madrid European funds dataset (March 2026 CSV)", "raw_rows_examined": 157,
         "relevant_source_records": 35, "new_unique_entities": 0, "new_contactable": 0,
         "new_observations_retained": 35, "potential_priority": "P3 contextual only",
         "quality": "A source observations of public assets/transport only",
         "reuse_and_limits": "CC BY 4.0 with attribution; 33 public asset actions + 2 transport; zero private community grants/NIF/cadastral links"},
        {"source": "Comunidad de Madrid accessibility 2025 official award annex", "raw_rows_examined": 318,
         "relevant_source_records": 318, "new_unique_entities": 0, "new_contactable": 0,
         "new_observations_retained": 0, "potential_priority": "P3 no incremental yield",
         "quality": "A official award/location observations; all exact case IDs already in S57",
         "reuse_and_limits": "No NIF or explicit beneficiary type in annex; no incremental rows"},
        {"source": "Comunidad de Madrid procurement Atom / advanced CSV", "raw_rows_examined": 17,
         "relevant_source_records": 0, "new_unique_entities": 0, "new_contactable": 0,
         "new_observations_retained": 0, "potential_priority": "P1 high-volume follow-up",
         "quality": "Structured official source; small Atom sample only",
         "reuse_and_limits": "No fitting award in bounded sample; official advanced CSV permits much larger targeted searches with attribution"},
        {"source": "Getafe Rehabilita 2026 public summary", "raw_rows_examined": 1,
         "relevant_source_records": 0, "new_unique_entities": 0, "new_contactable": 0,
         "new_observations_retained": 0, "potential_priority": "P3 aggregate context only",
         "quality": "Aggregate programme counts only",
         "reuse_and_limits": "No names, NIF, addresses or case IDs; not individual community records"},
    ]
    source_rows.sort(key=lambda r: (r["new_unique_entities"], r["relevant_source_records"]), reverse=True)
    _write_csv(output / "source_productivity.csv", source_rows,
               ["source", "raw_rows_examined", "relevant_source_records", "new_unique_entities", "new_contactable",
                "new_observations_retained", "potential_priority", "quality", "reuse_and_limits"])

    # Merge the S57 validated 179-municipality coverage register with explicitly
    # evidenced S58 changes. Office and contract locations stay separate.
    regional_file = REPORTS / "regional/municipality_coverage.csv"
    with regional_file.open(encoding="utf-8-sig", newline="") as handle:
        coverage = list(csv.DictReader(handle))
    for row in coverage:
        row["s58_new_admin_office_count"] = 1 if row["municipality"] == "Las Rozas de Madrid" else 0
        row["s58_public_housing_contract_counterparties"] = 7 if row["municipality"] == "Madrid" else 0
        row["s58_public_housing_contract_references"] = 89 if row["municipality"] == "Madrid" else 0
        row["s58_area_note"] = ("Newly verified office location; not newly covered municipality" if row["s58_new_admin_office_count"] else
                                "Official public-housing contract award location, not company office/service" if row["s58_public_housing_contract_counterparties"] else
                                "No S58 municipal entity addition under this relation type")
    _write_csv(output / "municipality_coverage.csv", coverage, list(coverage[0].keys()))

    building = _read(REPORTS / "buildings/building_linkage_coverage.json")
    building["S58_incremental"] = {
        "new_private_residential_community_to_parcel_links": 0,
        "new_grant_to_parcel_links": 0,
        "public_housing_contract_counterparties": 7,
        "public_housing_award_contract_references": 89,
        "interpretation": "Contract links identify 7 counterparties in Madrid municipal public-housing repair framework records; these are not private-community buildings or completed physical works.",
    }
    _write_json(output / "building_linkage_coverage.json", building)

    access_docs = [
        PRIVATE / "acquisition/admins/source_access.json",
        PRIVATE / "acquisition/rehab/source_access.json",
        PRIVATE / "acquisition/communities/source_access.json",
        PRIVATE / "acquisition/grants/source_access.json",
        REPORTS / "regional/source_access.json",
    ]
    sources: dict[str, dict[str, Any]] = {}
    for path in access_docs:
        data = _read(path)
        entries = data.get("sources", []) if isinstance(data, dict) else []
        entries += data.get("candidates", []) if isinstance(data, dict) else []
        for item in entries:
            item = dict(item)
            if item.get("source_id") == "madrid_european_funds":
                item["result"] = "35 contextual observations retained: 33 public-asset actions and 2 transport; no private-community grant, community NIF, or cadastral reference."
            key = str(item.get("source_id") or item.get("source") or item.get("name") or item.get("url"))
            prior = sources.get(key)
            if prior:
                prior["session58_notes"] = list(set(prior.get("session58_notes", []) + [str(item.get("status") or item.get("integration") or "reviewed")]))
            else:
                item["session58_notes"] = [str(item.get("status") or item.get("integration") or "reviewed")]
                sources[key] = item
    _write_json(output / "source_access_register.json", {
        "session": 58, "checked_on": "2026-12-02",
        "sources": list(sources.values()),
        "priority_manual_actions": [
            {"source": "CAFMadrid", "url": "https://cafmadrid.es/su-administrador-esta-colegiado/", "action": "Solicitar permiso por escrito para exportación interna, campos autorizados, retención y actualización; no hacer extracción automatizada de la consulta individual.", "priority": "P1"},
            {"source": "PresidenteDeLaComunidad", "url": "https://www.presidentedelacomunidad.es/administradores-fincas/madrid", "action": "Solicitar muestra/exportación licenciada con esquema, volumen único por despacho y derechos de análisis interno.", "priority": "P1"},
            {"source": "Brekiadata", "url": "https://www.brekiadata.com/actividad/administradores-de-fincas/", "action": "Solicitar muestra, precio, cobertura, deduplicación y licencia para uso interno; no comprar sin evaluación.", "priority": "P1"},
            {"source": "ANERR", "url": "https://www.anerr.es/conoce-a-los-socios/", "action": "Obtener autorización escrita para usar el directorio en inteligencia comercial interna; el aviso restringe uso comercial sin autorización.", "priority": "P1"},
            {"source": "ANETVA", "url": "https://www.anetva.org/catalogo-de-empresas-asociadas/", "action": "Solicitar autorización comercial para registrar empresas madrileñas del catálogo de fachadas/trabajos verticales.", "priority": "P1"},
            {"source": "Alcobendas directorio empresarial", "url": "https://datos.gob.es/es/catalogo/l01280066-directorio-de-empresas", "action": "Usar portal municipal normal para descargar CSV/JSON o solicitar copia/esquema al Ayuntamiento; las peticiones automatizadas ordinarias devolvieron 403 y no se sortearon controles.", "priority": "P2"},
            {"source": "Móstoles Desarrollo", "url": "https://mostolesdesarrollo.es/empresas-y-emprendimiento/directorio-de-empresas", "action": "Solicitar exportación estructurada y términos de reutilización al operador.", "priority": "P2"},
            {"source": "CM procurement advanced CSV", "url": "https://contratos-publicos.comunidad.madrid/perfil-contratante/datos-abiertos", "action": "En siguiente sprint, ejecutar consultas CSV dirigidas por reparación de viviendas, rehabilitación de edificios, ascensores, fachada y eficiencia energética; reconciliar NIF/expediente antes de integrar.", "priority": "P1_open_structured"},
        ],
        "note": "Public access, license, and permission are separate. No registrations, purchases, supplier contacts, or access-control workarounds were made.",
    })
    before.close()
    after.close()
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--master", type=Path, default=MASTER)
    parser.add_argument("--output-dir", type=Path, default=REPORTS)
    args = parser.parse_args()
    print(json.dumps(generate(args.master, args.output_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
