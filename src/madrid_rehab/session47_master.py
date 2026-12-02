"""Offline publication of the private, traceable commercial master database."""

import argparse
import hashlib
import json
import os
import re
import sqlite3
import tempfile
from collections import Counter, defaultdict
from dataclasses import asdict
from pathlib import Path
from urllib.parse import urlsplit

from . import address_search
from . import session45_professionals as prof
from . import session46_communities as prior
from . import session46_directory as directory
from . import territorial_summary as territories
from .bdns import normalize_nif

ROOT = Path("data/private/session_47")
BDNS_ROOT = ROOT / "bdns"
OFFICIAL = ROOT / "official" / "normalized.json"
PROFESSIONALS = ROOT / "professionals"
REPORT = Path("reports/session_47")
BDNS_URL = "https://www.infosubvenciones.es/bdnstrans/GE/es/concesiones/consulta"

SCHEMA = """
PRAGMA foreign_keys = ON;
CREATE TABLE community(nif TEXT PRIMARY KEY, name TEXT NOT NULL);
CREATE TABLE professional(
  id TEXT PRIMARY KEY, role TEXT NOT NULL, name TEXT NOT NULL, legal_name TEXT,
  company_tax_id TEXT, address TEXT, postal_code TEXT, phone TEXT, email TEXT,
  website TEXT NOT NULL, services_json TEXT NOT NULL
);
CREATE TABLE grant_event(id TEXT PRIMARY KEY);
CREATE TABLE property(id TEXT PRIMARY KEY, kind TEXT NOT NULL, label TEXT NOT NULL,
                      municipality TEXT, cadastral_reference TEXT);
CREATE TABLE project(id TEXT PRIMARY KEY, label TEXT NOT NULL);
CREATE TABLE observation(
  source TEXT NOT NULL, source_id TEXT NOT NULL, record_type TEXT NOT NULL,
  entity_id TEXT, url TEXT NOT NULL, checked_on TEXT, updated_on TEXT, reuse_scope TEXT NOT NULL,
  payload_json TEXT NOT NULL, PRIMARY KEY(source, source_id, record_type)
);
CREATE TABLE grant_observation(
  source TEXT NOT NULL, source_id TEXT NOT NULL, record_type TEXT NOT NULL DEFAULT 'grant',
  grant_id TEXT NOT NULL REFERENCES grant_event, call_id TEXT,
  nif TEXT REFERENCES community, amount_cents INTEGER CHECK(amount_cents >= 0),
  granted_on TEXT, state TEXT NOT NULL, amount_kind TEXT NOT NULL,
  PRIMARY KEY(source, source_id),
  FOREIGN KEY(source, source_id, record_type) REFERENCES observation
);
CREATE TABLE relation(
  type TEXT NOT NULL, from_id TEXT NOT NULL, to_id TEXT NOT NULL, quality TEXT NOT NULL,
  source TEXT NOT NULL, source_id TEXT NOT NULL, record_type TEXT NOT NULL, url TEXT NOT NULL,
  checked_on TEXT, occurred_on TEXT,
  PRIMARY KEY(type, from_id, to_id, source, source_id, record_type),
  FOREIGN KEY(source, source_id, record_type) REFERENCES observation
);
CREATE TABLE review_candidate(
  kind TEXT NOT NULL, left_id TEXT NOT NULL, right_id TEXT NOT NULL, basis TEXT NOT NULL,
  PRIMARY KEY(kind, left_id, right_id, basis)
);
CREATE TABLE input_file(path TEXT PRIMARY KEY, sha256 TEXT NOT NULL);
CREATE VIEW administrator AS SELECT * FROM professional WHERE role='administrator';
CREATE VIEW contractor AS SELECT * FROM professional WHERE role='contractor';
CREATE INDEX relation_pair ON relation(type, from_id, to_id);
CREATE INDEX observation_entity ON observation(record_type, entity_id);
CREATE INDEX grant_index ON grant_observation(grant_id);
"""


