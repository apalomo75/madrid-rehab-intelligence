"""Offline aggregate of documented grants and official display boundaries (Session 43)."""

import argparse
import json
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

import pandas as pd
import shapely as sh
from pyproj import Transformer
from shapely.geometry import shape
from shapely.ops import transform

from .ingest import digest

DEFAULT = Path("data/processed/territorial_summary/session_43_01")
PROCESSED = Path("data/processed")
PLAN = PROCESSED / "plan_rehabilita/session_23_01"
GEOGRAPHY = PROCESSED / "geography/session_35_01"
DISTRICTS = PROCESSED / "session_7_final"
BOUNDARIES = PROCESSED / "territory/session_12_1_final_01"
REGIONAL = PROCESSED / "grants/regional/session_12_1_final_02"
GRANTS = PROCESSED / "grants/session_11_final_03"
BUNDLE = Path("data/deployment/madrid_rehab_v1_04_candidate_01")
OUTPUTS = ("summary.json", "geometry.geojson")
MADRID = "28079"
PARLA = "28106"
PRTR_PROGRAMMES = ("P1", "P3", "P4", "P5")
SOURCES = {
    "plan_rehabilita": {
        "name": "Plan Rehabilita",
        "url": (
            "https://geoportal.madrid.es/IDEAM_WBGEOPORTAL/"
            "dataset.iam?id=00000009-b145-11ea-a01e-ecb1d753f6e8"
        ),
        "snapshots": ["session_23_01", "session_35_01"],
        "amount_kind": "revised_municipal_grant",
        "source_state": "municipal_revised_subsidy",
    },
    "prtr": {
        "name": "PRTR",
        "url": (
            "https://www.comunidad.madrid/servicios/vivienda/"
            "ayudas-rehabilitacion-fondos-europeos-next-generation"
        ),
        "snapshots": [
            "session_11_final_03",
            "session_12_1_final_02",
            "madrid_rehab_v1_04_candidate_01",
        ],
        "amount_kind": "approved_grant",
        "source_state": "award_approval",
    },
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, value):
    path.write_text(
        json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )


def checked_read(root, name, columns, evidence, *, manifest="manifest.json", section="outputs"):
    path = root / name
    manifest_path = root / manifest
    data = read_json(manifest_path)[section][name]
    expected = data["sha256"] if isinstance(data, dict) else data
    actual = digest(path)
    if actual != expected:
        raise ValueError(f"Snapshot hash mismatch: {path}")
    evidence[str(path)] = actual
    evidence[str(manifest_path)] = digest(manifest_path)
    return pd.read_parquet(path, columns=columns)


