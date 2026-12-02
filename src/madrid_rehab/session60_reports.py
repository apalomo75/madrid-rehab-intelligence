"""Reproducible private S60 acquisition reports and territorial coverage."""

from __future__ import annotations

import csv
import json
import os
import re
import sqlite3
import unicodedata
from collections import defaultdict
from pathlib import Path
from typing import Any


def _norm(value: Any) -> str:
    text = unicodedata.normalize("NFKD", str(value or "")).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", " ", text.casefold()).strip()


def _json(value: Any, default: Any) -> Any:
    try:
        return json.loads(value) if value else default
    except (ValueError, TypeError):
        return default


def _write_csv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)
    path.chmod(0o600)


def _source_access(acquisition: Path) -> list[dict[str, Any]]:
    collected: list[dict[str, Any]] = []
    for path in sorted(acquisition.glob("*/source_access.json")):
        value = _json(path.read_text(encoding="utf-8"), [])
        sources = value.get("sources", []) if isinstance(value, dict) else value
        if not isinstance(sources, list):
            sources = [sources] if isinstance(sources, dict) else []
        for source in sources:
            if isinstance(source, dict):
                collected.append({"workstream": path.parent.name, **source})
    prior = acquisition.parents[3] / "reports" / "session_59" / "source_register.json"
    if prior.is_file():
        value = _json(prior.read_text(encoding="utf-8"), {})
        for source in value.get("sources", []):
            if isinstance(source, dict):
                collected.append(
                    {"workstream": "S59_existing_source_status", "carried_forward": True, **source}
                )
        for action in value.get("manual_actions", []):
            if isinstance(action, dict):
                collected.append(
                    {"workstream": "S59_manual_access_action", "carried_forward": True, **action}
                )
    return collected


def _load_acquisition_records(acquisition: Path) -> dict[str, list[dict[str, Any]]]:
    result: dict[str, list[dict[str, Any]]] = {}
    for path in sorted(acquisition.glob("*/records.json")):
        data = _json(path.read_text(encoding="utf-8"), {})
        rows = data.get("records", []) if isinstance(data, dict) else data
        if isinstance(rows, list):
            result[path.parent.name] = [row for row in rows if isinstance(row, dict)]
    return result