def _digest(path):
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _key(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()[:32]


def _nif(value):
    value = normalize_nif(value) if isinstance(value, str) else None
    return value if value and value.startswith("H") else None


class Master:
    def __init__(self, db, geography):
        self.db = db
        self.geography = geography
        self.counts = Counter()
        self.yield_by_source = {}

    def read(self, path, *, required=True):
        if not path.is_file() and not required:
            return None
        content = path.read_bytes()
        self.db.execute(
            "INSERT OR REPLACE INTO input_file VALUES (?, ?)",
            (str(path), hashlib.sha256(content).hexdigest()),
        )
        return json.loads(content)

    def observe(self, source, sid, kind, entity, url, checked, payload, updated=None):
        if not isinstance(url, str) or urlsplit(url).scheme != "https" or not urlsplit(url).netloc:
            raise ValueError(f"Invalid source URL in {source}")
        origin = (source, str(sid), kind)
        self.db.execute(
            "INSERT INTO observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                *origin,
                entity,
                url,
                checked,
                updated,
                "private",
                json.dumps(payload, ensure_ascii=False, default=str),
            ),
        )
        return origin

    def link(self, kind, subject, target, quality, evidence, url, checked, occurred=None):
        self.db.execute(
            "INSERT OR IGNORE INTO relation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (kind, subject, target, quality, *evidence, url, checked, occurred),
        )

    def community(self, value, name):
        nif = _nif(value)
        if nif is None:
            return None
        self.db.execute(
            "INSERT OR IGNORE INTO community VALUES (?, ?)",
            (nif, name or "Comunidad de propietarios"),
        )
        return nif

    def grant(
        self,
        source,
        sid,
        canonical,
        call,
        nif,
        amount,
        date,
        state,
        url,
        checked,
        payload,
        amount_kind,
    ):
        evidence = self.observe(source, sid, "grant", canonical, url, checked, payload)
        self.db.execute("INSERT OR IGNORE INTO grant_event VALUES (?)", (canonical,))
        self.db.execute(
            "INSERT INTO grant_observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (*evidence, canonical, call, nif, amount, date, state, amount_kind),
        )
        if nif:
            self.link(
                "community_grant", nif, canonical, "beneficiary_record", evidence, url, checked
            )
        return evidence

    def location(
        self, evidence, url, checked, address, postal, municipality, parcel, *, nif=None, grant=None
    ):
        if municipality and f"municipality:{municipality}" not in self.geography:
            raise ValueError("Unrecognised official municipality")
        if not address:
            return
        normalized = address_search.normalize(address)
        # Without a verified municipality, equal labels alone do not identify a building.
        identity = (municipality, postal, normalized) if municipality else evidence
        address_id = "address:" + _key(*identity)
        self.db.execute(
            "INSERT OR IGNORE INTO property VALUES (?, ?, ?, ?, ?)",
            (address_id, "documented_address", address, municipality, None),
        )
        if nif:
            self.link(
                "community_property", nif, address_id, "documented_address", evidence, url, checked
            )
        if grant:
            self.link(
                "grant_property", grant, address_id, "documented_address", evidence, url, checked
            )
        if parcel:
            if not municipality or not re.fullmatch(r"[A-Z0-9]{14}", parcel):
                raise ValueError("Invalid documented parcel evidence")
            parcel_id = f"parcel:{parcel}"
            self.db.execute(
                "INSERT OR IGNORE INTO property VALUES (?, ?, ?, ?, ?)",
                (parcel_id, "confirmed_parcel", parcel, municipality, parcel),
            )
            pairs = [("address_parcel", address_id)]
            if nif:
                pairs.append(("community_property", nif))
            if grant:
                pairs.append(("grant_property", grant))
            for kind, subject in pairs:
                self.link(kind, subject, parcel_id, "confirmed_parcel", evidence, url, checked)
        return address_id

    def scalar(self, sql, args=()):
        return self.db.execute(sql, args).fetchone()[0]

    def rows(self, sql, args=()):
        return self.db.execute(sql, args).fetchall()