def territories_and_geometry(evidence):
    districts = checked_read(
        DISTRICTS,
        "districts.parquet",
        ["district_code", "district_name", "geometry_geojson"],
        evidence,
    )
    barrios = checked_read(
        GEOGRAPHY,
        "boundaries.parquet",
        ["district_code", "neighborhood_code", "neighborhood_name", "geometry_crs", "geometry_wkt"],
        evidence,
        section="files",
    )
    municipalities = checked_read(
        BOUNDARIES,
        "municipality_boundaries.parquet",
        ["municipality_code", "name", "geometry_wkt", "geometry_crs", "validation_status"],
        evidence,
    ).query(
        "municipality_code in @municipality_codes",
        local_dict={"municipality_codes": [MADRID, PARLA]},
    )
    if (
        len(districts) != 21
        or not districts.district_code.is_unique
        or len(barrios) != 131
        or not barrios.neighborhood_code.is_unique
        or not set(barrios.district_code) <= set(districts.district_code)
        or set(municipalities.municipality_code) != {MADRID, PARLA}
        or not municipalities.municipality_code.is_unique
        or not municipalities.validation_status.eq("validated_excluding_joint_jurisdictions").all()
    ):
        raise ValueError("Unexpected official boundary identities")
    to_wgs84 = Transformer.from_crs(25830, 4326, always_xy=True)
    to_metric = Transformer.from_crs(4326, 25830, always_xy=True)
    territories, features = {}, []

    def add(level, code, name, municipality, district, parent, metric):
        key = f"{level}:{code}"
        territories[key] = {
            "territory_id": key,
            "territory_name": name,
            "territory_level": level,
            "municipality_code": municipality,
            "district_code": district,
            "parent_id": parent,
        }
        if not metric.is_valid or metric.is_empty:
            raise ValueError(f"Invalid official geometry: {key}")
        # Simplification is display-only. Membership uses existing audited assignments.
        display = transform(to_wgs84.transform, metric.simplify(5, preserve_topology=True))
        left, bottom, right, top = display.bounds
        if not display.is_valid or not (-4.2 < left < right < -3.2 and 40 < bottom < top < 41):
            raise ValueError(f"Unexpected display geometry: {key}")
        features.append(
            {
                "type": "Feature",
                "properties": {"territory_id": key},
                "geometry": json.loads(sh.to_geojson(display)),
            }
        )

    for row in municipalities.sort_values("municipality_code").itertuples(index=False):
        if row.geometry_crs != "EPSG:25830":
            raise ValueError("Unexpected municipal boundary CRS")
        add(
            "municipality",
            row.municipality_code,
            row.name,
            row.municipality_code,
            None,
            None,
            sh.from_wkt(row.geometry_wkt),
        )
    for row in districts.sort_values("district_code").itertuples(index=False):
        # S7 geometry_geojson is a WGS84 display derivative of the named source CRS.
        display = shape(json.loads(row.geometry_geojson))
        left, bottom, right, top = display.bounds
        if not (-4.2 < left < right < -3.2 and 40 < bottom < top < 41):
            raise ValueError("Unexpected S7 district geometry axis order/CRS")
        add(
            "district",
            row.district_code,
            row.district_name,
            MADRID,
            row.district_code,
            f"municipality:{MADRID}",
            transform(to_metric.transform, display),
        )
    for row in barrios.sort_values("neighborhood_code").itertuples(index=False):
        if row.geometry_crs != "EPSG:25830":
            raise ValueError("Unexpected neighborhood boundary CRS")
        add(
            "neighborhood",
            row.neighborhood_code,
            row.neighborhood_name,
            MADRID,
            row.district_code,
            f"district:{row.district_code}",
            sh.from_wkt(row.geometry_wkt),
        )
    return territories, {"type": "FeatureCollection", "features": features}


