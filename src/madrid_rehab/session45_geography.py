"""Private territorial display from audited boundaries and historical grant snapshots."""

from functools import lru_cache

import pandas as pd
import shapely as sh
from pyproj import Transformer
from shapely.ops import transform

from . import territorial_summary as history

REGION = "region:28"


def area_chain(territories, key):
    """Return canonical widget values for an official territory."""
    area = territories[key]
    return (
        area["municipality_code"] or "all",
        area["district_code"] or "all",
        key.split(":", 1)[1] if area["territory_level"] == "neighborhood" else "all",
    )


def area_key(municipality, district, neighborhood):
    if neighborhood != "all":
        return f"neighborhood:{neighborhood}"
    if district != "all":
        return f"district:{district}"
    if municipality != "all":
        return f"municipality:{municipality}"
    return REGION


@lru_cache(maxsize=1)
def regional_layer():
    evidence = {}
    boundaries = history.checked_read(
        history.BOUNDARIES,
        "municipality_boundaries.parquet",
        ["municipality_code", "name", "geometry_wkt", "geometry_crs", "validation_status"],
        evidence,
    )
    if (
        not boundaries.municipality_code.is_unique
        or not boundaries.geometry_crs.eq("EPSG:25830").all()
        or not boundaries.validation_status.eq("validated_excluding_joint_jurisdictions").all()
    ):
        raise ValueError("Invalid municipal boundary contract")

    projection = Transformer.from_crs(25830, 4326, always_xy=True)
    territories = {
        REGION: {
            "territory_id": REGION,
            "territory_name": "Comunidad de Madrid",
            "territory_level": "region",
            "municipality_code": None,
            "district_code": None,
            "parent_id": None,
        }
    }
    features = {}
    for row in boundaries.itertuples(index=False):
        code = row.municipality_code
        key = f"municipality:{code}"
        territories[key] = {
            "territory_id": key,
            "territory_name": row.name,
            "territory_level": "municipality",
            "municipality_code": code,
            "district_code": None,
            "parent_id": REGION,
        }
        polygon = sh.from_wkt(row.geometry_wkt).simplify(45, preserve_topology=True)
        if polygon.is_empty or not polygon.is_valid:
            raise ValueError(f"Invalid municipality display boundary: {code}")
        features[key] = sh.geometry.mapping(transform(projection.transform, polygon))

    decisions = history.checked_read(
        history.REGIONAL,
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
    grants = history.checked_read(
        history.GRANTS,
        "grants.parquet",
        [
            "expediente_id",
            "programa",
            "importe_centimos",
            "fecha_concesion",
            "fecha_actualizacion",
            "etapa_administrativa",
            "identity_conflict",
        ],
        evidence,
        manifest="grant_source_manifest.json",
    )
    archived = history.read_json(history.REGIONAL / "manifest.json")["inputs"]
    paths = (
        history.GRANTS / "grants.parquet",
        history.BOUNDARIES / "manifest.json",
        history.BOUNDARIES / "municipality_boundaries.parquet",
    )
    if any(evidence[str(path)] != archived[str(path)] for path in paths):
        raise ValueError("Regional historical decisions use different inputs")
    located = decisions.loc[
        decisions.municipality_code.isin(boundaries.municipality_code)
        & decisions.municipality_code.eq(decisions.spatial_municipality_code)
        & decisions.evidence_level.isin(["A", "B"])
        & decisions.territorial_status.eq("spatial_unambiguous")
        & decisions.cp_spatial_conflict.eq(False)
    ].merge(grants, on="expediente_id", validate="one_to_one", indicator=True, how="left")
    if (
        not located._merge.eq("both").all()
        or not located.identity_conflict.eq(False).all()
        or not located.etapa_administrativa.eq("APROBACIÓN CONCESIÓN").all()
        or not located.programa.isin(history.PRTR_PROGRAMMES).all()
        or located.expediente_id.isna().any()
    ):
        raise ValueError("Unreconciled regional historical grants")
    located = located.rename(
        columns={
            "expediente_id": "case_id",
            "programa": "programme",
            "importe_centimos": "amount_cents",
            "fecha_actualizacion": "updated",
        }
    )
    located["year"] = pd.to_datetime(located.fecha_concesion, format="%Y-%m-%d").dt.year
    located["parcel_ref14"] = located["district_code"] = located["neighborhood_code"] = None
    # Reuse the aggregate's distinct-ID and monetary checks for both resolutions.
    municipal = history.aggregate(
        located,
        "prtr",
        {k: v for k, v in territories.items() if k != REGION},
    )
    region = history.aggregate(
        located.assign(municipality_code="28"),
        "prtr",
        {"municipality:28": {**territories[REGION], "municipality_code": "28"}},
    )
    rows = [*municipal, *region]
    for row in rows:
        row["location_quality"] = "municipal_spatial"
        row["confirmed_parcels"] = None
    for row in region:
        row["municipality_code"] = None
    return territories, features, rows


def combine(summary, geometry, regional=None):
    """Keep local Madrid detail separate from regional spatial coverage."""
    territories, features, regional_rows = regional or regional_layer()
    territories, features = territories.copy(), features.copy()
    for area in summary["territories"]:
        key = area["territory_id"]
        territories[key] = {
            **area,
            "parent_id": REGION
            if area["territory_level"] == "municipality"
            else area.get("parent_id"),
        }
    for feature in geometry["features"]:
        features[feature["properties"]["territory_id"]] = feature["geometry"]
    local_keys = {(r["source"], r["territory_id"]) for r in summary["rows"]}
    rows = [
        *summary["rows"],
        *(r for r in regional_rows if (r["source"], r["territory_id"]) not in local_keys),
    ]
    return territories, features, rows


@lru_cache(maxsize=1)
def confirmed_plan_parcels():
    """Exact Plan Rehabilita A links with the audited official hierarchy."""
    evidence = {}
    links = history.checked_read(
        history.PLAN, "locations.parquet", ["link_class", "parcel_ref14"], evidence
    )
    assignments = history.checked_read(
        history.GEOGRAPHY,
        "assignments.parquet",
        ["parcel_ref14", "district_code", "neighborhood_code", "status"],
        evidence,
        section="files",
    )
    if (
        history.read_json(history.PLAN / "manifest.json")["cp_sha256"]
        != history.read_json(history.GEOGRAPHY / "manifest.json")["source_cp_sha256"]
    ):
        raise ValueError("Parcel and official geography snapshots disagree")
    refs = links.loc[links.link_class.eq("A"), ["parcel_ref14"]].drop_duplicates()
    return refs.merge(
        assignments.loc[assignments.status.eq("assigned")].drop(columns="status"),
        on="parcel_ref14",
        how="left",
        validate="one_to_one",
    )