def _geography():
    # Build only the official code hierarchy, without materialising shapes or grant metrics.
    summary, _, _ = territories.load_summary()
    municipalities = territories.checked_read(
        territories.BOUNDARIES,
        "municipality_boundaries.parquet",
        ["municipality_code"],
        {},
    )
    return {
        **{f"municipality:{code}": {} for code in municipalities.municipality_code},
        **{area["territory_id"]: area for area in summary["territories"]},
    }


def _professional_baseline(master):
    rows, _ = directory.load_reviewed_directory(master.geography)
    baseline = prof.load_directory(path=prof.DEFAULT_DIRECTORY)
    paths = (prof.DEFAULT_DIRECTORY, *directory.SOURCES.values())
    for path in paths:
        master.read(path)
    historic = {record.id for record in baseline}
    return [
        (record, "s45_professionals" if record.id in historic else "s46_professionals")
        for record in rows
    ]


def _same_professional(left, right):
    if left.company_tax_id and right.company_tax_id:
        return left.company_tax_id == right.company_tax_id
    if left.id == right.id:
        return True
    same_host = urlsplit(left.website).hostname.removeprefix("www.") == (
        urlsplit(right.website).hostname.removeprefix("www.")
    )
    return same_host and directory._normalized(left.name) == directory._normalized(right.name)


def _professionals(master):
    baseline = _professional_baseline(master)
    accepted = {record.id: record for record, _ in baseline}
    verified = master.read(PROFESSIONALS / "verification.json")
    master.professional_acquisition = master.read(PROFESSIONALS / "structured_source_metrics.json")
    all_rows = [(record, source, record.id) for record, source in baseline]
    for role, filename in (
        ("administrator", "administrators.json"),
        ("contractor", "contractors.json"),
    ):
        path = PROFESSIONALS / filename
        rows = master.read(path)["professionals"]
        bucket = master.yield_by_source.setdefault("s47_" + role, {})
        bucket["raw"] = len(rows)
        for record in prof.load_directory(path=path):
            if record.kind != role or not all(
                directory._has_valid_geography(link, master.geography) for link in record.links
            ):
                master.counts[f"{role}_invalid"] += 1
                continue
            eligible = [r for r in accepted.values() if r.kind == role]
            strong = [item for item in eligible if _same_professional(record, item)]
            if len(strong) == 1:
                target = strong[0].id
                master.counts[f"{role}_confirmed_duplicates"] += 1
            elif record.id in accepted:
                raise ValueError(
                    "Professional source identifier conflicts with another role or identity"
                )
            else:
                target = record.id
                for item in eligible:
                    if set(directory._identity_keys(record)) & set(directory._identity_keys(item)):
                        master.db.execute(
                            "INSERT OR IGNORE INTO review_candidate VALUES (?, ?, ?, ?)",
                            ("professional", item.id, target, "shared_domain_or_name"),
                        )
                accepted[target] = record
                master.counts[f"{role}_added"] += 1
            all_rows.append((record, "s47_professionals", target))
        bucket["new_profiles"] = master.counts[f"{role}_added"]
        bucket["valid_observations"] = len(rows) - master.counts[f"{role}_invalid"]
    for record in accepted.values():
        master.db.execute(
            "INSERT INTO professional VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                record.id,
                record.kind,
                record.name,
                record.legal_name,
                record.company_tax_id,
                record.address,
                record.postal_code,
                record.phone,
                record.email,
                record.website,
                json.dumps(record.services, ensure_ascii=False),
            ),
        )
    for record, source, target in all_rows:
        checked = record.verified_on.isoformat()
        master.observe(
            source,
            record.id,
            "professional",
            target,
            record.source_url,
            checked,
            asdict(record),
            record.source_updated_on,
        )
        for link in record.links:
            if link.kind == "unknown":
                continue
            area = (
                "neighborhood:" + link.neighborhood
                if link.neighborhood
                else "district:" + link.district
                if link.district
                else "municipality:" + link.municipality
                if link.municipality
                else "region:28"
            )
            link_evidence = master.observe(
                source,
                f"{record.id}:{_key(asdict(link))}",
                "professional_link",
                target,
                link.source_url,
                checked,
                asdict(link),
                link.source_updated_on,
            )
            master.link(
                "professional_territory:" + link.kind,
                target,
                area,
                link.quality,
                link_evidence,
                link.source_url,
                checked,
                link.occurred_on,
            )
            if link.kind in directory.PROJECT:
                project = "project:" + _key(
                    target, link.source_url, area, link.note, link.occurred_on
                )
                master.db.execute(
                    "INSERT OR IGNORE INTO project VALUES (?, ?)",
                    (project, link.note or link.area_name),
                )
                master.link(
                    "contractor_project:" + link.kind,
                    target,
                    project,
                    link.quality,
                    link_evidence,
                    link.source_url,
                    checked,
                    link.occurred_on,
                )
                master.link(
                    "project_territory",
                    project,
                    area,
                    link.quality,
                    link_evidence,
                    link.source_url,
                    checked,
                    link.occurred_on,
                )
                checks = verified.get(record.id.removeprefix("s47-"), {})
                if (
                    source == "s47_professionals"
                    and checks.get("work_source") == link.source_url
                    and checks.get("work_address")
                    and checks.get("work_area_census_local_ids")
                    and link.municipality
                ):
                    work_source = master.observe(
                        source,
                        f"{record.id}:work-address",
                        "project_address",
                        project,
                        link.source_url,
                        checked,
                        checks,
                    )
                    address = master.location(
                        work_source,
                        link.source_url,
                        checked,
                        checks["work_address"],
                        None,
                        link.municipality,
                        None,
                    )
                    master.link(
                        "project_property",
                        project,
                        address,
                        "self_reported_address",
                        work_source,
                        link.source_url,
                        checked,
                        link.occurred_on,
                    )
    return baseline, tuple(accepted.values())