def load_inputs(evidence):
    cases = checked_read(
        PLAN,
        "cases.parquet",
        [
            "case_id",
            "district_code",
            "call",
            "identity_usable",
            "SUB_AYTO_R_cents",
            "SUB_AYTO_R_state",
            "FECHA_ACTU",
            "FECHA_ACTU_state",
        ],
        evidence,
    )
    links = checked_read(
        PLAN, "locations.parquet", ["case_id", "link_class", "parcel_ref14"], evidence
    )
    plan = cases.merge(links, on="case_id", how="outer", validate="one_to_one", indicator=True)
    if not plan._merge.eq("both").all():
        raise ValueError("Plan Rehabilita cases and location decisions do not reconcile")
    accepted = plan.loc[plan.identity_usable & plan.link_class.eq("A")].copy()
    accepted = accepted.rename(
        columns={
            "SUB_AYTO_R_cents": "amount_cents",
            "FECHA_ACTU": "updated",
        }
    )
    accepted.loc[accepted.SUB_AYTO_R_state.ne("observed"), "amount_cents"] = None
    accepted.loc[accepted.FECHA_ACTU_state.ne("observed"), "updated"] = None
    accepted["year"] = accepted.call.str.extract(r"^REHABILITA (20\d{2})$", expand=False)
    if accepted.year.isna().any():
        raise ValueError("Unknown published Plan Rehabilita edition")
    accepted["programme"] = "PLAN_REHABILITA"

    assignments = (
        checked_read(
            GEOGRAPHY,
            "assignments.parquet",
            ["parcel_ref14", "district_code", "neighborhood_code", "status"],
            evidence,
            section="files",
        )
        .loc[lambda rows: rows.status.eq("assigned")]
        .drop(columns="status")
    )
    if assignments.neighborhood_code.isna().any():
        raise ValueError("Incomplete assigned official neighborhood")
    accepted = accepted.merge(
        assignments, on="parcel_ref14", how="left", validate="many_to_one", suffixes=("", "_s35")
    )
    disagreement = accepted.district_code_s35.notna() & accepted.district_code.ne(
        accepted.district_code_s35
    )
    if disagreement.any():
        raise ValueError("Plan Rehabilita district disagrees with official assignment")

    columns = [
        "expediente_id",
        "programa",
        "importe_centimos",
        "fecha_concesion",
        "fecha_actualizacion",
        "etapa_administrativa",
        "identity_conflict",
    ]
    all_prtr = checked_read(
        BUNDLE,
        "prtr/confirmed.parquet",
        columns + ["municipality_code", "parcel_ref14", "match_status", "territorial_conflict"],
        evidence,
        section="files",
    )
    if (
        not all_prtr.match_status.isin(["confirmed", "confirmed_historical_madrid"]).all()
        or all_prtr.territorial_conflict.any()
        or all_prtr.identity_conflict.any()
        or all_prtr.parcel_ref14.isna().any()
    ):
        raise ValueError("PRTR confirmed snapshot contains unresolved identities")
    madrid = all_prtr.loc[all_prtr.municipality_code.eq(MADRID)].merge(
        assignments, on="parcel_ref14", how="left", validate="many_to_one"
    )
    decisions = checked_read(
        REGIONAL,
        "grant_municipality_links.parquet",
        [
            "expediente_id",
            "municipality_code",
            "spatial_municipality_code",
            "evidence_level",
            "territorial_status",
            "cp_spatial_conflict",
        ],
        evidence,
    )
    parla = decisions.loc[
        decisions.municipality_code.eq(PARLA)
        & decisions.spatial_municipality_code.eq(PARLA)
        & decisions.evidence_level.eq("B")
        & decisions.territorial_status.eq("spatial_unambiguous")
        & decisions.cp_spatial_conflict.eq(False)
    ].merge(
        checked_read(
            GRANTS, "grants.parquet", columns, evidence, manifest="grant_source_manifest.json"
        ),
        on="expediente_id",
        how="left",
        validate="one_to_one",
        indicator=True,
    )
    if not parla._merge.eq("both").all():
        raise ValueError("Parla municipal decisions have unmatched PRTR cases")
    archived = read_json(REGIONAL / "manifest.json")["inputs"]
    official_inputs = (
        GRANTS / "grants.parquet",
        BOUNDARIES / "manifest.json",
        BOUNDARIES / "municipality_boundaries.parquet",
    )
    if any(evidence[str(path)] != archived[str(path)] for path in official_inputs):
        raise ValueError("Parla municipal decisions refer to different audited inputs")
    plan_reference = read_json(PLAN / "manifest.json")["cp_sha256"]
    geography_reference = read_json(GEOGRAPHY / "manifest.json")["source_cp_sha256"]
    release = read_json(BUNDLE / "manifest.json")
    if (
        plan_reference != geography_reference
        or release["geography"]["product_manifest_sha256"]
        != evidence[str(GEOGRAPHY / "manifest.json")]
        or release["files"]["prtr/confirmed.parquet"]["inputs"][str(GRANTS / "grants.parquet")]
        != evidence[str(GRANTS / "grants.parquet")]
    ):
        raise ValueError("PRTR, Plan Rehabilita or official geography snapshots disagree")
    parla["parcel_ref14"] = None
    parla["district_code"] = None
    parla["neighborhood_code"] = None
    combined = pd.concat([madrid, parla], ignore_index=True)
    if (
        combined.expediente_id.isna().any()
        or combined.identity_conflict.any()
        or not combined.programa.isin(PRTR_PROGRAMMES).all()
        or not combined.etapa_administrativa.eq("APROBACIÓN CONCESIÓN").all()
    ):
        raise ValueError("PRTR has an undocumented or inconsistent programme, identity or status")
    if set(madrid.expediente_id) & set(parla.expediente_id):
        raise ValueError("PRTR municipal scopes conflict")
    combined = combined.rename(
        columns={
            "expediente_id": "case_id",
            "programa": "programme",
            "importe_centimos": "amount_cents",
            "fecha_actualizacion": "updated",
        }
    )
    dates = pd.to_datetime(combined.fecha_concesion, format="%Y-%m-%d", errors="raise")
    combined["year"] = dates.dt.year.astype("Int64")
    accepted["municipality_code"] = MADRID
    coverage = {
        "plan_rehabilita": {
            "cases_in_snapshot": len(plan),
            "cases_integrated": len(accepted),
            "cases_excluded_without_confirmed_parcel": len(plan) - len(accepted),
            "district_assigned_cases": int(accepted.district_code.notna().sum()),
            "neighborhood_assigned_cases": int(accepted.neighborhood_code.notna().sum()),
        },
        "prtr": {
            "confirmed_snapshot_unique_cases": int(all_prtr.expediente_id.nunique()),
            "madrid_unique_cases": int(madrid.expediente_id.nunique()),
            "madrid_district_assigned_cases": int(
                madrid.loc[madrid.district_code.notna(), "expediente_id"].nunique()
            ),
            "madrid_neighborhood_assigned_cases": int(
                madrid.loc[madrid.neighborhood_code.notna(), "expediente_id"].nunique()
            ),
            "parla_unique_cases": int(parla.expediente_id.nunique()),
        },
    }
    return {"plan_rehabilita": accepted, "prtr": combined}, coverage


