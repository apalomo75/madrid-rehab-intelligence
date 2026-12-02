"""Reproducible, privacy-minimized reports for the S61 private acquisition run."""

from __future__ import annotations

import csv
import json
import sqlite3
from pathlib import Path
from typing import Any


def _count(db: sqlite3.Connection, query: str, params: tuple[Any, ...] = ()) -> int:
    return int(db.execute(query, params).fetchone()[0])


def build_reports(base_path: str | Path, master_path: str | Path, outdir: str | Path) -> dict[str, Any]:
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    base = sqlite3.connect(f"file:{Path(base_path)}?mode=ro", uri=True)
    master = sqlite3.connect(master_path)
    master.row_factory = sqlite3.Row

    metrics: dict[str, Any] = {"checked_on": "2026-12-02", "base": str(base_path), "master": str(master_path)}
    for label, db in (("s60", base), ("s61", master)):
        metrics[label] = {
            "administrators_canonical": _count(db, "SELECT count(*) FROM professional WHERE role='administrator'"),
            "administrator_desks": _count(db, "SELECT count(*) FROM administrator_desk"),
            "administrators_canonical_with_any_contact": _count(db, "SELECT count(*) FROM professional WHERE role='administrator' AND (coalesce(phone,'')<>'' OR coalesce(email,'')<>'' OR coalesce(website,'')<>'')"),
            "rehabilitators_canonical": _count(db, "SELECT count(*) FROM professional WHERE role='contractor'"),
            "rehabilitators_canonical_with_any_contact": _count(db, "SELECT count(*) FROM professional WHERE role='contractor' AND (coalesce(phone,'')<>'' OR coalesce(email,'')<>'' OR coalesce(website,'')<>'')"),
            "communities_canonical_h": _count(db, "SELECT count(*) FROM community WHERE nif LIKE 'H%'"),
            "bdns_canonical_grants": _count(db, "SELECT count(*) FROM grant_event WHERE id LIKE 'bdns:%'"),
            "s55b_admin_references_d": _count(db, "SELECT count(*) FROM session55b_prospect WHERE entity_type='administrator' AND admission_level='D'"),
            "s55b_community_references": _count(db, "SELECT count(*) FROM session55b_prospect WHERE entity_type='community'"),
            "s55b_partial_aid_observations": _count(db, "SELECT count(*) FROM session55b_aid_observation"),
            "session60_professional_observations": _count(db, "SELECT count(*) FROM session60_professional_observation"),
            "session60_community_references": _count(db, "SELECT count(*) FROM session60_community_reference"),
        }

    new_rows = master.execute("""
        SELECT observation_id,source_name,source_record_id,entity_type,display_name,
               evidence_level,admission_status,office_municipality,phone,email,website,
               canonical_match,source_urls_json
        FROM session61_professional_observation
        WHERE source_name IN ('admin_capital','admin_province','rehabilitators')
        ORDER BY source_name,display_name
    """).fetchall()
    categories = {
        "administrator": {"identified": 0, "contact_usable": 0, "contact_unverified": 0, "without_contact": 0, "enriched_existing": 0, "references": 0},
        "administrator_individual": {"identified": 0, "contact_usable": 0, "contact_unverified": 0, "without_contact": 0, "enriched_existing": 0, "references": 0},
        "rehabilitator": {"identified": 0, "contact_usable": 0, "contact_unverified": 0, "without_contact": 0, "enriched_existing": 0, "references": 0},
    }
    new_professional_path = out / "new_professionals.csv"
    with new_professional_path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["observation_id", "source", "entity_type", "evidence_level", "status", "office_municipality", "has_phone", "has_email", "has_website", "cross_session_match"])
        for row in new_rows:
            category = row["entity_type"]
            status = row["admission_status"]
            if status in {"prior_observation_retained", "prior_candidate_retained"}:
                continue
            data = categories.setdefault(category, {"identified": 0, "contact_usable": 0, "contact_unverified": 0, "without_contact": 0, "enriched_existing": 0, "references": 0})
            if status == "reference_only":
                data["references"] += 1
            elif status == "enrichment_existing":
                data["enriched_existing"] += 1
            else:
                data["identified"] += 1
                if status in {"contact_usable", "contact_unverified"}:
                    data[status] += 1
                elif status == "identified_without_contact":
                    data["without_contact"] += 1
            writer.writerow([row["observation_id"], row["source_name"], category, row["evidence_level"], status, row["office_municipality"], bool(row["phone"]), bool(row["email"]), bool(row["website"]), bool(row["canonical_match"])])

    metrics["session61_professionals"] = categories
    field_detail: dict[str, dict[str, int]] = {}
    for role in ("administrator", "administrator_individual", "rehabilitator"):
        eligible = master.execute("""SELECT phone,email,website,office_address,office_municipality,
                   specialties_json,service_areas_json,evidence_level,admission_status
            FROM session61_professional_observation
            WHERE source_name IN ('admin_capital','admin_province','rehabilitators')
              AND entity_type=? AND admission_status NOT IN ('prior_observation_retained','prior_candidate_retained','reference_only')""", (role,)).fetchall()
        field_detail[role] = {
            "new_or_enriched_rows": len(eligible),
            "with_phone_field": sum(bool(row[0]) for row in eligible),
            "with_email_field": sum(bool(row[1]) for row in eligible),
            "with_website_field": sum(bool(row[2]) for row in eligible),
            "with_office_address": sum(bool(row[3]) for row in eligible),
            "with_municipality": sum(bool(row[4]) for row in eligible),
            "with_declared_specialty": sum(row[5] not in ("[]", "null", "") for row in eligible),
            "with_service_area_claim": sum(row[6] not in ("[]", "null", "") for row in eligible),
            "level_D": sum(row[7] == "D" for row in eligible),
            "pending_enrichment": sum(row[8] in {"identified_without_contact", "contact_unverified"} for row in eligible),
        }
    metrics["session61_professional_field_coverage"] = field_detail
    metrics["session61_professional_observation_rows_including_prior_recovery"] = _count(master, "SELECT count(*) FROM session61_professional_observation")
    metrics["session61_prior_professional_candidate_rows_retained"] = _count(master, "SELECT count(*) FROM session61_professional_observation WHERE admission_status='prior_candidate_retained'")
    metrics["session61_prior_professional_candidate_rows_with_any_channel"] = _count(master, "SELECT count(*) FROM session61_professional_observation WHERE admission_status='prior_candidate_retained' AND (coalesce(phone,'')<>'' OR coalesce(email,'')<>'' OR coalesce(website,'')<>'')")
    metrics["session61_prior_professional_reobservations"] = _count(master, "SELECT count(*) FROM session61_professional_observation WHERE admission_status='prior_observation_retained'")
    metrics["session61_strong_or_weak_cross_session_match_observations"] = _count(master, "SELECT count(*) FROM session61_professional_observation WHERE canonical_match IS NOT NULL")
    metrics["session61_professional_match_breakdown"] = {
        "tax_id_exact": _count(master, "SELECT count(*) FROM session61_professional_observation WHERE canonical_match LIKE 'tax_id:%'"),
        "domain_exact": _count(master, "SELECT count(*) FROM session61_professional_observation WHERE canonical_match LIKE 'domain:%'"),
        "name_only_candidate_not_merged": _count(master, "SELECT count(*) FROM session61_professional_observation WHERE canonical_match LIKE 'name_candidate:%'"),
    }
    metrics["session61_admin_entities_identified"] = categories["administrator"]["identified"] + categories["administrator_individual"]["identified"]
    metrics["session61_admin_new_desk_candidates"] = categories["administrator"]["identified"]
    metrics["session61_admin_new_individuals"] = categories["administrator_individual"]["identified"]
    metrics["session61_admin_A_B_contact_usable"] = categories["administrator"]["contact_usable"] + categories["administrator_individual"]["contact_usable"]
    metrics["session61_admin_D_channels_unverified"] = categories["administrator"]["contact_unverified"] + categories["administrator_individual"]["contact_unverified"]
    metrics["session61_admin_without_channel"] = categories["administrator"]["without_contact"] + categories["administrator_individual"]["without_contact"]
    metrics["session61_rehabilitator_net_new"] = categories["rehabilitator"]["identified"]
    metrics["session61_rehabilitator_A_B_or_C_with_channel"] = categories["rehabilitator"]["contact_usable"]
    metrics["session61_rehabilitator_enrichment_of_existing"] = categories["rehabilitator"]["enriched_existing"]

    hrefs = master.execute("""SELECT source_name,source_record_id,municipality,evidence_level,administrative_state,nif
        FROM session61_community_reference ORDER BY source_name,source_record_id""").fetchall()
    with (out / "new_communities.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["source", "source_record_id", "municipality", "evidence_level", "administrative_state", "has_h_nif"])
        for row in hrefs:
            if row[0] in {"cm_rivas_covibar2", "madrid_open_grants_2016"}:
                writer.writerow([row[0], row[1], row[2], row[3], row[4], bool(row[5] and row[5].startswith("H"))])
    with (out / "new_grants.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["source", "source_record_id", "municipality", "program", "administrative_state", "has_amount", "has_address", "payment_status", "works_status"])
        for row in master.execute("""SELECT source_name,source_record_id,municipality,program,administrative_state,amount_cents,address,payment_status,works_status FROM session61_award_observation ORDER BY source_name,source_record_id"""):
            writer.writerow([row[0], row[1], row[2], row[3], row[4], row[5] is not None, bool(row[6]), row[7], row[8]])

    metrics["session61_community_references_added"] = _count(master, "SELECT count(*) FROM session61_community_reference WHERE source_name IN ('cm_rivas_covibar2','madrid_open_grants_2016')")
    metrics["session61_new_h_nif_references"] = _count(master, "SELECT count(DISTINCT nif) FROM session61_community_reference WHERE source_name IN ('cm_rivas_covibar2','madrid_open_grants_2016') AND nif LIKE 'H%'")
    metrics["session61_rivas_approved_beneficiary_references"] = _count(master, "SELECT count(*) FROM session61_award_observation WHERE source_name='cm_rivas_covibar2' AND administrative_state='approved_beneficiary_list_not_payment'")
    metrics["session61_historical_madrid_ite_rows"] = _count(master, "SELECT count(*) FROM session61_award_observation WHERE source_name='madrid_open_grants_2016'")
    metrics["session61_residential_award_amount_cents"] = _count(master, "SELECT coalesce(sum(amount_cents),0) FROM session61_award_observation WHERE source_name='cm_rivas_covibar2' AND administrative_state='approved_beneficiary_list_not_payment'")
    metrics["session61_historical_ite_amount_cents"] = _count(master, "SELECT coalesce(sum(amount_cents),0) FROM session61_award_observation WHERE source_name='madrid_open_grants_2016'")
    metrics["session61_award_observation_rows"] = _count(master, "SELECT count(*) FROM session61_award_observation")
    try:
        prior_metrics = json.loads(Path("reports/session_60/before_after_metrics.json").read_text(encoding="utf-8"))
        prior_h_beneficiaries = int(prior_metrics["communities"]["unique_h_beneficiaries_in_s60_award_sources"])
    except (OSError, KeyError, TypeError, ValueError, json.JSONDecodeError):
        prior_h_beneficiaries = None
    metrics["residential_award_beneficiary_context"] = {
        "s60_distinct_h_beneficiaries_in_s60_award_sources": prior_h_beneficiaries,
        "s61_new_approved_covibar_h_beneficiaries": metrics["session61_rivas_approved_beneficiary_references"],
        "combined_distinct_if_no_cross_source_overlap": None if prior_h_beneficiaries is None else prior_h_beneficiaries + metrics["session61_rivas_approved_beneficiary_references"],
        "qualification": "S60 source-set H beneficiary count plus S61 Covibar beneficiaries; not all are confirmed paid or completed works."
    }
    metrics["session61_new_bdns_canonical_concessions"] = metrics["s61"]["bdns_canonical_grants"] - metrics["s60"]["bdns_canonical_grants"]
    metrics["session61_community_reference_lanes"] = {source: count for source, count in master.execute("SELECT source_name,count(*) FROM session61_community_reference GROUP BY source_name")}

    # Cumulative municipality coverage extends the S60 179-municipality table;
    # office presence is kept separate from declared service claims.
    territory_source = Path("reports/session_60/municipality_coverage.csv")
    if territory_source.exists():
        with territory_source.open(encoding="utf-8-sig", newline="") as stream:
            territory_rows = list(csv.DictReader(stream))
        by_name = {row["municipality"].casefold(): row for row in territory_rows}
        for row in territory_rows:
            row["s61_new_admin_office_candidates"] = "0"
            row["s61_new_rehab_office_candidates"] = "0"
            row["s61_new_h_community_references"] = "0"
            row["s61_new_approved_residential_award_references"] = "0"
        for row in master.execute("""SELECT entity_type,admission_status,office_municipality FROM session61_professional_observation
                 WHERE source_name IN ('admin_capital','admin_province','rehabilitators')"""):
            if not row[2] or row[1] in {"prior_observation_retained","prior_candidate_retained","reference_only","enrichment_existing"}:
                continue
            target = by_name.get(row[2].casefold())
            if target:
                key = "s61_new_rehab_office_candidates" if row[0] == "rehabilitator" else "s61_new_admin_office_candidates"
                target[key] = str(int(target[key]) + 1)
        for row in master.execute("""SELECT municipality,count(DISTINCT nif) FROM session61_community_reference
                 WHERE source_name IN ('cm_rivas_covibar2','madrid_open_grants_2016') AND nif LIKE 'H%' GROUP BY municipality"""):
            if row[0] and row[0].casefold() in by_name:
                target = by_name[row[0].casefold()]
                target["s61_new_h_community_references"] = str(row[1])
        for row in master.execute("""SELECT municipality,count(*) FROM session61_award_observation
                 WHERE source_name='cm_rivas_covibar2' AND administrative_state='approved_beneficiary_list_not_payment' GROUP BY municipality"""):
            if row[0] and row[0].casefold() in by_name:
                by_name[row[0].casefold()]["s61_new_approved_residential_award_references"] = str(row[1])
        with (out / "municipality_coverage_cumulative.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(territory_rows[0].keys()))
            writer.writeheader()
            writer.writerows(territory_rows)

    neighborhood_source = Path("reports/session_60/madrid_neighborhood_coverage.csv")
    if neighborhood_source.exists():
        with neighborhood_source.open(encoding="utf-8-sig", newline="") as stream:
            neighborhood_rows = list(csv.DictReader(stream))
        targets = {"Palacio", "Acacias", "Palos de la Frontera", "Guindalera", "Berruguete", "Numancia", "Moratalaz", "Moscardó", "Villaverde Alto", "Abrantes", "Orcasitas"}
        for row in neighborhood_rows:
            row["s61_query_target"] = "yes" if row["neighborhood"] in targets else "no"
            row["s61_new_exact_neighborhood_office_confirmations"] = "0"
        with (out / "madrid_neighborhood_coverage.csv").open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=list(neighborhood_rows[0].keys()))
            writer.writeheader()
            writer.writerows(neighborhood_rows)

    sources = [
        {"source":"Company first-party websites — Madrid capital","raw_records":15,"unique_candidates":13,"net_new_entities_before_identity-review":13,"contactable_A_B":10,"other_channel_with_D_evidence":1,"prior_duplicates_rejected":5,"quality":"A/B/C plus one D historical advertisement","restriction":"Private research; no blanket redistribution or unsolicited marketing permission established; no bulk extraction."},
        {"source":"Company first-party websites — provincial municipalities","raw_records":25,"unique_candidates":11,"net_new_A_B":10,"contactable_A_B":10,"D_references":1,"prior_session_reobservations":14,"prior_candidates_retained":74,"duplicates_not_added":8,"quality":"A/B for ten; D for Sancarser pending direct-page review","restriction":"Private research; no blanket redistribution permission established; no bulk extraction."},
        {"source":"Rehabilitator first-party websites and ANETVA article","raw_records":6,"distinguishable_candidates":6,"net_new_after_cross_session_match":5,"contact_channel_candidates":5,"enriched_existing":1,"named_address_specific_works":0,"quality":"B/C; no CIF required; one duplicate/enrichment retained as existing","restriction":"Private internal use; terms for redistribution not evaluated."},
        {"source":"Comunidad de Madrid BOCM — ARRUR Covibar phase 2","raw_records":36,"new_unique_h_nif":36,"approved_beneficiary_references":35,"excluded_applicant_references":1,"quality":"NIFs published and checksum validated; award not equal to payment/works","restriction":"Private analysis; no explicit reuse license confirmed."},
        {"source":"Ayuntamiento de Madrid open grants 2016 CSV","raw_records":4386,"relevant_community_rows":1,"new_h_nif_references":1,"grant_list_observations":1,"quality":"CC BY 4.0; ITE 2012 call, no address, payment or works evidence","restriction":"Retain attribution; not a BDNS canonical concession."},
        {"source":"Ayuntamiento de Madrid open grants 2014–2015 CSVs","raw_records":64410,"relevant_community_rows":0,"new_entities":0,"quality":"Historic files scanned; no residential-owner community award row matched the targeted screen","restriction":"CC BY 4.0; keep scan criteria in run notes."},
    ]
    with (out / "source_productivity.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        fields = sorted({key for row in sources for key in row})
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(sources)
    (out / "source_access_register.json").write_text(json.dumps({
        "checked_on":"2026-12-02",
        "sources": [
            {"name":"CAFMadrid member finder","url":"https://cafmadrid.es/su-administrador-esta-colegiado/","status":"manual access/authorized structured export not established in this sprint","action":"Request or confirm a permitted export or API; do not bulk scrape the finder."},
            {"name":"PresidenteDeLaComunidad Madrid directory","url":"https://www.presidentedelacomunidad.es/administradores-fincas/madrid","status":"previously assessed; no authorized full export confirmed","action":"Request permission/export; its declared entry count is not a unique-firm count."},
            {"name":"Brekiadata administrators","url":"https://www.brekiadata.com/actividad/administradores-de-fincas/","status":"commercial dataset; no purchase or account made","action":"Request a sample, price, license and private-use terms before acquisition."},
            {"name":"ANERR member directory","url":"https://www.anerr.es/","status":"directory data not bulk-extracted","action":"Request permission/structured member export if broad coverage is needed."},
            {"name":"ANETVA","url":"https://www.anetva.org/","status":"one public member article used; no broad export confirmed","action":"Confirm license/access for any member data export."},
            {"name":"Company first-party pages","url":"https://www.cano-cernuda.es/","status":"productive for targeted verification; no bulk extraction","action":"Continue bounded individual research; review terms before external redistribution."},
            {"name":"Comunidad de Madrid Covibar resolution","url":"https://www.comunidad.madrid/sites/default/files/doc/vivienda/fom_reg_urb_rur_conces_rivas_b_covibar_f_2.pdf","status":"36 source rows processed; 35 approved and 1 excluded","action":"Use the resolution and any future amendments; verify later payment/completion documents separately."},
            {"name":"Madrid open grants dataset","url":"https://datos.madrid.es/dataset/300349-0-subvenciones/information","status":"2014–2016 yearly resources already captured locally; 2017–2018 and later sources already in prior baseline","action":"Process only new annual updates/resources; retain CC BY 4.0 attribution."}
        ]
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    (out / "historical_admission_recovery.json").write_text(json.dumps({
        "checked_on":"2026-12-02",
        "method":"Cross-session review of S55B admission audit and the S60 inherited prospect/observation tables; records were re-exposed in S61 private query lanes, not promoted to canonical without evidence.",
        "recovered_or_retained": {
            "S45_S60_prior_unpromoted_professional_candidates": metrics["session61_prior_professional_candidate_rows_retained"],
            "prior_candidate_rows_with_any_channel": metrics["session61_prior_professional_candidate_rows_with_any_channel"],
            "prior_D_administrator_references_inherited": metrics["s61"]["s55b_admin_references_d"],
            "prior_rehab_B_candidates_inherited": _count(master,"SELECT count(*) FROM session55b_prospect WHERE entity_type='rehabilitator' AND admission_level='B'"),
            "community_refs_without_H_NIF_inherited": metrics["s61"]["s55b_community_references"],
            "partial_aid_observations_preserved": metrics["s61"]["s55b_partial_aid_observations"],
            "previous_session_reobservations": metrics["session61_prior_professional_reobservations"]
        },
        "non_admission_reasons":"No canonical promotion due unconfirmed current activity, unresolved identity, weak name-only candidate match, stale/historical contact, or lack of direct page evidence. Records remain available in C/D intake lanes.",
        "not_counted_as_S61_net_new":True
    }, ensure_ascii=False, indent=2), encoding="utf-8")

    # Keep candidate report rows useful without copying business contacts or H identifiers.
    with (out / "new_administrators.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["observation_id", "source", "entity_type", "evidence_level", "status", "office_municipality", "any_contact_channel", "cross_session_match"])
        for row in new_rows:
            if row["entity_type"] not in {"administrator", "administrator_individual"} or row["admission_status"] in {"prior_observation_retained", "prior_candidate_retained"}:
                continue
            writer.writerow([row["observation_id"], row["source_name"], row["entity_type"], row["evidence_level"], row["admission_status"], row["office_municipality"], bool(row["phone"] or row["email"] or row["website"]), bool(row["canonical_match"])])
    with (out / "new_rehabilitators.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["observation_id", "source", "evidence_level", "status", "office_municipality", "any_contact_channel", "cross_session_match"])
        for row in new_rows:
            if row["entity_type"] == "rehabilitator":
                writer.writerow([row["observation_id"], row["source_name"], row["evidence_level"], row["admission_status"], row["office_municipality"], bool(row["phone"] or row["email"] or row["website"]), bool(row["canonical_match"])])

    base.close()
    master.close()
    (out / "before_after_metrics.json").write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    return metrics