def _bdns(master, checkpoint, source, namespace):
    if checkpoint is None:
        return set()
    grants, repeats, conflicts = prior.unique_grants(checkpoint)
    master.counts.update({"bdns_result_duplicates": repeats, "bdns_conflicts": conflicts})
    master.counts["bdns_nifs_queried"] = len(checkpoint["completed"])
    master.counts["bdns_nifs_attempted"] = len(checkpoint.get("attempted_nifs", []))
    master.counts["bdns_grants_retrieved"] = len(grants)
    master.counts["bdns_baseline_grants"] = len(prior.unique_grants(source)[0])
    master.counts["bdns_baseline_nifs"] = len(source["completed"])
    master.counts["bdns_grants_new"] = len(
        {row["id_concesion"] for row in grants}
        - {row["id_concesion"] for row in prior.unique_grants(source)[0]}
    )
    for row in grants:
        _store_bdns(master, row, namespace)
    return {str(row["id_concesion"]) for row in grants}


def _store_bdns(master, row, namespace):
    sid = str(row["id_concesion"])
    nif = master.community(row["nif_beneficiario"], row["nombre_beneficiario"])
    if not nif:
        raise ValueError("BDNS row lacks verified H entity")
    master.grant(
        namespace,
        sid,
        f"bdns:{sid}",
        str(row["id_convocatoria"]),
        nif,
        row["importe"],
        row["fecha_concesion"],
        row["estado"],
        BDNS_URL,
        row["fecha_extraccion"],
        row,
        "approved_grant",
    )