def generate_reports(
    *,
    base_path: str | Path,
    master_path: str | Path,
    acquisition: str | Path,
    municipality_baseline_csv: str | Path,
    neighborhoods_parquet: str | Path,
    tracker_path: str | Path,
    output_dir: str | Path,
    checked_on: str = "2026-12-02",
) -> dict[str, Any]:
    output = Path(output_dir)
    output.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(output, 0o700)
    acquisition = Path(acquisition)
    base = sqlite3.connect(f"file:{Path(base_path).resolve()}?mode=ro", uri=True)
    current = sqlite3.connect(master_path)
    base.row_factory = current.row_factory = sqlite3.Row

    # Professional views: canonical baseline and S60 observation lanes remain separate.
    baseline_admin_profiles = base.execute(
        "SELECT count(*) FROM professional WHERE role='administrator'"
    ).fetchone()[0]
    baseline_admin_desks = base.execute("SELECT count(*) FROM administrator_desk").fetchone()[0]
    # S59's canonical schema uses ``contractor`` for rehabilitation companies.
    baseline_rehab = base.execute(
        "SELECT count(*) FROM professional WHERE role='contractor'"
    ).fetchone()[0]
    baseline_admin_channels = base.execute(
        """SELECT sum(phone IS NOT NULL AND phone!=''),
                  sum(email IS NOT NULL AND email!=''),
                  sum(website IS NOT NULL AND website!=''),
                  sum((phone IS NOT NULL AND phone!='') OR (email IS NOT NULL AND email!='')
                      OR (website IS NOT NULL AND website!=''))
           FROM professional WHERE role='administrator'"""
    ).fetchone()
    s60_admin = current.execute("""SELECT * FROM session60_professional_observation
        WHERE entity_type IN ('administrator_desk','administrator_individual','administrator_reference')
        ORDER BY source_name,display_name""").fetchall()
    s60_admin_new = [
        r
        for r in s60_admin
        if r["duplicate_status"] == "new_observation"
        and r["entity_type"] != "administrator_reference"
    ]
    s60_admin_refs = [r for r in s60_admin if r["entity_type"] == "administrator_reference"]
    s60_rehab = current.execute("""SELECT * FROM session60_professional_observation
        WHERE entity_type='rehabilitator_candidate' AND duplicate_status='new_observation'
        ORDER BY display_name""").fetchall()

    professional_fields = [
        "entity_type",
        "name",
        "legal_name",
        "tax_id",
        "phone",
        "email",
        "website",
        "office_address",
        "office_municipality",
        "office_postal_code",
        "evidence_level",
        "activity_classification",
        "specialties_declared",
        "documented_works",
        "admission_status",
        "territorial_service_claims",
        "source_name",
        "source_record_id",
        "source_urls",
        "checked_on",
        "reuse_scope",
        "duplicate_status",
        "duplicate_of",
    ]
    admin_rows = []
    for row in s60_admin:
        payload = _json(row["payload_json"], {})
        admin_rows.append(
            {
                "entity_type": row["entity_type"],
                "name": row["display_name"],
                "legal_name": row["legal_name"],
                "tax_id": row["tax_id"],
                "phone": row["phone"],
                "email": row["email"],
                "website": row["website"],
                "office_address": row["office_address"],
                "office_municipality": row["office_municipality"],
                "office_postal_code": row["office_postal_code"],
                "evidence_level": row["evidence_level"],
                "activity_classification": payload.get("activity_classification"),
                "specialties_declared": json.dumps(
                    payload.get("specialties_declared") or payload.get("specialties") or [],
                    ensure_ascii=False,
                ),
                "documented_works": json.dumps(
                    payload.get("documented_works") or payload.get("works") or [],
                    ensure_ascii=False,
                ),
                "admission_status": row["admission_status"],
                "territorial_service_claims": row["service_areas_json"],
                "source_name": row["source_name"],
                "source_record_id": row["source_record_id"],
                "source_urls": row["source_urls_json"],
                "checked_on": row["checked_on"],
                "reuse_scope": row["reuse_scope"],
                "duplicate_status": row["duplicate_status"],
                "duplicate_of": row["duplicate_of"],
            }
        )
    _write_csv(output / "new_administrators.csv", professional_fields, admin_rows)

    rehab_rows = []
    for row in s60_rehab:
        rehab_rows.append(
            {
                "entity_type": row["entity_type"],
                "name": row["display_name"],
                "legal_name": row["legal_name"],
                "tax_id": row["tax_id"],
                "phone": row["phone"],
                "email": row["email"],
                "website": row["website"],
                "office_address": row["office_address"],
                "office_municipality": row["office_municipality"],
                "office_postal_code": row["office_postal_code"],
                "evidence_level": row["evidence_level"],
                "activity_classification": _json(row["payload_json"], {}).get(
                    "activity_classification"
                ),
                "specialties_declared": json.dumps(
                    _json(row["payload_json"], {}).get("specialties_declared") or [],
                    ensure_ascii=False,
                ),
                "documented_works": json.dumps(
                    _json(row["payload_json"], {}).get("documented_works") or [],
                    ensure_ascii=False,
                ),
                "admission_status": row["admission_status"],
                "territorial_service_claims": row["service_areas_json"],
                "source_name": row["source_name"],
                "source_record_id": row["source_record_id"],
                "source_urls": row["source_urls_json"],
                "checked_on": row["checked_on"],
                "reuse_scope": row["reuse_scope"],
                "duplicate_status": row["duplicate_status"],
                "duplicate_of": row["duplicate_of"],
            }
        )
    _write_csv(output / "new_rehabilitators.csv", professional_fields, rehab_rows)

    # New communities are exact new canonical H NIFs, not document rows.
    baseline_nifs = {str(r[0]).upper() for r in base.execute("SELECT nif FROM community")}
    current_communities = {
        str(r[0]).upper(): r[1] for r in current.execute("SELECT nif,name FROM community")
    }
    new_nifs = sorted(set(current_communities) - baseline_nifs)
    community_rows = []
    for nif in new_nifs:
        sources = current.execute(
            "SELECT DISTINCT source FROM grant_observation WHERE nif=? ORDER BY source", (nif,)
        ).fetchall()
        refs = current.execute(
            "SELECT DISTINCT source_name FROM session60_community_reference WHERE nif=? ORDER BY source_name",
            (nif,),
        ).fetchall()
        community_rows.append(
            {
                "nif": nif,
                "name": current_communities[nif],
                "source_names": "; ".join([x[0] for x in sources] + [x[0] for x in refs]),
                "evidence": "official aid beneficiary or applicant record; see source observation",
                "checked_on": checked_on,
            }
        )
    _write_csv(
        output / "new_communities.csv",
        ["nif", "name", "source_names", "evidence", "checked_on"],
        community_rows,
    )

    grant_rows = current.execute("""SELECT go.source,go.source_id,go.nif,go.amount_cents,go.granted_on,go.state,
       go.amount_kind,go.call_id,o.url,o.checked_on,o.reuse_scope,o.payload_json
       FROM grant_observation go JOIN observation o USING(source,source_id,record_type)
       WHERE go.source LIKE 'madrid_open_grants_2017_2018'
          OR go.source LIKE 'torrejon_lift_2026_award'
          OR go.source LIKE 'alcorcon_arrur_2023_award'
          OR go.source LIKE 'fuenlabrada_%_award'
       ORDER BY go.source,go.source_id""").fetchall()
    grant_csv = []
    for row in grant_rows:
        payload = _json(row["payload_json"], {})
        grant_csv.append(
            {
                "source": row["source"],
                "source_record_id": row["source_id"],
                "beneficiary_nif": row["nif"],
                "beneficiary_name": (
                    payload.get("beneficiary_name")
                    or payload.get("community_name")
                    or payload.get("denomination")
                    or payload.get("name")
                ),
                "address": payload.get("address") or payload.get("address_text"),
                "municipality": payload.get("municipality"),
                "program": payload.get("program") or row["call_id"],
                "amount_cents": row["amount_cents"],
                "date": row["granted_on"],
                "administrative_state": row["state"],
                "amount_kind": row["amount_kind"],
                "source_url": row["url"],
                "checked_on": row["checked_on"],
                "reuse_scope": row["reuse_scope"],
            }
        )
    _write_csv(
        output / "new_grants.csv",
        [
            "source",
            "source_record_id",
            "beneficiary_nif",
            "beneficiary_name",
            "address",
            "municipality",
            "program",
            "amount_cents",
            "date",
            "administrative_state",
            "amount_kind",
            "source_url",
            "checked_on",
            "reuse_scope",
        ],
        grant_csv,
    )

    # Stable 179 municipality and 131 neighborhood coverage tables.
    with Path(municipality_baseline_csv).open(encoding="utf-8-sig", newline="") as handle:
        muni_rows = list(csv.DictReader(handle))
    code_by_norm = {_norm(r["municipality"]): r["municipality_code"] for r in muni_rows}
    s60_searches: dict[str, set[str]] = defaultdict(set)
    searched_neighborhoods: dict[str, set[str]] = defaultdict(set)
    search_logs = []
    for log_path in sorted(acquisition.glob("*/search_log.csv")):
        with log_path.open(encoding="utf-8-sig", newline="") as handle:
            for record in csv.DictReader(handle):
                source = log_path.parent.name
                search_logs.append((source, record))
                # Capital logs use named district and explicit neighborhood/scope text.
                for field in ("municipality", "municipality_name", "city"):
                    code = code_by_norm.get(_norm(record.get(field)))
                    if code:
                        s60_searches[code].add(source)
                if source.startswith("admin_capital"):
                    s60_searches["28079"].add(source)
                    text = record.get("neighborhoods_or_scope") or record.get("neighborhoods") or ""
                    for label in re.split(r"[;,|]", text):
                        if label.strip():
                            searched_neighborhoods[_norm(label)].add(source)
                # Include municipality names embedded in other source logs, but never
                # interpret a service-area declaration as a search batch.
                territory = record.get("territory")
                code = code_by_norm.get(_norm(territory))
                if code:
                    s60_searches[code].add(source)
    # Add offices and declared municipality service separately.
    admin_offices: dict[str, set[str]] = defaultdict(set)
    rehab_offices: dict[str, set[str]] = defaultdict(set)
    admin_service: dict[str, set[str]] = defaultdict(set)
    rehab_service: dict[str, set[str]] = defaultdict(set)
    for row in current.execute("""SELECT p.observation_id,p.entity_type,p.display_name,p.duplicate_status,o.municipality,o.municipality_code
        FROM session60_professional_observation p JOIN session60_office_observation o
        ON o.professional_observation_id=p.observation_id WHERE p.duplicate_status='new_observation'"""):
        code = str(row[5] or "").strip()
        if not code:
            code = code_by_norm.get(_norm(row[4]), "")
        if code:
            (rehab_offices if row[1] == "rehabilitator_candidate" else admin_offices)[code].add(
                row[0]
            )
    for row in current.execute("""SELECT p.observation_id,p.entity_type,s.area_label,s.scope
        FROM session60_professional_observation p JOIN session60_service_area_observation s
        ON s.professional_observation_id=p.observation_id WHERE p.duplicate_status='new_observation'"""):
        code = code_by_norm.get(_norm(row[2]))
        if code and row[3] in {"municipality", "declared_service"}:
            (rehab_service if row[1] == "rehabilitator_candidate" else admin_service)[code].add(
                row[0]
            )
    community_by_muni: dict[str, set[str]] = defaultdict(set)
    award_obs_by_muni: dict[str, set[str]] = defaultdict(set)
    for row in current.execute(
        "SELECT source_record_id,nif,municipality,disposition FROM session60_community_reference"
    ):
        code = code_by_norm.get(_norm(row[2]))
        if code and row[1]:
            community_by_muni[code].add(row[1])
            if "award" in str(row[3]):
                award_obs_by_muni[code].add(row[0])
    # This historic municipal CSV carries beneficiaries and municipal call scope,
    # but no work address. Keep its geography explicitly at program scope.
    madrid_scope_nifs = {
        str(row[0])
        for row in current.execute(
            "SELECT DISTINCT nif FROM grant_observation WHERE source='madrid_open_grants_2017_2018' AND nif IS NOT NULL"
        )
    }
    madrid_scope_new_nifs = madrid_scope_nifs - baseline_nifs
    municipality_out = []
    for row in muni_rows:
        code = row["municipality_code"]
        prior = row.get("s59_search_status", "")
        s60_sources = s60_searches.get(code, set())
        has_offices = bool(admin_offices.get(code) or rehab_offices.get(code))
        if s60_sources:
            status = (
                "partial_s60_with_records" if has_offices else "partial_s60_no_new_office_observed"
            )
        elif prior and prior != "not_searched_in_S59":
            status = "prior_s59_exploratory_only"
        else:
            status = "not_yet_examined"
        municipality_out.append(
            {
                "municipality_code": code,
                "municipality": row["municipality"],
                "research_status": status,
                "s59_status": prior,
                "s60_sources_examined": len(s60_sources),
                "s60_source_names": "; ".join(sorted(s60_sources)),
                "canonical_admin_desk_offices_s59": row.get("s58_admin_desk_offices", 0),
                "new_admin_entities_with_office_s60": len(admin_offices.get(code, set())),
                "new_admin_service_declared_s60": len(admin_service.get(code, set())),
                "new_rehab_entities_with_office_s60": len(rehab_offices.get(code, set())),
                "new_rehab_service_declared_s60": len(rehab_service.get(code, set())),
                "s60_distinct_community_h_references": len(community_by_muni.get(code, set())),
                "s60_award_or_applicant_references": len(award_obs_by_muni.get(code, set())),
                "s60_municipal_program_scope_h_beneficiaries": len(madrid_scope_nifs)
                if code == "28079"
                else 0,
                "s60_municipal_program_scope_new_h_nifs_vs_s59": len(madrid_scope_new_nifs)
                if code == "28079"
                else 0,
                "note": "Office, service declarations, applicant references, awards and territory-level programme scope are separate; no result is not absence.",
            }
        )
    _write_csv(output / "municipality_coverage.csv", list(municipality_out[0]), municipality_out)

    try:
        import pandas as pd

        neighborhood_frame = pd.read_parquet(neighborhoods_parquet)
    except Exception as exc:
        raise RuntimeError(
            f"Unable to read official neighborhood geometry catalogue: {exc}"
        ) from exc
    baseline_neigh = defaultdict(set)
    for row in base.execute("""SELECT neighborhood_code,desk_id FROM administrator_office o
      JOIN administrator_desk_office x USING(office_id) WHERE neighborhood_code IS NOT NULL"""):
        baseline_neigh[str(row[0])].add(str(row[1]))
    office_neigh = defaultdict(set)
    for row in current.execute("""SELECT p.observation_id,o.neighborhood FROM session60_professional_observation p
      JOIN session60_office_observation o ON o.professional_observation_id=p.observation_id
      WHERE p.entity_type='administrator_desk' AND p.duplicate_status='new_observation' AND o.neighborhood IS NOT NULL"""):
        office_neigh[_norm(row[1])].add(row[0])
    neighborhood_out = []
    for row in neighborhood_frame.to_dict("records"):
        code = str(row["neighborhood_code"])
        name = str(row["neighborhood_name"])
        key = _norm(name)
        searched = searched_neighborhoods.get(key, set())
        office_ids = office_neigh.get(key, set())
        neighborhood_out.append(
            {
                "neighborhood_code": code,
                "neighborhood": name,
                "district_code": row["district_code"],
                "district": row["district_name"],
                "investigation_status": "partial_s60"
                if searched
                else "not_examined_at_neighborhood_level",
                "s60_search_sources": "; ".join(sorted(searched)),
                "new_admin_office_profiles_s60": len(office_ids),
                "s59_admin_desk_offices": len(baseline_neigh.get(code, set())),
                "note": "Neighborhood searches and office evidence are partial. No service area inferred from proximity.",
            }
        )
    _write_csv(
        output / "madrid_neighborhood_coverage.csv", list(neighborhood_out[0]), neighborhood_out
    )

    # Productivity at acquisition-folder and official-source granularity.
    source_rows = []
    for folder, records in _load_acquisition_records(acquisition).items():
        obs = current.execute(
            "SELECT * FROM session60_professional_observation WHERE source_name=?", (folder,)
        ).fetchall()
        source_rows.append(
            {
                "source": folder,
                "records_observed": len(records),
                "entities_unique_new": sum(
                    r["duplicate_status"] == "new_observation"
                    and r["entity_type"] != "administrator_reference"
                    for r in obs
                ),
                "strong_matches_existing_not_merged": sum(
                    r["duplicate_status"] != "new_observation" for r in obs
                ),
                "contactable_records": sum(
                    bool(r["phone"] or r["email"] or r["website"]) for r in obs
                ),
                "reference_pending": sum(
                    r["entity_type"] == "administrator_reference" for r in obs
                ),
                "evidence_A": sum(
                    r["evidence_level"] == "A" and r["duplicate_status"] == "new_observation"
                    for r in obs
                ),
                "evidence_B": sum(
                    r["evidence_level"] == "B" and r["duplicate_status"] == "new_observation"
                    for r in obs
                ),
                "evidence_C_D": sum(
                    r["evidence_level"] in {"C", "D"} and r["duplicate_status"] == "new_observation"
                    for r in obs
                ),
                "limitation": "Search captures are not total search-engine hits; entity counts are after strong-key reconciliation.",
            }
        )
    city_metrics = _json(
        (acquisition / "grants_historical" / "metrics.json").read_text(encoding="utf-8"), {}
    )
    city_raw = sum(x.get("raw_rows", 0) for x in city_metrics.get("files", {}).values())
    city_awards = current.execute(
        "SELECT count(*) FROM grant_observation WHERE source='madrid_open_grants_2017_2018'"
    ).fetchone()[0]
    city_nifs = current.execute(
        "SELECT count(DISTINCT nif) FROM grant_observation WHERE source='madrid_open_grants_2017_2018'"
    ).fetchone()[0]
    city_nif_set = {
        r[0]
        for r in current.execute(
            "SELECT DISTINCT nif FROM grant_observation WHERE source='madrid_open_grants_2017_2018' AND nif IS NOT NULL"
        )
    }
    source_rows.append(
        {
            "source": "Ayuntamiento Madrid open-data concessions 2017-2018",
            "records_observed": city_raw,
            "entities_unique_new": len(city_nif_set - baseline_nifs),
            "observations_integrated": city_awards,
            "distinct_beneficiary_h": city_nifs,
            "contactable_records": 0,
            "restriction": "CC BY 4.0; scope is municipal award source; no standalone work address, payment or completion field.",
            "source_url": "https://datos.madrid.es/dataset/300349-0-subvenciones",
        }
    )
    final_sources = (
        "madrid_open_grants_2017_2018",
        "torrejon_lift_2026_award",
        "alcorcon_arrur_2023_award",
        "fuenlabrada_accessibility_2023_award",
        "fuenlabrada_accessibility_2024_award",
        "fuenlabrada_accessibility_2025_award",
        "fuenlabrada_jgl_definitive_solar_efficiency_call_2025_award",
    )
    seen_award_nifs: set[str] = set()
    for source in final_sources:
        observations = current.execute(
            "SELECT nif,amount_cents FROM grant_observation WHERE source=? ORDER BY source_id",
            (source,),
        ).fetchall()
        if not observations:
            continue
        source_nifs = {str(r[0]) for r in observations if r[0] and str(r[0]).startswith("H")}
        new_vs_s59 = source_nifs - baseline_nifs
        incremental = new_vs_s59 - seen_award_nifs
        seen_award_nifs.update(new_vs_s59)
        source_amount = sum(int(r[1]) for r in observations if r[1] is not None)
        source_rows.append(
            {
                "source": source,
                "records_observed": len(observations),
                "observations_integrated": len(observations),
                "distinct_beneficiary_h": len(source_nifs),
                "new_h_nifs_vs_s59": len(new_vs_s59),
                "incremental_new_h_nifs_vs_previous_s60_sources": len(incremental),
                "amount_cents_observed": source_amount,
                "contactable_records": 0,
                "limitation": "Official municipal award observation; distinct NIF counts do not imply unique grants across sources; payment and work completion not inferred.",
            }
        )
    for row in current.execute(
        "SELECT source_name,count(*),count(DISTINCT nif) FROM session60_community_reference GROUP BY source_name"
    ):
        source_rows.append(
            {
                "source": row[0],
                "records_observed": row[1],
                "references_integrated": row[1],
                "distinct_beneficiary_nif": row[2],
                "contactable_records": 0,
                "limitation": "Applicants and awards are separate; a record row is not automatically a new community.",
            }
        )
    source_rows.sort(
        key=lambda r: (
            -int(
                r.get(
                    "entities_unique_new",
                    r.get("incremental_new_h_nifs_vs_previous_s60_sources", 0),
                )
                or 0
            ),
            r["source"],
        )
    )
    source_fields = sorted({k for r in source_rows for k in r})
    _write_csv(output / "acquisition_productivity.csv", source_fields, source_rows)
    _write_csv(output / "source_productivity.csv", source_fields, source_rows)

    # Source-level award counts: separate final awards, provisional proposals and applications.
    final_nifs = set()
    for source in final_sources:
        final_nifs.update(
            r[0]
            for r in current.execute(
                "SELECT DISTINCT nif FROM grant_observation WHERE source=? AND nif IS NOT NULL",
                (source,),
            )
        )
    new_residential_beneficiary_h = {
        nif for nif in final_nifs if nif.startswith("H") and nif not in baseline_nifs
    }
    canonical_bdns = current.execute(
        "SELECT count(DISTINCT grant_id) FROM grant_observation WHERE source LIKE 'bdns_%'"
    ).fetchone()[0]
    baseline_bdns = base.execute(
        "SELECT count(DISTINCT grant_id) FROM grant_observation WHERE source LIKE 'bdns_%'"
    ).fetchone()[0]
    new_final_awards = current.execute(
        "SELECT count(*) FROM grant_observation WHERE source IN (%s)"
        % ",".join("?" * len(final_sources)),
        final_sources,
    ).fetchone()[0]
    provisional = current.execute(
        "SELECT count(*) FROM grant_observation WHERE state='provisional_favorable' AND source LIKE 'fuenlabrada_%'"
    ).fetchone()[0]
    admitted_admin_new = [r for r in s60_admin_new if r["entity_type"] != "administrator_reference"]
    admin_contact_count = sum(
        bool(r["phone"] or r["email"] or r["website"]) for r in admitted_admin_new
    )
    admin_contact_channels = {
        "phone": sum(bool(r["phone"]) for r in admitted_admin_new),
        "email": sum(bool(r["email"]) for r in admitted_admin_new),
        "website": sum(bool(r["website"]) for r in admitted_admin_new),
    }
    admin_desk_count = sum(r["entity_type"] == "administrator_desk" for r in s60_admin_new)
    admin_individual_count = sum(
        r["entity_type"] == "administrator_individual" for r in s60_admin_new
    )
    rehab_contact_count = sum(bool(r["phone"] or r["email"] or r["website"]) for r in s60_rehab)
    aid_observation_count = current.execute(
        "SELECT count(*) FROM grant_observation WHERE source IN (%s)"
        % ",".join("?" * len(final_sources)),
        final_sources,
    ).fetchone()[0]
    address_documented_award_rows = 0
    parcel_documented_award_rows = 0
    for (payload_text,) in current.execute(
        "SELECT o.payload_json FROM observation o WHERE o.source IN (%s)"
        % ",".join("?" * len(final_sources)),
        final_sources,
    ):
        payload = _json(payload_text, {})
        address_documented_award_rows += bool(payload.get("address") or payload.get("address_text"))
        parcel_documented_award_rows += bool(
            payload.get("cadastral_reference") or payload.get("parcel_ref")
        )
    base_signatures = {
        (r[0], r[1], r[2])
        for r in base.execute(
            "SELECT nif,amount_cents,granted_on FROM grant_observation WHERE nif IS NOT NULL AND amount_cents IS NOT NULL AND granted_on IS NOT NULL"
        )
    }
    exact_crosswalk_matches = 0
    for r in current.execute(
        "SELECT source_id,nif,amount_cents,granted_on FROM grant_observation WHERE source IN (%s)"
        % ",".join("?" * len(final_sources)),
        final_sources,
    ):
        if r[1] and r[2] is not None and r[3] and (r[1], r[2], r[3]) in base_signatures:
            exact_crosswalk_matches += 1
    s60_signatures: dict[tuple[Any, ...], set[str]] = defaultdict(set)
    s60_signature_rows: dict[tuple[Any, ...], int] = defaultdict(int)
    for row in current.execute(
        "SELECT source,nif,amount_cents,granted_on FROM grant_observation WHERE source IN (%s)"
        % ",".join("?" * len(final_sources)),
        final_sources,
    ):
        if row[1] and row[2] is not None and row[3]:
            signature = (row[1], row[2], row[3])
            s60_signatures[signature].add(row[0])
            s60_signature_rows[signature] += 1
    cross_source_duplicate_signatures = [
        signature for signature, sources in s60_signatures.items() if len(sources) > 1
    ]
    new_community_count = len(new_nifs)
    tracker = sqlite3.connect(f"file:{Path(tracker_path).resolve()}?mode=ro", uri=True)
    tracker_batches = tracker.execute(
        "SELECT status,count(*),sum(raw_records IS NULL) FROM s60_batch GROUP BY status"
    ).fetchall()
    tracker_territory_batches = tracker.execute(
        """SELECT t.level,count(DISTINCT b.territory_id),count(*)
           FROM s60_batch b JOIN s60_territory t USING(territory_id)
           GROUP BY t.level"""
    ).fetchall()
    tracker_sources = tracker.execute("SELECT count(*) FROM s60_source").fetchone()[0]
    tracker.close()
    metrics = {
        "checked_on": checked_on,
        "baseline": "data/private/session_59/master_session59.sqlite",
        "current": "data/private/session_60/master_session60.sqlite",
        "administrators": {
            "canonical_s59": baseline_admin_profiles,
            "canonical_s60": current.execute(
                "SELECT count(*) FROM professional WHERE role='administrator'"
            ).fetchone()[0],
            "canonical_desks_s59": baseline_admin_desks,
            "new_unique_desk_observations_s60": admin_desk_count,
            "new_individual_professionals_s60": admin_individual_count,
            "contactable_new_unique_s60": admin_contact_count,
            "new_contact_channels_s60": admin_contact_channels,
            "canonical_s59_contact_channels": {
                "phone": baseline_admin_channels[0],
                "email": baseline_admin_channels[1],
                "website": baseline_admin_channels[2],
                "any": baseline_admin_channels[3],
            },
            "strong_matches_existing_baseline_s60_not_merged": sum(
                r["duplicate_status"] != "new_observation" for r in s60_admin
            ),
            "references_pending_s60": len(s60_admin_refs),
            "new_A_B_C_counts": {
                str(level): current.execute(
                    "SELECT count(*) FROM session60_professional_observation WHERE entity_type IN ('administrator_desk','administrator_individual') AND duplicate_status='new_observation' AND evidence_level=?",
                    (level,),
                ).fetchone()[0]
                for level in "ABC"
            },
        },
        "rehabilitators": {
            "canonical_s59": baseline_rehab,
            "canonical_s60": current.execute(
                "SELECT count(*) FROM professional WHERE role='contractor'"
            ).fetchone()[0],
            "new_candidate_entities_s60": len(s60_rehab),
            "contactable_new_candidates_s60": rehab_contact_count,
            "evidence_counts": {
                str(level): sum(r["evidence_level"] == level for r in s60_rehab) for level in "ABC"
            },
        },
        "communities": {
            "canonical_h_s59": len(baseline_nifs),
            "canonical_h_s60": len(current_communities),
            "new_unique_h_s60": new_community_count,
            "new_unique_h_with_final_residential_award_evidence_s60": len(
                new_residential_beneficiary_h
            ),
            "unique_h_beneficiaries_in_s60_award_sources": len(
                {n for n in final_nifs if str(n).startswith("H")}
            ),
            "scope_note": "Madrid open-data beneficiary identities have municipality-level call scope only; no work address is assigned.",
            "private_reference_rows_s60": current.execute(
                "SELECT count(*) FROM session60_community_reference"
            ).fetchone()[0],
        },
        "funding": {
            "canonical_bdns_grants_s59": baseline_bdns,
            "canonical_bdns_grants_s60": canonical_bdns,
            "new_municipal_final_award_observations_s60": new_final_awards,
            "new_municipal_provisional_awards_s60": provisional,
            "new_award_observations_all_sources_including_provisional": aid_observation_count
            + provisional,
            "new_final_award_rows_with_documented_address": address_documented_award_rows,
            "new_final_award_rows_with_cadastral_reference": parcel_documented_award_rows,
            "exact_existing_nif_amount_date_crosswalk_candidates": exact_crosswalk_matches,
            "cross_source_exact_nif_amount_date_duplicate_signature_groups": len(
                cross_source_duplicate_signatures
            ),
            "cross_source_duplicate_observation_rows_in_those_groups": sum(
                s60_signature_rows[sig] for sig in cross_source_duplicate_signatures
            ),
            "note": "S60 municipal award sources are not BDNS canonical grants; no automatic equivalence or payment/completion inferred.",
        },
        "territory": {
            "municipalities": len(municipality_out),
            "madrid_official_neighborhoods": len(neighborhood_out),
            "municipalities_with_new_admin_office": sum(
                bool(r["new_admin_entities_with_office_s60"]) for r in municipality_out
            ),
            "municipalities_with_new_rehab_office": sum(
                bool(r["new_rehab_entities_with_office_s60"]) for r in municipality_out
            ),
            "municipalities_with_s60_search_logs": sum(
                r["s60_sources_examined"] > 0 for r in municipality_out
            ),
            "madrid_neighborhoods_with_s60_query_log": sum(
                r["investigation_status"] == "partial_s60" for r in neighborhood_out
            ),
            "madrid_neighborhoods_with_new_admin_office": sum(
                r["new_admin_office_profiles_s60"] > 0 for r in neighborhood_out
            ),
        },
        "acquisition_tracker": {
            "sources": tracker_sources,
            "batches_by_status": {str(row[0]): row[1] for row in tracker_batches},
            "batches_with_unknown_raw_volume": sum(int(row[2] or 0) for row in tracker_batches),
            "territories_with_batches_by_level": {
                str(row[0]): {"territories": row[1], "batches": row[2]}
                for row in tracker_territory_batches
            },
        },
        "acquisition": {
            "raw_professional_observations": current.execute(
                "SELECT count(*) FROM session60_professional_observation"
            ).fetchone()[0],
            "new_unique_professional_entities": current.execute(
                "SELECT count(*) FROM session60_professional_observation WHERE duplicate_status='new_observation' AND entity_type!='administrator_reference'"
            ).fetchone()[0],
            "strong_matches_existing_not_merged_professional_observations": current.execute(
                "SELECT count(*) FROM session60_professional_observation WHERE duplicate_status!='new_observation'"
            ).fetchone()[0],
            "administrator_references_pending": len(s60_admin_refs),
            "new_unique_community_h": new_community_count,
            "new_award_events": new_final_awards,
            "sources_with_records": len(source_rows),
        },
        "quality": {
            "integrity_check": current.execute("PRAGMA integrity_check").fetchone()[0],
            "foreign_key_errors": len(current.execute("PRAGMA foreign_key_check").fetchall()),
            "no_records_inferred_from_empty_searches": True,
        },
    }
    (output / "before_after_metrics.json").write_text(
        json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (output / "before_after_metrics.json").chmod(0o600)
    (output / "source_access_register.json").write_text(
        json.dumps(
            {"checked_on": checked_on, "sources": _source_access(acquisition)},
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (output / "source_access_register.json").chmod(0o600)
    base.close()
    current.close()
    return metrics
