"""Private, offline territorial indicators and exploratory potential scoring."""

import os
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from functools import lru_cache
from math import isclose, isfinite
from numbers import Integral
from types import MappingProxyType

import pandas as pd

from . import demo, enriched_cadastre, production_bundle
from .ingest import digest
from .territorial_summary import DISTRICTS, GEOGRAPHY, MADRID, PROCESSED, checked_read, read_json

ENERGY = PROCESSED / "energy/session_13_final_03"
CITY = PROCESSED / "session_2"
HORIZONS = ((2027,), (2028,), (2027, 2028))
DEFAULT_WEIGHTS = MappingProxyType(
    {"funding": 0.40, "need": 0.30, "history": 0.20, "ecosystem": 0.10}
)
SENSITIVITY_WEIGHTS = MappingProxyType(
    {
        "funding_heavy": (0.50, 0.20, 0.20, 0.10),
        "need_heavy": (0.30, 0.40, 0.20, 0.10),
        "history_heavy": (0.30, 0.30, 0.30, 0.10),
        "ecosystem_heavy": (0.30, 0.30, 0.20, 0.20),
    }
)
MIN_DATED_OBJECTS = 30
MIN_DATE_COVERAGE = 0.80
MIN_HISTORICAL_RESIDENTIAL = 30
HISTORY_ANCHOR = 10.0


@dataclass(frozen=True)
class Observation:
    residential: int | None = None
    dated: int | None = None
    pre_1980: int | None = None
    whole_building_certificates: int | None = None
    whole_building_efg: int | None = None
    parcel_count: int | None = None
    historical_cases: int | None = None
    use_known: int | None = None
    cadastral_objects: int | None = None

    @property
    def age_coverage(self):
        return None if not self.residential or self.dated is None else self.dated / self.residential

    @property
    def historical_rate(self):
        if not self.residential or self.historical_cases is None:
            return None
        return 100 * self.historical_cases / self.residential


@dataclass(frozen=True)
class PotentialResult:
    years: tuple[int, ...]
    score: float | None
    coverage: float
    components: Mapping[str, float | None]
    sensitivity: Mapping[str, float | None]
    sensitivity_bounds: Mapping[str, tuple[float, float]]


def _mean(values, weights):
    return sum(value * weight for value, weight in zip(values, weights, strict=True))


def _bounds(values, weights):
    return tuple(
        _mean(tuple(limit if value is None else value for value in values), weights)
        for limit in (0, 100)
    )


def _horizon_funding(funding, years):
    """Average two annual inputs only when their evidence is independently complete."""
    if funding is None or any(funding.get(year) is None for year in years):
        return None
    return sum(funding[year] for year in years) / len(years)