def _ascensores(master, rows, links, search):
    crosswalk = {}
    for link in links:
        sid = link["expediente"]
        value = (str(link["id_concesion"]), link["nif"])
        if sid in crosswalk and crosswalk[sid] != value:
            raise ValueError("Conflicting Ascensores award crosswalk")
        crosswalk[sid] = value
    source = "cam_ascensores_2023"
    unique = set()
    for row in rows:
        sid = row["expediente"]
        nif = master.community(row["nif"], row["denominacion"])
        if not nif:
            raise ValueError("Invalid NIF in the validated Ascensores annex")
        unique.add(nif)
        if sid in crosswalk and crosswalk[sid][1] != nif:
            raise ValueError("Conflicting Ascensores beneficiary evidence")
        grant = f"bdns:{crosswalk[sid][0]}" if sid in crosswalk else f"{source}:{sid}"
        if sid in crosswalk and not master.scalar(
            "SELECT count(*) FROM grant_event WHERE id=?", (grant,)
        ):
            raise ValueError("Ascensores crosswalk points to an uncaptured award")
        url, checked = row["fuente_identificacion"], row["fecha_consulta"]
        evidence = master.grant(
            source,
            sid,
            grant,
            prior.CALL,
            nif,
            row["importe_centimos"],
            row["fecha_resolucion"],
            "conditional" if row["condicionada"] else "granted",
            url,
            checked,
            row,
            "published_annex_amount",
        )
        verified, parcel = prior._exact_madrid_address(row, search)
        master.location(
            evidence,
            url,
            checked,
            row["direccion_documentada"],
            row["codigo_postal"],
            "28079" if verified else None,
            parcel,
            nif=nif,
            grant=grant,
        )
    master.counts["ascensores_confirmed_crosswalks"] = len(crosswalk)
    master.counts["ascensores_communities"] = len(unique)
    master.counts["ascensores_before_pending"] = len(unique) - master.counts["bdns_baseline_nifs"]
    master.counts["ascensores_after_pending"] = len(unique) - master.counts["bdns_nifs_queried"]
    master.yield_by_source[source] = {
        "raw": len(rows) + sum(master.annex_issues.values()),
        "unique": len(rows),
        "new_observations": len(rows),
        "new_communities_this_session": 0,
        "quality": "official published annex mapped at address level",
    }


def _historical(master, previous, documented):
    for row in previous:
        _store_bdns(master, row, "bdns_s40")
    for item in documented:
        if item["calidad_documental"] != "A" or not item["duplicado_bdns_plan_confirmado"]:
            continue
        row, geography = item["bdns"], item["geografia"]
        claim, contract = item["evidencia_anexos"], item["expedientes_anexo_s23"]
        if len(claim) != 1 or len(contract) != 1:
            raise ValueError("Unexpected S41 documentary crosswalk")
        (evidence,) = claim
        (review,) = contract
        canonical = f"bdns:{row['id_concesion']}"
        if not master.scalar("SELECT count(*) FROM grant_event WHERE id=?", (canonical,)):
            raise ValueError("S41 crosswalk points to an uncaptured award")
        nif = _nif(row["nif_beneficiario"])
        receipt = master.grant(
            "plan_rehabilita_s23",
            review["expediente"],
            canonical,
            str(row["id_convocatoria"]),
            nif,
            review["importe_revisado_centimos"],
            evidence["fecha_decreto"],
            "municipal_review",
            evidence["fuente"],
            row["fecha_extraccion"],
            item,
            "reviewed_municipal_grant",
        )
        master.location(
            receipt,
            evidence["fuente"],
            row["fecha_extraccion"],
            geography.get("direccion_boam"),
            None,
            geography.get("municipio"),
            geography.get("referencia_catastral"),
            nif=nif,
            grant=canonical,
        )
        master.counts["historical_confirmed_duplicates"] += 1


def _grant_signature(row):
    call = row.get("call_id")
    nif = _nif(row.get("nif"))
    amount = row.get("amount_cents")
    return (str(call), nif, amount) if call and nif and type(amount) is int else None


