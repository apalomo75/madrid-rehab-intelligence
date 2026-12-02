"""Validated, local-only union of reviewed professional acquisitions."""

import os
import unicodedata
from collections import Counter
from pathlib import Path
from urllib.parse import urlsplit

from . import session45_professionals as catalog
from .session45_geography import area_chain

ROOT = Path("data/private/session_46")
SOURCES = {"administrator": ROOT / "administrators.json", "contractor": ROOT / "contractors.json"}
SERVICE = {"declared_service", "managed_community"}
PROJECT = {"documented_project", "completed_work", "awarded_work"}


def _has_valid_geography(link, territories):
    if link.municipality is None:
        return not link.district and not link.neighborhood
    # Offices and claims use the same official hierarchy but retain different evidence classes.
    if link.neighborhood:
        key = f"neighborhood:{link.neighborhood}"
        return key in territories and area_chain(territories, key) == (
            link.municipality,
            link.district,
            link.neighborhood,
        )
    if link.district:
        key = f"district:{link.district}"
        return key in territories and area_chain(territories, key)[:2] == (
            link.municipality,
            link.district,
        )
    return f"municipality:{link.municipality}" in territories


def _normalized(value):
    return "".join(
        char for char in unicodedata.normalize("NFKC", value).casefold() if char.isalnum()
    )


def _identity_keys(record):
    yield "id", record.id
    if record.company_tax_id:
        yield record.kind, "tax_id", record.company_tax_id
    if record.legal_name:
        yield record.kind, "legal_name", _normalized(record.legal_name)
    if record.address and record.postal_code:
        yield (
            record.kind,
            "name_address",
            *map(
                _normalized,
                (record.name, record.address, record.postal_code),
            ),
        )
    host = urlsplit(record.website).hostname
    yield record.kind, "website", host.removeprefix("www.").casefold()


def load_reviewed_directory(territories):
    """Retain the S45 baseline and integrate only accepted private additions."""
    if os.getenv("MADRID_REHAB_PUBLIC") == "1":
        return (), {}
    # An explicit private-file override retains the established replacement semantics.
    if catalog.DIRECTORY_ENV in os.environ:
        records = catalog.load_directory()
        return records, {"baseline": len(records), "override": True}

    audit = Counter()
    try:
        baseline = catalog.load_directory(path=catalog.DEFAULT_DIRECTORY)
    except (OSError, ValueError, TypeError):
        baseline = ()
        audit["baseline_malformed_batches"] += 1
    audit["baseline"] = len(baseline)
    accepted = list(baseline)
    seen = {key for record in baseline for key in _identity_keys(record)}
    for kind, path in SOURCES.items():
        try:
            batch = catalog._read_rows(path)
        except (OSError, ValueError, TypeError):
            audit[f"{kind}_malformed_batches"] += 1
            continue
        audit[f"{kind}_submitted"] = len(batch)
        for row in batch:
            try:
                record = catalog._parse_professional(row)
            except ValueError:
                audit[f"{kind}_invalid"] += 1
                continue
            keys = set(_identity_keys(record))
            if record.kind != kind or not all(
                _has_valid_geography(link, territories) for link in record.links
            ):
                audit[f"{kind}_invalid"] += 1
            elif seen & keys:
                audit[f"{kind}_duplicates"] += 1
            else:
                seen.update(keys)
                accepted.append(record)
                audit[f"{kind}_added"] += 1
    return tuple(accepted), dict(audit)


def directory_metrics(records):
    """Count observed coverage separately for contact location, service, and works."""
    contacts = Counter()
    municipalities = {kind: set() for kind in ("office", "service", "project", "any")}
    neighborhoods = {kind: set() for kind in municipalities}
    link_counts = Counter()
    services_or_projects = set()
    for person in records:
        contacts["verified"] += 1
        contacts["phone"] += bool(person.phone)
        contacts["email"] += bool(person.email)
        contacts["contact_channel"] += bool(person.phone or person.email)
        contacts["business_tax_id"] += bool(person.company_tax_id)
        for link in set(person.links):
            link_counts[link.kind] += 1
            groups = {"any"}
            if link.kind == "office":
                groups.add("office")
            elif link.kind in SERVICE:
                groups.add("service")
                services_or_projects.add(person.id)
            elif link.kind in PROJECT:
                groups.add("project")
                services_or_projects.add(person.id)
            elif link.kind == "unknown":
                continue
            for key in groups:
                if link.municipality:
                    municipalities[key].add(link.municipality)
                if link.neighborhood:
                    neighborhoods[key].add(link.neighborhood)
    return {
        **contacts,
        "with_service_or_project": len(services_or_projects),
        "municipalities": {kind: len(codes) for kind, codes in municipalities.items()},
        "neighborhoods": {kind: len(codes) for kind, codes in neighborhoods.items()},
        "links": dict(link_counts),
    }