def aggregate(frame, source, territories):
    """Compute exact aggregates without copying an amount across disjoint memberships."""
    fact_columns = ["case_id", "programme", "year", "amount_cents", "updated"]
    facts = frame[fact_columns].drop_duplicates()
    if facts.case_id.isna().any() or not facts.case_id.is_unique:
        raise ValueError(f"Conflicting {source} facts for the same grant ID")
    known_cents = facts.amount_cents.dropna()
    if (known_cents.lt(0) | known_cents.mod(1).ne(0)).any():
        raise ValueError(f"Invalid documented amount in cents for {source}")
    facts = facts.set_index("case_id")
    geo_columns = ["municipality_code", "district_code", "neighborhood_code"]
    memberships = frame[["case_id", "parcel_ref14", *geo_columns]].drop_duplicates()
    regions = (
        ("municipality", "municipality_code"),
        ("district", "district_code"),
        ("neighborhood", "neighborhood_code"),
    )
    by_area = defaultdict(list)
    for level, column in regions:
        # Unknown location contributes to coverage conflicts, not to a synthetic area.
        plurality = memberships.groupby("case_id")[column].nunique(dropna=False)
        for code, part in memberships.dropna(subset=[column]).groupby(column, sort=True):
            key = f"{level}:{code}"
            if key not in territories:
                raise ValueError(f"Unknown official territory: {key}")
            by_area[key].append((part, plurality))

    def counts(ids, area, plurality, parcel_supported):
        group = facts.loc[list(ids)]
        whole_area = plurality.reindex(group.index).eq(1)
        monetary = group.loc[whole_area & group.amount_cents.notna(), "amount_cents"]
        cents = sum(map(int, monetary)) if len(monetary) else None
        refs = area.loc[area.case_id.isin(ids), "parcel_ref14"]
        updates = group.updated.dropna()
        return {
            "confirmed_cases": len(group),
            "confirmed_parcels": int(refs.nunique()) if parcel_supported else None,
            "granted_amount": cents / 100 if cents is not None else None,
            "granted_amount_cents": cents,
            "amount_coverage": len(monetary) / len(group) if len(group) else None,
            "amount_covered_cases": len(monetary),
            "amount_withheld_multi_area_cases": int(
                (~whole_area & group.amount_cents.notna()).sum()
            ),
            "source_updated_at": str(updates.max())[:10] if len(updates) else None,
        }

    results = []
    for key, ident in territories.items():
        parla = ident["municipality_code"] == PARLA
        if parla and source == "plan_rehabilita":
            continue
        rows = by_area[key]
        if rows:
            ((area, plurality),) = rows
        elif ident["municipality_code"] == MADRID:
            area, plurality = memberships.iloc[:0], pd.Series(dtype=int)
        else:
            continue
        base_ids = set(area.case_id)
        rows_facts = facts.loc[list(base_ids)]
        legal_programmes = ("PLAN_REHABILITA",) if source == "plan_rehabilita" else PRTR_PROGRAMMES
        metadata = SOURCES[source]

        def add(kind, ids, programme=None, year=None):
            year_known = year is not None and not pd.isna(year)
            year_kind = "all_periods"
            if kind == "period":
                if year_known:
                    year_kind = "call_edition" if source == "plan_rehabilita" else "grant_year"
                else:
                    year_kind = "unknown"
            results.append(
                {
                    **ident,
                    "source": source,
                    "programme": programme,
                    "aggregation": kind,
                    "year": int(year) if year_known else None,
                    "year_kind": year_kind,
                    "amount_kind": metadata["amount_kind"],
                    "source_state": metadata["source_state"],
                    "location_quality": "municipality_spatial_B" if parla else "confirmed_parcel_A",
                    **counts(ids, area, plurality, not parla),
                }
            )

        add("source_total", base_ids)
        for programme in legal_programmes:
            filtered = rows_facts.loc[rows_facts.programme.eq(programme)]
            add("programme_total", set(filtered.index), programme)
            for year, year_rows in filtered.groupby("year", dropna=False, sort=True):
                add("period", set(year_rows.index), programme, year)
    return results