def _official_crosswalk(master, grants):
    """Match only a unique exact beneficiary/call/amount and official award date."""
    by_signature = defaultdict(set)
    for event, call, nif, amount, date in master.rows("""
        SELECT DISTINCT grant_id, call_id, nif, amount_cents, granted_on
        FROM grant_observation WHERE amount_kind='approved_grant'
    """):
        if call and nif and amount is not None:
            by_signature[(call, nif, amount)].add((event, date))
    within_source = Counter(
        (row["source"], _grant_signature(row), row.get("granted_on")) for row in grants
    )
    decisions = {}
    for row in grants:
        source, sid = row["source"], str(row["source_id"])
        signature = _grant_signature(row)
        date = row.get("granted_on")
        if not signature:
            continue
        compatible = by_signature[signature]
        if signature[0] == "CAM-ACCESS-2023":
            compatible = set().union(
                *(by_signature[(call, *signature[1:])] for call in ("722886", "722972"))
            )
            for event, _ in compatible:
                master.db.execute(
                    "INSERT OR IGNORE INTO review_candidate VALUES (?, ?, ?, ?)",
                    ("grant", f"{source}:{sid}", event, "same_beneficiary_amount_possible_call"),
                )
            continue
        if (
            row["state"] == "granted"
            and date
            and len(date) == 10
            and len(compatible) == 1
            and within_source[(source, signature, date)] == 1
        ):
            ((event, published_date),) = compatible
            if date == published_date:
                decisions[(source, sid)] = event
                continue
        for event, _ in compatible:
            master.db.execute(
                "INSERT OR IGNORE INTO review_candidate VALUES (?, ?, ?, ?)",
                ("grant", f"{source}:{sid}", event, "same_call_beneficiary_amount"),
            )
    return decisions


def _official(master, document, search):
    if not document:
        return
    counts = {}
    crosswalk = _official_crosswalk(master, document["grants"])
    master.counts["official_exact_crosswalks"] = len(crosswalk)
    for row in document["communities"]:
        source = row["source"]
        nif = master.community(row.get("nif"), row.get("name"))
        if not nif:
            raise ValueError(f"Unverified H identity in {source}")
        receipt = master.observe(
            source,
            row["source_id"],
            "community",
            nif,
            row["source_url"],
            row["checked_on"],
            row,
            row.get("updated_on"),
        )
        if row.get("address"):
            master.location(
                receipt,
                row["source_url"],
                row["checked_on"],
                row["address"],
                row.get("postal_code"),
                row.get("municipality_code"),
                None,
                nif=nif,
            )
    for row in document["grants"]:
        source, sid = row["source"], str(row["source_id"])
        nif = master.community(row.get("nif"), row.get("name"))
        if row.get("nif") and not nif:
            raise ValueError(f"Unverified H identity in {source}")
        bdns_id = row.get("bdns_grant_id")
        if bdns_id and not str(bdns_id).isdigit():
            raise ValueError(f"Invalid published BDNS award ID in {source}")
        if bdns_id:
            grant = f"bdns:{bdns_id}"
            if crosswalk.get((source, sid), grant) != grant:
                raise ValueError(f"Published BDNS ID conflicts with documentary match in {source}")
        else:
            grant = crosswalk.get((source, sid), f"{source}:{sid}")
        receipt = master.grant(
            source,
            sid,
            grant,
            row.get("call_id"),
            nif,
            row.get("amount_cents"),
            row.get("granted_on"),
            row["state"],
            row["source_url"],
            row["checked_on"],
            row,
            row.get("amount_kind", "grant_award"),
        )
        if row.get("address"):
            municipality, parcel = row.get("municipality_code"), None
            if municipality in (None, "28079") and row.get("postal_code"):
                found, parcel = prior._exact_madrid_address(
                    {"codigo_postal": row["postal_code"], "direccion_documentada": row["address"]},
                    search,
                )
                if found:
                    municipality = "28079"
            master.location(
                receipt,
                row["source_url"],
                row["checked_on"],
                row["address"],
                row.get("postal_code"),
                municipality,
                parcel,
                nif=nif,
                grant=grant,
            )
        counts[source] = counts.get(source, 0) + 1
    for source, count in counts.items():
        master.yield_by_source[source] = {
            **document["metrics"][source],
            "unique": count,
            "new_observations": count,
            "quality": "official, source-specific award observation",
        }
    for filename, expected in document["input_sha256"].items():
        if Path(filename).name != filename:
            raise ValueError("Invalid acquisition manifest filename")
        path = OFFICIAL.parent / filename
        if _digest(path) != expected:
            raise ValueError(f"Acquired source hash mismatch: {filename}")
        master.db.execute("INSERT INTO input_file VALUES (?, ?)", (str(path), expected))
    statistics = master.read(OFFICIAL.parent / "protected_series.json")
    checked = document["grants"][0]["checked_on"]
    for index, row in enumerate(statistics["rows"], start=1):
        master.observe(
            "protected_statistics",
            str(index),
            "statistic",
            None,
            statistics["source_url"],
            checked,
            row,
        )
    master.yield_by_source["protected_statistics"] = {
        **document["metrics"]["protected_statistics"],
        "new_observations": len(statistics["rows"]),
        "quality": "published territorial aggregate",
    }