def calculate_potential(
    observation: Observation,
    *,
    years: Sequence[int],
    funding: Mapping[int, float | None] | None = None,
    ecosystem: float | None = None,
    weights: Mapping[str, float] = DEFAULT_WEIGHTS,
) -> PotentialResult:
    """Supply only independently justified, native-level funding/ecosystem scores, 0–100."""
    years = tuple(years)
    if years not in HORIZONS:
        raise ValueError(f"Unsupported horizon: {years}")
    if (
        set(weights) != set(DEFAULT_WEIGHTS)
        or any(not isfinite(weight) or weight <= 0 for weight in weights.values())
        or not isclose(sum(weights.values()), 1)
    ):
        raise ValueError("Four positive component weights must sum to one")
    evidence_scores = [ecosystem, *(funding or {}).values()]
    if any(v is not None and (not isfinite(v) or not 0 <= v <= 100) for v in evidence_scores):
        raise ValueError("Evidence scores must lie between 0 and 100")
    counts = (
        observation.residential,
        observation.dated,
        observation.pre_1980,
        observation.historical_cases,
    )
    if any(
        value is not None and (not isinstance(value, Integral) or value < 0) for value in counts
    ) or any(
        total is not None and part is not None and part > total
        for part, total in (
            (observation.pre_1980, observation.dated),
            (observation.dated, observation.residential),
        )
    ):
        raise ValueError("Inconsistent observed counts")
    need = None
    if (
        observation.dated is not None
        and observation.dated >= MIN_DATED_OBJECTS
        and observation.age_coverage is not None
        and observation.age_coverage >= MIN_DATE_COVERAGE
        and observation.pre_1980 is not None
    ):
        need = 100 * observation.pre_1980 / observation.dated
    history = (
        observation.historical_rate
        if (observation.residential or 0) >= MIN_HISTORICAL_RESIDENTIAL
        else None
    )
    components = {
        "funding": _horizon_funding(funding, years),
        "need": need,
        "history": None if history is None else min(100.0, 100 * history / HISTORY_ANCHOR),
        "ecosystem": ecosystem,
    }
    coverage = sum(weights[key] for key, value in components.items() if value is not None)
    all_available = all(value is not None for value in components.values())
    values = tuple(components.values())
    baseline = tuple(weights[key] for key in components)
    return PotentialResult(
        years,
        _mean(values, baseline) if all_available else None,
        coverage,
        MappingProxyType(components),
        MappingProxyType(
            {
                key: _mean(values, scenario) if all_available else None
                for key, scenario in SENSITIVITY_WEIGHTS.items()
            }
        ),
        MappingProxyType(
            {
                key: _bounds(values, scenario)
                for key, scenario in {"baseline": baseline, **SENSITIVITY_WEIGHTS}.items()
            }
        ),
    )


def _areas(frame, code):
    yield f"municipality:{code}", frame
    for level, column in (("district", "district_code"), ("neighborhood", "neighborhood_code")):
        if column in frame:
            for area, part in frame.groupby(column):
                yield f"{level}:{area}", part


def _building_counts(frame, code):
    rows = {}
    if frame.building_id.isna().any() or frame.building_id.duplicated().any():
        raise ValueError(f"Conflicting residential object identities for {code}")
    frame = frame.copy()
    frame["year"] = pd.to_numeric(
        frame["begin"].astype("string").str.extract(r"^(\d{4})-\d\d-\d\dT", expand=False),
        errors="coerce",
    )
    for territory, group in _areas(frame, code):
        residential = group.loc[group.use.eq("1_residential")]
        dated = residential.year.between(1000, 2026)
        rows[territory] = {
            "residential": len(residential),
            "dated": int(dated.sum()),
            "pre_1980": int((dated & residential.year.lt(1980)).sum()),
            "use_known": int(group.use.notna().sum()),
            "cadastral_objects": len(group),
        }
    return rows


def _assignments(source_cp):
    if read_json(GEOGRAPHY / "manifest.json")["source_cp_sha256"] != source_cp:
        raise ValueError("Madrid building and geography snapshots use different CP data")
    frame = checked_read(
        GEOGRAPHY,
        "assignments.parquet",
        ["parcel_ref14", "district_code", "neighborhood_code", "status"],
        {},
        section="files",
    )
    return frame.loc[frame.status.eq("assigned")].drop(columns="status")


def _madrid_buildings(assignments, manifest):
    path = CITY / "buildings_audited.parquet"
    if digest(path) != manifest["inputs"]["buildings_audited"]:
        raise ValueError("Madrid audited building snapshot hash mismatch")
    frame = pd.read_parquet(
        path,
        columns=[
            "building_id",
            "parcel_ref14",
            "current_use",
            "construction_begin",
            "source_identifier_duplicated",
            "usable_geometry",
            "link_quality",
            "entity_scope",
        ],
    )
    return (
        frame.loc[
            frame.usable_geometry
            & ~frame.source_identifier_duplicated
            & frame.link_quality.eq("authority_parcel_reference")
            & frame.entity_scope.eq("cadastral_building_aggregate")
        ]
        .rename(columns={"current_use": "use", "construction_begin": "begin"})
        .merge(assignments, on="parcel_ref14", how="left", validate="many_to_one")
    )