def build(output):
    output = Path(output)
    if output.exists():
        raise FileExistsError("A new output directory is required")
    evidence = {}
    territories, geometry = territories_and_geometry(evidence)
    frames, coverage = load_inputs(evidence)
    rows = [
        row for source, frame in frames.items() for row in aggregate(frame, source, territories)
    ]
    output.mkdir(parents=True, exist_ok=False)
    summary = {"territories": list(territories.values()), "rows": rows, "sources": SOURCES}
    write_json(output / "summary.json", summary)
    write_json(output / "geometry.geojson", geometry)
    manifest = {
        "schema_version": 1,
        "files": {
            name: {"bytes": (output / name).stat().st_size, "sha256": digest(output / name)}
            for name in OUTPUTS
        },
        "inputs": dict(sorted(evidence.items())),
        "coverage": coverage,
        "territories": len(territories),
        "rows": len(rows),
        "scope": "local_only; separate_sources; no cross_source_total",
        "geometry_policy": "official_output; projected_to_EPSG4326; display_only_5m_simplification",
    }
    write_json(output / "manifest.json", manifest)
    return manifest


@lru_cache(maxsize=4)
def _validated(root, freshness):
    manifest = read_json(root / "manifest.json")
    if manifest["schema_version"] != 1 or set(manifest["files"]) != set(OUTPUTS):
        raise ValueError("Unsupported territorial summary manifest")
    for name, expected in manifest["files"].items():
        file = root / name
        if file.stat().st_size != expected["bytes"] or digest(file) != expected["sha256"]:
            raise ValueError("Territorial summary file integrity failure")
    return manifest


def _bundle(root):
    root = Path(root)
    token = tuple(
        (stat.st_ino, stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns)
        for name in ("manifest.json", *OUTPUTS)
        for stat in [(root / name).stat()]
    )
    return root, token


def summary_ready(root=DEFAULT):
    try:
        _validated(*_bundle(root))
        return True
    except (OSError, ValueError, TypeError, KeyError):
        return False


def load_summary(root=DEFAULT):
    root, token = _bundle(root)
    manifest = _validated(root, token)
    return read_json(root / "summary.json"), read_json(root / "geometry.geojson"), manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT)
    args = parser.parse_args()
    result = build(args.output_dir)
    print(f"{result['rows']} aggregate rows; {result['territories']} official territories")


if __name__ == "__main__":
    main()