def _build_contents(master, search, bdns_root):
    source = master.read(prior.ROOT / "checkpoint.json")
    active = master.read(bdns_root / "checkpoint.json", required=bdns_root != BDNS_ROOT)
    links = master.read(
        (bdns_root if active is not None else prior.ROOT) / "links.json",
    )
    annex = master.read(prior.ROOT / "annex.json")
    pdf = prior.ROOT / "ascensores_2023_listado_oficial.pdf"
    if _digest(pdf) != annex["sha256"] or any(
        item["source_sha256"] != annex["sha256"] for item in (source, active) if item is not None
    ):
        raise ValueError("Ascensores captures disagree with archived PDF")
    master.db.execute("INSERT INTO input_file VALUES (?, ?)", (str(pdf), annex["sha256"]))
    master.annex_issues = annex["issues"]
    bdns_ids = _bdns(master, active or source, source, "bdns_s47" if active else "bdns_s46")
    _ascensores(master, annex["records"], links, search)
    master.counts["bdns_grants_address_verified"] = len(
        {row["id_concesion"] for row in links if str(row["id_concesion"]) in bdns_ids}
    )
    master.counts["bdns_grants_parcel_verified"] = len(
        {
            row["id_concesion"]
            for row in links
            if row.get("referencia_catastral") and str(row["id_concesion"]) in bdns_ids
        }
    )
    _historical(master, master.read(prior.S40), master.read(prior.S41))
    before_official = master.scalar("SELECT count(*) FROM community")
    _official(master, master.read(OFFICIAL), search)
    master.counts["official_new_communities"] = (
        master.scalar("SELECT count(*) FROM community") - before_official
    )
    campaign = master.read(
        (bdns_root if active is not None else prior.ROOT) / "summary.json",
    )
    if campaign["metrics"]["nifs_completed"] != master.counts["bdns_nifs_queried"] or (
        campaign["metrics"]["grants_documented_addresses"]
        != master.counts["bdns_grants_address_verified"]
    ):
        raise ValueError("Use a coherent BDNS campaign snapshot")
    master.campaign = campaign.get("session47", {})
    return _professionals(master)


