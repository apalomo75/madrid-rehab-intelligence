"""Private, offline reader for manually verified professional contacts."""

import json
import os
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

DEFAULT_DIRECTORY = Path("data/private/session_45/professionals.json")
DIRECTORY_ENV = "MADRID_REHAB_PROFESSIONALS_PATH"
PROFESSIONAL_KINDS = {"administrator", "contractor"}
LINK_KINDS = {
    "office",
    "declared_service",
    "managed_community",
    "awarded_work",
    "completed_work",
    "documented_project",
    "unknown",
}


def _https(url: str) -> bool:
    parsed = urlsplit(url)
    return (
        parsed.scheme == "https"
        and bool(parsed.hostname)
        and parsed.username is None
        and not any(char.isspace() for char in url)
    )


def _check_partial_date(value):
    if value is None:
        return
    if not re.fullmatch(r"[0-9]{4}(?:-[0-9]{2}(?:-[0-9]{2})?)?", value):
        raise ValueError("Invalid source date format")
    date.fromisoformat((value + "-01-01")[:10])


@dataclass(frozen=True)
class ProfessionalLink:
    kind: str
    area_name: str
    source_url: str
    quality: str
    municipality: str | None = None
    district: str | None = None
    neighborhood: str | None = None
    note: str | None = None
    note_en: str | None = None
    occurred_on: str | None = None
    source_updated_on: str | None = None

    def __post_init__(self) -> None:
        if self.kind not in LINK_KINDS or self.quality not in {"self_reported", "documented"}:
            raise ValueError("Invalid professional evidence type")
        for value in (self.occurred_on, self.source_updated_on):
            _check_partial_date(value)
        if not self.area_name.strip() or not _https(self.source_url):
            raise ValueError("Professional evidence requires a named area and HTTPS source")
        if self.municipality is not None and not re.fullmatch(r"28[0-9]{3}", self.municipality):
            raise ValueError("Invalid INE municipality code")
        if (self.district is not None and self.municipality is None) or (
            self.neighborhood is not None and self.district is None
        ):
            raise ValueError("Incomplete professional geography")
        if self.kind == "office" and self.municipality is None:
            raise ValueError("A located office needs an identified municipality")
        if self.kind in {"awarded_work", "managed_community"} and self.quality != "documented":
            raise ValueError("A contracted relationship requires documentary evidence")


@dataclass(frozen=True)
class Professional:
    id: str
    kind: str
    name: str
    website: str
    source_url: str
    verified_on: date
    services: tuple[str, ...]
    links: tuple[ProfessionalLink, ...]
    legal_name: str | None = None
    office_municipality: str | None = None
    address: str | None = None
    postal_code: str | None = None
    phone: str | None = None
    email: str | None = None
    services_en: tuple[str, ...] = ()
    company_tax_id: str | None = None
    source_updated_on: str | None = None
    reuse_scope: str = "private"
    field_sources: dict[str, str] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not self.id or not self.name or self.kind not in PROFESSIONAL_KINDS:
            raise ValueError("Invalid professional identity")
        if not _https(self.website) or not _https(self.source_url) or not self.links:
            raise ValueError("Professional identity requires site, source and territorial evidence")
        if self.company_tax_id and not re.fullmatch(
            r"[ABCDEFGHJNPQRSUVW][0-9]{7}[0-9A-J]", self.company_tax_id
        ):
            raise ValueError("Invalid Spanish legal entity tax ID format")
        _check_partial_date(self.source_updated_on)
        if self.reuse_scope != "private":
            raise ValueError("Professional records require private scope")
        if any(
            not _https(url) or not getattr(self, key, None)
            for key, url in self.field_sources.items()
        ):
            raise ValueError("Invalid professional field provenance")


@dataclass(frozen=True)
class ProfessionalMatch:
    professional: Professional
    links: tuple[ProfessionalLink, ...]


def _read_rows(filename):
    try:
        payload = json.loads(filename.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []
    if (
        not isinstance(payload, dict)
        or payload.get("schema_version") != 1
        or payload.get("visibility") != "private"
        or not isinstance(payload.get("professionals"), list)
    ):
        raise ValueError("Unsupported private directory schema")
    return payload["professionals"]


def _parse_professional(row):
    try:
        return Professional(
            **{
                **row,
                "verified_on": date.fromisoformat(row["verified_on"]),
                "services": tuple(row["services"]),
                "services_en": tuple(row.get("services_en", ())),
                "links": tuple(ProfessionalLink(**link) for link in row["links"]),
            }
        )
    except (AttributeError, KeyError, TypeError) as exc:
        raise ValueError("Malformed private professional record") from exc


def load_directory(*, public: bool = False, path: Path | None = None) -> tuple[Professional, ...]:
    """Read the isolated directory. Public mode returns before touching any file."""
    if public or os.getenv("MADRID_REHAB_PUBLIC") == "1":
        return ()
    filename = path if path is not None else Path(os.getenv(DIRECTORY_ENV, str(DEFAULT_DIRECTORY)))
    records = tuple(_parse_professional(row) for row in _read_rows(filename))
    if len({record.id for record in records}) != len(records):
        raise ValueError("Duplicate professional identity")
    return records


def professionals_for_zone(
    records: Iterable[Professional],
    *,
    kind: str,
    municipality: str | None = None,
    district: str | None = None,
    neighborhood: str | None = None,
) -> tuple[ProfessionalMatch, ...]:
    """Keep local evidence and its descendants without inheriting broader claims."""
    matches = []
    for record in records:
        if record.kind != kind:
            continue
        links = tuple(
            link
            for link in record.links
            if (municipality is None or municipality == link.municipality)
            and (district is None or district == link.district)
            and (neighborhood is None or neighborhood == link.neighborhood)
            and (municipality is None or link.kind != "unknown")
        )
        if links:
            matches.append(ProfessionalMatch(record, links))
    return tuple(sorted(matches, key=lambda match: match.professional.name.casefold()))
