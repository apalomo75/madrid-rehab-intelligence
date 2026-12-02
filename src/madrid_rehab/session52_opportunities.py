"""Reproducible, evidence-separated outputs for Session 52 opportunity analysis."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[2]
RESEARCH = ROOT / "reports/session_52/research"
NEED_PATH = RESEARCH / "need_analysis.json"
FUNDING_PATH = RESEARCH / "funding_errp.json"
HISTORY_PATH = RESEARCH / "history_saturation.json"
SUMMARY_PATH = ROOT / "data/processed/territorial_summary/session_43_01/summary.json"
REPORT_DIR = ROOT / "reports/session_52"
PRIVATE_DIR = ROOT / "data/private/session_52"


def _read(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def _csv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _write_geographic_layers(report_dir: Path) -> int:
    """Join metrics to existing S43 geometries and validated municipal boundaries."""
    import pandas as pd
    from pyproj import Transformer
    from shapely import wkt
    from shapely.geometry import mapping
    from shapely.ops import transform

    metric_path = report_dir / "territorial_ranking.csv"
    with metric_path.open(encoding="utf-8-sig", newline="") as handle:
        metrics = {row["territory_id"]: row for row in csv.DictReader(handle)}
    source = _read(ROOT / "data/processed/territorial_summary/session_43_01/geometry.geojson")
    features = {feature["properties"]["territory_id"]: feature for feature in source["features"]}
    transformer = Transformer.from_crs("EPSG:25830", "EPSG:4326", always_xy=True)
    municipalities = pd.read_parquet(ROOT / "data/processed/territory/session_12_1_final_01/municipality_boundaries.parquet")
    # S43 already contains Madrid and Parla municipal geometries; retain those canonical features.
    existing_municipality_codes = {
        tid.split(":", 1)[1] for tid in features if tid.startswith("municipality:")
    }
    for row in municipalities.itertuples(index=False):
        code = str(row.municipality_code)
        tid = f"municipality:{code}"
        if code in existing_municipality_codes:
            continue
        geometry = transform(transformer.transform, wkt.loads(row.geometry_wkt))
        features[tid] = {"type": "Feature", "properties": {"territory_id": tid}, "geometry": mapping(geometry)}
    for tid, feature in features.items():
        feature["properties"].update(metrics.get(tid, {}))
        feature["properties"].setdefault("territory_id", tid)
        programs: list[str] = []
        try:
            from madrid_rehab.session45_funding import SIERRA_OESTE

            if tid.startswith("municipality:") and tid.split(":", 1)[1] in SIERRA_OESTE:
                special = "; El Escorial: Peralejo only" if tid == "municipality:28054" else ""
                programs.append(f"BDNS-940275; eligible damaged habitual homes only{special}")
        except ImportError:
            pass
        if tid == "municipality:28079":
            programs.append("BDNS-908939; Madrid ZETU/ZIRE; closed call, 2027 budget annuality")
        if tid in {"neighborhood:121", "neighborhood:172", "neighborhood:086", "neighborhood:104"}:
            programs.append("Plan Transforma; contextual barrio only, exact area perimeter required")
        feature["properties"]["layer_funding"] = " | ".join(programs) if programs else None
        feature["properties"]["layer_need"] = "pre-1980 age proxy; not untreated status"
        feature["properties"]["layer_history"] = "separate source counts; possible overlaps"
        feature["properties"]["layer_saturation"] = "not_demonstrable"
    collection = {"type": "FeatureCollection", "name": "session52_opportunity_layers", "features": list(features.values())}
    (report_dir / "opportunity_layers.geojson").write_text(json.dumps(collection, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return len(features)


def _territory_key(row: dict[str, Any]) -> str:
    return str(row.get("territory_id") or "")


def build_outputs(
    need: dict[str, Any],
    funding: dict[str, Any],
    history: dict[str, Any],
    summary: dict[str, Any],
    report_dir: Path = REPORT_DIR,
    private_dir: Path = PRIVATE_DIR,
) -> dict[str, Any]:
    observations = need.get("territorial_observations", [])
    history_rows = [
        row
        for row in summary.get("rows", [])
        if row.get("aggregation") == "source_total"
    ]
    historic_by_territory: dict[str, dict[str, dict[str, Any]]] = {}
    for row in history_rows:
        historic_by_territory.setdefault(_territory_key(row), {})[str(row.get("source"))] = row

    funding_rows: list[dict[str, Any]] = []
    for program in funding.get("programs", []):
        evidence = program.get("evidence") or []
        sources = program.get("sources") or []
        funding_rows.append(
            {
                "program_id": program.get("id"),
                "program": program.get("name"),
                "status": program.get("status"),
                "amount_eur": program.get("amount_eur"),
                "amount_kind": program.get("amount_kind"),
                "annuality": program.get("annuality"),
                "territory": program.get("territorial_assignment"),
                "new_applications_2027": program.get("new_applications_2027"),
                "confidence": program.get("confidence"),
                "limitations": " | ".join(program.get("limitations") or []),
                "evidence": " | ".join(str(x) for x in evidence),
                "sources": " | ".join(str(x.get("url")) for x in sources),
                "checked_on": funding.get("checked_on"),
            }
        )

    # More granular official municipal allocation already normalized in S45.
    # Use annual amounts so the five-area total is never represented as a 2027 budget.
    funding_rows = [r for r in funding_rows if r.get("program_id") != "MADRID_TRANSFORMA_TU_BARRIO_2026_2027"]
    funding_rows.extend([
        *[
            {
                "program_id": "MADRID_TRANSFORMA_TU_BARRIO_2026_2027",
                "program": f"Plan Transforma tu Barrio 2026 — {area}",
                "status": "closed; 2027 execution allocation",
                "amount_eur": 500000, "amount_kind": "annual territorial allocation; execution of closed call",
                "annuality": 2027, "territory": f"{area}, Madrid",
                "new_applications_2027": "No; call closed 2026-10-15",
                "confidence": "high; BOCM allocation by area",
                "limitations": "Does not establish funds remaining, award/payments, or new applications; exact eligibility perimeter applies",
                "evidence": "500,000 EUR 2027 annual allocation",
                "sources": "https://bocm.es/boletin/CM_Orden_BOCM/2026/06/15/BOCM-20260615-44.PDF",
                "checked_on": funding.get("checked_on"),
            }
            for area in ("San Cristóbal de los Ángeles", "Poblado Dirigido de Fuencarral-Santa Ana", "Puerto Chico")
        ],
        {
            "program_id": "BDNS-908939",
            "program": "Plan Rehabilita Madrid 2026",
            "status": "closed; 2027 planned awards/works under 2026 call",
            "amount_eur": 20000000,
            "amount_kind": "2027 project annuality; conditional on credit, not new 2027 intake",
            "annuality": 2027,
            "territory": "Madrid capital ZETU/ZIRE, no neighborhood budget split",
            "new_applications_2027": "No verified; 2026 window closed",
            "confidence": "medium-high; official call and municipal draft budget annuality",
            "limitations": "Annuality is not a new concession or guaranteed payment; do not sum with regional 112m headline",
            "evidence": "Official 2026 call budget 50m; municipal 2027 draft budget annuality 20m",
            "sources": "https://www.bocm.es/boletin/CM_Orden_BOCM/2026/06/02/BOCM-20260602-59.PDF | https://www.infosubvenciones.es/bdnstrans/GE/es/convocatoria/908939 | https://www.madrid.es/UnidadesDescentralizadas/Presupuestos/PresupuestosAnuales/Ppto2027/Proyecto2027/FicherosProyecto2027/Tomo_4_proyecto_2027.pdf#page=63",
            "checked_on": funding.get("checked_on"),
        },
    ])

    history_index: dict[str, dict[str, Any]] = {}
    if isinstance(history, dict):
        for collection in ("neighborhoods_madrid", "districts_madrid"):
            for item in history.get(collection, []):
                history_index[_territory_key(item)] = item
        for item in history.get("municipal_direct_address_totals", []):
            if item.get("territory_id"):
                history_index.setdefault(_territory_key(item), {}).update(item)
    eligible_age = [
        r for r in observations
        if r.get("level") == "neighborhood"
        and (r.get("objects_with_usable_year") or 0) >= 30
        and (r.get("year_coverage_share") or 0) >= 0.8
    ]
    age_share_ranks = {
        _territory_key(r): i
        for i, r in enumerate(sorted(eligible_age, key=lambda x: x.get("pre_1980_share_of_dated_residential_objects") or 0, reverse=True), 1)
    }
    age_count_ranks = {
        _territory_key(r): i
        for i, r in enumerate(sorted(eligible_age, key=lambda x: x.get("objects_pre_1980") or 0, reverse=True), 1)
    }
    historical_ranks: dict[tuple[str, str], int] = {}
    for source_name in ("plan_rehabilita", "prtr"):
        eligible_history = [r for r in history_rows if r.get("source") == source_name]
        eligible_history.sort(key=lambda r: r.get("confirmed_cases") or 0, reverse=True)
        for rank, hist_row in enumerate(eligible_history, 1):
            historical_ranks[(source_name, _territory_key(hist_row))] = rank
    territorial_rows: list[dict[str, Any]] = []
    prospecting: list[dict[str, Any]] = []
    for obs in observations:
        tid = _territory_key(obs)
        hist = historic_by_territory.get(tid, {})
        plan = hist.get("plan_rehabilita", {})
        prtr = hist.get("prtr", {})
        hdata = history_index.get(tid, {})
        age_count = obs.get("objects_pre_1980")
        age_share = obs.get("pre_1980_share_of_dated_residential_objects")
        quality = "observed"
        if obs.get("level") == "municipality" and obs.get("code") not in need.get("coverage", {}).get("municipality_codes_with_age", []):
            quality = "no_age_observation"
        row = {
            "territory_id": tid,
            "level": obs.get("level"),
            "code": obs.get("code"),
            "name": obs.get("name"),
            "district": obs.get("district_name"),
            "need_pre1980_share": age_share,
            "need_pre1980_objects": age_count,
            "need_dated_objects": obs.get("objects_with_usable_year"),
            "need_age_coverage": obs.get("year_coverage_share"),
            "need_pre1980_share_rank_madrid_neighborhoods": age_share_ranks.get(tid),
            "need_pre1980_count_rank_madrid_neighborhoods": age_count_ranks.get(tid),
            "energy_efg_share": obs.get("EFG_share_among_these_certificates"),
            "energy_certificate_count": obs.get("whole_building_energy_certificates_A_parcel_link"),
            "plan_rehabilita_cases": plan.get("confirmed_cases"),
            "plan_rehabilita_rank_cases_within_source_totals": historical_ranks.get(("plan_rehabilita", tid)),
            "plan_rehabilita_parcels": plan.get("confirmed_parcels"),
            "plan_rehabilita_amount_eur": plan.get("granted_amount"),
            "plan_updated": plan.get("source_updated_at"),
            "prtr_cases": prtr.get("confirmed_cases"),
            "prtr_rank_cases_within_source_totals": historical_ranks.get(("prtr", tid)),
            "prtr_parcels": prtr.get("confirmed_parcels"),
            "prtr_amount_eur": prtr.get("granted_amount"),
            "prtr_updated": prtr.get("source_updated_at"),
            "historical_interventions": hdata.get("documented_intervention_buildings"),
            "confirmed_award_parcels_s51": hdata.get("distinct_residential_award_parcels"),
            "confirmed_award_event_parcel_links_s51": hdata.get("confirmed_award_event_parcel_links", hdata.get("district_level_direct_parcel_event_links")),
            "catalog_residential_parcel_denominator": hdata.get("catalog_residential_parcel_denominator"),
            "observed_award_parcel_share_pct": hdata.get("observed_residential_award_parcel_share_pct"),
            "saturation_status": hdata.get("saturation_status", "not_demonstrable"),
            "data_quality": quality,
            "composite_score": "",
            "composite_status": "not_calculated; no validated untreated-building denominator",
            "sources": "Session 45 potential snapshots; Session 43 summary; see session52 methodology",
        }
        territorial_rows.append(row)

        # Priority is evidence-tagged and non-probabilistic: targeted program, age proxy,
        # and documented historic activity remain separate dimensions.
        reasons: list[str] = []
        kinds: list[str] = []
        if tid in {"neighborhood:121", "neighborhood:172", "neighborhood:086", "neighborhood:104"}:
            # Contextual codes correspond to the five Transforma published areas; exact
            # eligibility still depends on the official perimeter/building.
            reasons.append("Barrio de referencia que contiene o colinda con un ámbito nombrado en Plan Transforma tu Barrio; el perímetro elegible es más acotado; convocatoria cerrada y ejecución prevista 2026–2027")
            kinds.append("programmed_execution_2027")
        if age_share is not None and obs.get("level") == "neighborhood" and obs.get("objects_with_usable_year", 0) >= 30:
            if age_share >= 0.90 or (age_count or 0) >= 1300:
                reasons.append("Proxy de antigüedad pre-1980 elevado; no acredita necesidad pendiente")
                kinds.append("need_proxy")
        if (plan.get("confirmed_cases") or 0) >= 50 or (prtr.get("confirmed_cases") or 0) >= 50:
            reasons.append("Actividad histórica documentada por al menos una fuente; no acredita saturación")
            kinds.append("historical_activity")
        if reasons:
            prospecting.append(
                {
                    "territory_id": tid,
                    "level": obs.get("level"),
                    "name": obs.get("name"),
                    "district": obs.get("district_name"),
                    "opportunity_types": sorted(set(kinds)),
                    "justification": reasons,
                    "funding_2027": "Ninguna asignación nueva confirmada por barrio; revisar convocatoria/perímetro" if "programmed_execution_2027" in kinds else None,
                    "need_proxy_pre1980_share": age_share,
                    "need_proxy_pre1980_objects": age_count,
                    "plan_rehabilita_cases": plan.get("confirmed_cases"),
                    "prtr_cases": prtr.get("confirmed_cases"),
                    "confidence": "medium for observed indicators; no composite opportunity score",
                    "source_summary": "Existing Session 43/45 snapshots and official program evidence",
                }
            )

    # Explicitly scoped urgent 2027 application window, added even where the age
    # indicator is unavailable; this is a disaster-recovery exception, not general need.
    municipality_names = need.get("municipal_catalogue", {}) or {}
    try:
        from madrid_rehab.session45_funding import SIERRA_OESTE

        sierra_codes = SIERRA_OESTE
    except ImportError:
        sierra_codes = ()
    for code in sierra_codes:
        prospecting.append({
            "territory_id": f"municipality:{code}",
            "level": "municipality",
            "name": municipality_names.get(code),
            "opportunity_types": ["open_application_through_2027-01-11", "restricted_wildfire_recovery"],
            "justification": ["Ayuda directa publicada para viviendas habituales dañadas en los incendios de julio de 2026; solicitud hasta 2027-01-11"],
            "funding_2027": "BDNS-940275; 80% hasta 100.000 EUR por vivienda; techo plurianual de 8 M EUR, no asignado al municipio",
            "need_pending": None,
            "historical_activity": None,
            "evidence": "https://sede.comunidad.madrid/ayudas-becas-subvenciones/ayudas-rehabilitacion-vivienda-incendios",
            "confidence": "high for geographic eligibility; household/property damage condition strict",
            "municipality_scope": "El Escorial: solo pedanía de Peralejo" if code == "28054" else "municipio nombrado en las bases",
        })
    prospecting.append({
        "territory_id": "program_area:madrid_zetu_zire",
        "level": "program_area",
        "name": "Madrid capital — ZETU/ZIRE",
        "opportunity_types": ["closed_2026_call_with_2027_budget_annuality"],
        "justification": ["Plan Rehabilita Madrid 2026 convocado por 50 M EUR; proyecto municipal refleja 20 M EUR de anualidad 2027 condicionada al crédito"],
        "funding_2027": "BDNS-908939; sin nuevas solicitudes 2027 acreditadas ni reparto por barrio",
        "need_pending": None,
        "historical_activity": "Disponible por separado en ranking a escala de barrio/distrito; no demuestra elegibilidad del edificio",
        "evidence": "https://www.bocm.es/boletin/CM_Orden_BOCM/2026/06/02/BOCM-20260602-59.PDF",
        "confidence": "medium-high for city/annuality; no neighborhood allocations",
    })

    # Keep a complete 179-municipality row manifest; missing age data stays null.
    known_codes = {r.get("code") for r in territorial_rows if r["level"] == "municipality"}
    for code, name in (need.get("municipal_catalogue", {}) or {}).items():
        if code not in known_codes:
            territorial_rows.append({"territory_id": f"municipality:{code}", "level": "municipality", "code": code, "name": name, "data_quality": "no_observation", "composite_score": "", "composite_status": "not_calculated"})

    saturation_rows = []
    for row in territorial_rows:
        if row.get("plan_rehabilita_cases") is None and row.get("prtr_cases") is None:
            continue
        saturation_rows.append({
            "territory_id": row["territory_id"], "level": row.get("level"), "name": row.get("name"),
            "plan_rehabilita_cases": row.get("plan_rehabilita_cases"), "plan_rehabilita_parcels": row.get("plan_rehabilita_parcels"),
            "plan_rehabilita_amount_eur": row.get("plan_rehabilita_amount_eur"), "prtr_cases": row.get("prtr_cases"),
            "prtr_parcels": row.get("prtr_parcels"), "prtr_amount_eur": row.get("prtr_amount_eur"),
            "s51_distinct_residential_award_parcels": row.get("confirmed_award_parcels_s51"),
            "s51_award_parcel_share_pct": row.get("observed_award_parcel_share_pct"),
            "intervention_rate": "", "saturation_conclusion": "not_demonstrable: no validated eligible-parcel denominator and no deduplicated cross-program intervention status",
            "source_date_plan": row.get("plan_updated"), "source_date_prtr": row.get("prtr_updated"),
        })

    if isinstance(history, dict):
        seen_saturation = {r["territory_id"] for r in saturation_rows}
        for item in history.get("neighborhoods_madrid", []) + history.get("districts_madrid", []):
            if item.get("territory_id") in seen_saturation:
                continue
            saturation_rows.append({
                "territory_id": item.get("territory_id"),
                "level": "neighborhood" if str(item.get("territory_id", "")).startswith("neighborhood:") else "district",
                "name": item.get("neighborhood_name") or item.get("district_name"),
                "plan_rehabilita_cases": None, "plan_rehabilita_parcels": None, "plan_rehabilita_amount_eur": None,
                "prtr_cases": None, "prtr_parcels": None, "prtr_amount_eur": None,
                "s51_distinct_residential_award_parcels": item.get("distinct_residential_award_parcels"),
                "s51_award_parcel_share_pct": item.get("observed_residential_award_parcel_share_pct"),
                "intervention_rate": "",
                "saturation_conclusion": "not_demonstrable: confirmed award parcels/catalogue ratio is not intervention completion or whole-stock saturation",
                "source_date_plan": None, "source_date_prtr": None,
            })

    fields = list(territorial_rows[0].keys()) if territorial_rows else []
    _csv(report_dir / "funding_2027.csv", list(funding_rows[0].keys()) if funding_rows else [], funding_rows)
    _csv(report_dir / "territorial_ranking.csv", fields, territorial_rows)
    _csv(report_dir / "saturation_analysis.csv", list(saturation_rows[0].keys()) if saturation_rows else [], saturation_rows)
    private_dir.mkdir(parents=True, exist_ok=True)
    (private_dir / "prospecting_priority_areas.json").write_text(
        json.dumps({"checked_on": "2026-12-01", "ranking_type": "evidence-based priority groups; not probabilistic/composite ranking", "areas": prospecting}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    observed_codes = {r.get("code") for r in observations if r.get("level") == "municipality"}
    coverage = {
        "checked_on": "2026-12-01",
        "need_source": str(NEED_PATH.relative_to(ROOT)),
        "history_source": str(SUMMARY_PATH.relative_to(ROOT)),
        "funding_source": str(FUNDING_PATH.relative_to(ROOT)),
        "official_municipalities": 179,
        "municipalities_with_age_data": len(observed_codes),
        "municipalities_without_age_data": 179 - len(observed_codes),
        "madrid_districts_with_age_data": sum(r.get("level") == "district" for r in observations),
        "madrid_neighborhoods_with_age_data": sum(r.get("level") == "neighborhood" for r in observations),
        "historical_territorial_rows": len(history_rows),
        "s51_canonical_events": history.get("coverage_and_quality", {}).get("canonical_grant_events"),
        "s51_canonical_bdns_ids": history.get("coverage_and_quality", {}).get("canonical_bdns_ids"),
        "s51_direct_address_events": history.get("coverage_and_quality", {}).get("events_with_direct_documented_address"),
        "s51_confirmed_parcel_event_links": history.get("coverage_and_quality", {}).get("events_with_confirmed_parcel"),
        "s51_distinct_confirmed_parcels": history.get("coverage_and_quality", {}).get("distinct_confirmed_parcel_refs"),
        "s51_confirmed_residential_award_parcels": history.get("coverage_and_quality", {}).get("residential_confirmed_award_parcels"),
        "prtr_s11_expedient_rows_separate_from_master": history.get("prtr_offline_snapshot", {}).get("administrative_stage_counts", {}).get("APROBACIÓN CONCESIÓN"),
        "prtr_s11_confirmed_parcel_links_not_completion": history.get("prtr_offline_snapshot", {}).get("match_status_counts", {}).get("confirmed"),
        "prtr_s11_license_status": history.get("prtr_offline_snapshot", {}).get("license_status"),
        "history_source_totals_not_summed_across_programs": True,
        "composite_score": "not calculated; no reliable common denominator of untreated/equivalent need and evidence varies by program",
        "saturation": "not demonstrable with available evidence",
        "limitations": [
            "Age is a descriptive pre-1980 proxy, not a diagnosis or proof that rehabilitation remains pending.",
            "CEEE registrations are records, not unique physical buildings or untreated status.",
            "Plan Rehabilita and PRTR are separate administrative sources and are not added due potential overlap.",
            "Historical cases/parcels lack a comparable eligible-building denominator; saturation cannot be calculated.",
            "Need data covers Madrid plus five pilots only; other 173 municipalities are not imputed.",
            "Program budgets are not allocated to individual neighborhoods absent explicit published assignment.",
        ],
    }
    (report_dir / "coverage_quality.json").write_text(json.dumps(coverage, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    coverage["geographic_layer_features"] = _write_geographic_layers(report_dir)
    (report_dir / "coverage_quality.json").write_text(json.dumps(coverage, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"territories": len(territorial_rows), "funding_programs": len(funding_rows), "history_rows": len(saturation_rows), "prospecting_areas": len(prospecting), "coverage": coverage}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--report-dir", type=Path, default=REPORT_DIR)
    parser.add_argument("--private-dir", type=Path, default=PRIVATE_DIR)
    args = parser.parse_args()
    need = _read(NEED_PATH)
    # Official validated catalogue only; this does not imply indicator coverage.
    try:
        import pandas as pd

        muni = pd.read_parquet(ROOT / "data/processed/territory/session_12_1_final_01/municipalities.parquet")
        need["municipal_catalogue"] = {
            str(row.municipality_code): str(row.name) for row in muni.itertuples(index=False)
        }
    except (ImportError, OSError, ValueError):
        need["municipal_catalogue"] = {}
    funding = _read(FUNDING_PATH)
    history = _read(HISTORY_PATH) if HISTORY_PATH.exists() else {}
    summary = _read(SUMMARY_PATH)
    print(json.dumps(build_outputs(need, funding, history, summary, args.report_dir, args.private_dir), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