def _metrics(master, baseline, professionals):
    before_directory = tuple(record for record, _ in baseline)
    relations = {
        relation: count
        for relation, count in master.rows("""
        SELECT type, count(*) FROM (SELECT DISTINCT type, from_id, to_id FROM relation) GROUP BY type
        """)
    }
    source_counts = master.rows(
        "SELECT source, record_type, count(*) FROM observation GROUP BY 1,2"
    )
    for source, kind, count in source_counts:
        row = master.yield_by_source.setdefault(source, {})
        row[f"{kind}_observations"] = count
    return {
        "baseline": {
            "communities_session46_inventory": master.counts["ascensores_communities"],
            **{
                role: sum(record.kind == role for record in before_directory)
                for role in prof.PROFESSIONAL_KINDS
            },
        },
        "communities": master.scalar("SELECT count(*) FROM community"),
        "community_municipalities": master.scalar("""
            SELECT count(DISTINCT p.municipality) FROM property p JOIN relation r ON r.to_id=p.id
            WHERE r.type='community_property'
        """),
        "grant_events_after_confirmed_dedup": master.scalar("SELECT count(*) FROM grant_event"),
        "grant_source_observations": master.scalar("SELECT count(*) FROM grant_observation"),
        "grants_with_community": master.scalar(
            "SELECT count(DISTINCT grant_id) FROM grant_observation WHERE nif IS NOT NULL"
        ),
        "grants_with_address": master.scalar(
            "SELECT count(DISTINCT from_id) FROM relation WHERE type='grant_property' AND quality='documented_address'"
        ),
        "grants_with_parcel": master.scalar(
            "SELECT count(DISTINCT from_id) FROM relation WHERE type='grant_property' AND quality='confirmed_parcel'"
        ),
        "communities_with_address": master.scalar(
            "SELECT count(DISTINCT from_id) FROM relation WHERE type='community_property' AND quality='documented_address'"
        ),
        "communities_with_parcel": master.scalar(
            "SELECT count(DISTINCT from_id) FROM relation WHERE type='community_property' AND quality='confirmed_parcel'"
        ),
        "projects": master.scalar("SELECT count(*) FROM project"),
        "review_candidates": master.scalar("SELECT count(*) FROM review_candidate"),
        "directory": {
            **directory.directory_metrics(professionals),
            "web": sum(bool(r.website) for r in professionals),
        },
        "by_role": {
            role: directory.directory_metrics([r for r in professionals if r.kind == role])
            for role in sorted(prof.PROFESSIONAL_KINDS)
        },
        "relations": relations,
        "only_verified_merges": dict(master.counts),
        "source_yield": master.yield_by_source,
        "bdns_campaign": master.campaign,
        "professional_acquisition": master.professional_acquisition,
        "investigated_nonintegrable": {
            "empresascif": "commercial terms unverified and advertised public API returned 404",
            "cafmadrid": "manual verification only; commercial use of personal listings restricted",
            "rea": "specific registration lookup, no bulk licence or residential work evidence",
            "remp": "sectoral registry; no relevant residential activity demonstrated",
        },
        "inputs_sha256": dict(master.rows("SELECT path, sha256 FROM input_file ORDER BY path")),
    }


def build(output, report, *, search=address_search.search, bdns_root=BDNS_ROOT):
    """Build to fresh paths; a failed validation leaves prior runs untouched."""
    if os.getenv("MADRID_REHAB_PUBLIC") == "1" or prof.DIRECTORY_ENV in os.environ:
        raise ValueError("Master requires the default private source configuration")
    if output.exists() or report.exists():
        raise FileExistsError("Use new output and report paths")
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    report.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=output.parent, suffix=".sqlite") as temp:
        private_file = Path(temp.name)
        connection = sqlite3.connect(private_file)
        try:
            connection.executescript(SCHEMA)
            master = Master(connection, _geography())
            baseline, professionals = _build_contents(master, search, bdns_root)
            metrics = _metrics(master, baseline, professionals)
            if (
                master.rows("PRAGMA foreign_key_check")
                or master.scalar("PRAGMA quick_check") != "ok"
            ):
                raise ValueError("Master integrity check failed")
            connection.commit()
        finally:
            connection.close()
        os.link(private_file, output)
        try:
            with tempfile.NamedTemporaryFile(
                dir=report.parent, mode="w", encoding="utf-8"
            ) as handle:
                json.dump(metrics, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.link(handle.name, report)
        except (OSError, ValueError, TypeError):
            output.unlink()
            raise
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "master_01.sqlite")
    parser.add_argument("--report", type=Path, default=REPORT / "quality_01.json")
    parser.add_argument("--bdns-dir", type=Path, default=BDNS_ROOT)
    args = parser.parse_args()
    metrics = build(args.output, args.report, bdns_root=args.bdns_dir)
    print(
        json.dumps(
            {key: metrics[key] for key in ("communities", "grant_events_after_confirmed_dedup")}
        )
    )


if __name__ == "__main__":
    main()