def _pilot_buildings(code):
    enriched_cadastre.metadata(code)
    root = enriched_cadastre.ROOT / code
    frame = pd.read_parquet(
        root / "buildings_enriched.parquet",
        columns=[
            "building_id",
            "source_feature_type",
            "recovered_current_use",
            "recovered_construction_begin",
            "recovered_current_use_state",
            "recovered_construction_begin_state",
        ],
    )
    frame = frame.loc[frame.source_feature_type.eq("Building")].copy()
    frame["use"] = frame.recovered_current_use.where(
        frame.recovered_current_use_state.eq("declared")
    )
    frame["begin"] = frame.recovered_construction_begin.where(
        frame.recovered_construction_begin_state.eq("declared")
    )
    return frame


def _pilot_parcel_count(code):
    root, name = demo.cp_source(code)
    frame = pd.read_parquet(
        root / name,
        columns=["parcel_ref14", "municipality_code", "usable_geometry", "selection_status"],
    )
    valid = frame.loc[
        frame.municipality_code.eq(code)
        & frame.usable_geometry
        & frame.selection_status.eq("accepted"),
        "parcel_ref14",
    ]
    return int(valid.nunique())


def _energy_counts(assignments):
    facts = checked_read(
        ENERGY,
        "energy_certificates.parquet",
        [
            "certificate_id",
            "scope",
            "identity_status",
            "date_after_capture",
            "schema_suspect",
            "consumption_rating",
        ],
        {},
    )
    links = checked_read(
        ENERGY,
        "energy_parcel_links.parquet",
        ["certificate_id", "municipality_code", "parcel_ref14", "link_level"],
        {},
    )
    valid = facts.loc[
        facts.scope.eq("whole_building")
        & facts.identity_status.eq("unique_registration_content")
        & ~facts.date_after_capture
        & ~facts.schema_suspect
        & facts.consumption_rating.isin(list("ABCDEFG")),
        ["certificate_id", "consumption_rating"],
    ]
    confirmed = (
        links.loc[links.link_level.eq("A"), ["certificate_id", "municipality_code", "parcel_ref14"]]
        .dropna()
        .drop_duplicates()
    )
    confirmed = confirmed.loc[~confirmed.certificate_id.duplicated(keep=False)]
    linked = valid.merge(confirmed, on="certificate_id", validate="one_to_one")
    rows = {}
    for code, municipal in linked.groupby("municipality_code"):
        frame = (
            municipal.merge(assignments, on="parcel_ref14", how="left", validate="many_to_one")
            if code == MADRID
            else municipal
        )
        for territory, group in _areas(frame, code):
            rows[territory] = {
                "whole_building_certificates": len(group),
                "whole_building_efg": int(group.consumption_rating.isin(["E", "F", "G"]).sum()),
            }
    return rows


@lru_cache(maxsize=1)
def _load_observations():
    meta = read_json(DISTRICTS / "manifest.json")
    assignments = _assignments(meta["inputs"]["parcels_audited"])
    madrid = _madrid_buildings(assignments, meta)
    rows = _building_counts(madrid, MADRID)
    for territory, group in _areas(assignments, MADRID):
        rows.setdefault(territory, {})["parcel_count"] = len(group)
    for code in sorted(enriched_cadastre.ROOT.glob("*")):
        if not code.is_dir() or not code.name.isdecimal() or len(code.name) != 5:
            continue
        municipality = _building_counts(_pilot_buildings(code.name), code.name)
        municipality[f"municipality:{code.name}"]["parcel_count"] = _pilot_parcel_count(code.name)
        rows.update(municipality)
    if (ENERGY / "manifest.json").is_file():
        for territory, values in _energy_counts(assignments).items():
            rows.setdefault(territory, {}).update(values)
    return MappingProxyType(
        {territory: Observation(**values) for territory, values in rows.items()}
    )


def load_observations():
    """Read authenticated local sources once per process, in private mode only."""
    if os.getenv("MADRID_REHAB_PUBLIC") == "1" or production_bundle.active():
        return MappingProxyType({})
    return _load_observations()
