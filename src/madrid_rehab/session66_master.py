"""Consolidate private S66 acquisition batches and preserve their source evidence."""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sqlite3
from pathlib import Path
from urllib.parse import urlsplit

from madrid_rehab.bdns import normalize_nif
from madrid_rehab.session64_master import copy_s63_to_s64
from madrid_rehab.session65_administrative import (
    baseline_no_nif,
    checked_date,
    community_ref_key,
    official,
    normalized,
)
from madrid_rehab.session65_master import ROLE_GROUPS, scalar
from madrid_rehab.session65_professionals import (
    GENERIC_NAMES,
    Identities,
    ReviewedBuilder,
    baseline_identities,
    name_key,
    organization_tax,
)
from madrid_rehab.session65_raw import stable_id

ROOT = Path(__file__).resolve().parents[2]
BASELINE = ROOT / "data/private/session_65/master_session65.sqlite"
SESSION = ROOT / "data/private/session_66"
SCHEMA = """
CREATE TABLE IF NOT EXISTS s66_batch_checkpoint (
    batch TEXT PRIMARY KEY, manifests_sha256 TEXT NOT NULL, records_sha256 TEXT NOT NULL,
    input_records INTEGER NOT NULL CHECK(input_records >= 0),
    net_records INTEGER NOT NULL CHECK(net_records >= 0)
);
CREATE TABLE IF NOT EXISTS s66_source (
    source_id TEXT PRIMARY KEY, url TEXT NOT NULL, sha256 TEXT NOT NULL,
    path TEXT NOT NULL, terms TEXT NOT NULL, retrieved_at TEXT NOT NULL,
    municipality TEXT, examined INTEGER NOT NULL CHECK(examined >= 0),
    batch TEXT NOT NULL, metadata TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS s66_record (
    record_id TEXT PRIMARY KEY, kind TEXT NOT NULL, document_key TEXT NOT NULL,
    status TEXT NOT NULL, municipality TEXT, address TEXT, event_date TEXT,
    case_id TEXT, published_name TEXT, published_nif TEXT, role TEXT,
    first_source_id TEXT NOT NULL REFERENCES s66_source, payload TEXT NOT NULL,
    UNIQUE(kind,document_key)
);
CREATE TABLE IF NOT EXISTS s66_occurrence (
    record_id TEXT NOT NULL REFERENCES s66_record, source_id TEXT NOT NULL REFERENCES s66_source,
    locator TEXT NOT NULL, payload TEXT NOT NULL,
    PRIMARY KEY (record_id,source_id,locator)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS s66_occurrence_source ON s66_occurrence(source_id);
CREATE TABLE IF NOT EXISTS s66_professional_decision (
    record_id TEXT PRIMARY KEY REFERENCES s66_record,
    entity_id TEXT REFERENCES commercial_entity, disposition TEXT NOT NULL,
    basis TEXT NOT NULL, alternatives TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS s66_community_reference (
    record_id TEXT PRIMARY KEY REFERENCES s66_record,
    nif TEXT REFERENCES community, literal_key TEXT, disposition TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS s66_relationship (
    record_id TEXT NOT NULL REFERENCES s66_record,
    predicate TEXT NOT NULL, target TEXT NOT NULL, evidence TEXT NOT NULL,
    basis TEXT NOT NULL, PRIMARY KEY(record_id,predicate,target)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS s66_relationship_target ON s66_relationship(predicate,target);
"""
ROLES = {role for group in ROLE_GROUPS.values() for role in group}


def compact(value) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def read_rows(path: Path):
    with path.open(encoding="utf-8-sig") as file:
        for line in file:
            if line.strip():
                yield json.loads(line)


def import_source(db: sqlite3.Connection, row: dict, batch: str, root: Path) -> None:
    path = (root / row["path"]).resolve()
    url = urlsplit(row["url"])
    if (
        url.scheme not in {"https", "http"}
        or not url.hostname
        or not path.is_relative_to(root / "data")
        or not str(row["terms"]).strip()
        or not str(row["retrieved_at"]).strip()
    ):
        raise ValueError(f"Invalid source manifest: {row['id']}")
    previous = db.execute(
        "SELECT url,sha256,path FROM s66_source WHERE source_id=?", (row["id"],)
    ).fetchone()
    identity = (row["url"], row["sha256"], row["path"])
    if previous:
        if tuple(previous) != identity:
            raise ValueError(f"Conflicting source identity: {row['id']}")
        return
    if digest(path) != row["sha256"]:
        raise ValueError(f"Capture hash mismatch: {path}")
    db.execute(
        "INSERT INTO s66_source VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            row["id"],
            *identity,
            row["terms"],
            row["retrieved_at"],
            row.get("municipality"),
            int(row.get("examined", 0)),
            batch,
            compact(row),
        ),
    )


def full_matcher(db: sqlite3.Connection) -> Identities:
    matcher, _ = baseline_identities(db)
    for row in db.execute("SELECT * FROM commercial_entity WHERE first_source_table='s65'"):
        matcher.add(row["entity_id"], dict(row))
    for row in db.execute("""
        SELECT s.entity_id,s.raw_json,e.display_name FROM commercial_entity_source s
        JOIN commercial_entity e USING(entity_id) WHERE s.source_table='s65'
    """):
        evidence = json.loads(row["raw_json"])
        if isinstance(evidence, dict):
            evidence.setdefault("display_name", row["display_name"])
            matcher.add(row["entity_id"], evidence)
    return matcher


def relation(db, record_id, predicate, target, evidence, basis):
    db.execute(
        "INSERT OR IGNORE INTO s66_relationship VALUES(?,?,?,?,?)",
        (record_id, predicate, target, evidence, basis),
    )


def resolve_professional(db, builder, matcher, record_id, row, source) -> None:
    name = row.get("name") or ""
    tax = organization_tax(row.get("nif") or "")
    payload = row.get("payload") or {}
    role = row.get("role")
    record = {
        "display_name": name,
        "legal_name": payload.get("legal_name"),
        "tax_id": tax,
        "website": payload.get("website"),
        "phone": payload.get("phone"),
        "email": payload.get("email"),
        "register_sheet": payload.get("register_sheet") or payload.get("registry_sheet"),
        "office_address": payload.get("office_address")
        or (row.get("address") if payload.get("office_type") else None),
        "office_municipality": payload.get("office_municipality")
        or (row.get("municipality") if payload.get("office_type") else None),
        "specialty": payload.get("specialty"),
        "source_url": source["url"],
        "source_name": source["batch"],
        "reuse_scope": source["terms"],
        "checked_on": source["retrieved_at"],
        "evidence_payload": payload,
    }
    entity, basis, alternatives = matcher.match(record)
    valid_name = len(name_key(name)) >= 4 and name_key(name) not in GENERIC_NAMES
    existing = entity
    if role in ROLES and valid_name:
        level = "B" if any(record[key] for key in ("website", "phone", "email")) else "C"
        if payload.get("evidence_level") == "A" and official(source["url"]):
            level = "A"
        pending = not entity and bool(alternatives or payload.get("identity_review"))
        entity = builder.add(
            "s66",
            record_id,
            record,
            forced_type=role,
            level="D" if pending else level,
            forced_entity_id=entity,
            pending_only=pending,
        )
        if entity:
            matcher.add(entity, record)
            if row["kind"] == "professional":
                status = row["status"]
                if status.startswith(
                    ("agente_cualificado_", "organismo_control_", "habilitacion_ECU_")
                ) and official(source["url"]):
                    relation(
                        db,
                        record_id,
                        "published_professional_qualification",
                        entity,
                        "verified",
                        status,
                    )
                elif status.startswith(("servicio_declarado", "actividad_declarada")):
                    relation(
                        db,
                        record_id,
                        "declared_professional_service",
                        entity,
                        "declared",
                        "first_party",
                    )
    if row["kind"] == "contract":
        parties = payload.get("corporate_parties") or [
            {"name": name, "nif": tax, "party_role": payload.get("party_role")}
        ]
        for party in parties:
            party_role = party.get("party_role")
            if not party_role:
                continue
            party_tax = organization_tax(party.get("nif") or "")
            party_name = party.get("name") or ""
            known = matcher.index.get(("tax", party_tax), set())
            predicate = "contract_party:" + party_role
            if len(known) == 1:
                relation(
                    db,
                    record_id,
                    predicate,
                    next(iter(known)),
                    "verified",
                    "explicit_role_and_corporate_nif",
                )
            elif party_tax or len(name_key(party_name)) >= 4:
                relation(
                    db,
                    record_id,
                    predicate,
                    party_tax or party_name,
                    "documented",
                    "explicit_role_and_corporate_nif" if party_tax else "explicit_role_and_name",
                )
    if row["kind"] == "professional" or role in ROLES:
        disposition = "review" if not entity else "enriched" if existing else "new_identity"
        db.execute(
            "INSERT INTO s66_professional_decision VALUES(?,?,?,?,?)",
            (record_id, entity, disposition, basis, compact(sorted(alternatives))),
        )


def resolve_community(db, record_id, row, source, historical_literals) -> None:
    payload = row.get("payload") or {}
    if (
        row["kind"] != "community"
        and row.get("role") != "comunidad_beneficiaria_publicada"
        and not payload.get("community_beneficiary")
    ):
        return
    name = row.get("name") or ""
    published = row.get("nif") or ""
    nif = normalize_nif(published) if published else None
    literal = None
    if nif and nif.startswith("H") and official(source["url"]):
        inserted = db.execute("INSERT OR IGNORE INTO community VALUES(?,?)", (nif, name or nif))
        disposition = "new_h" if inserted.rowcount else "known_h"
        if row.get("case_id") or row["kind"] == "grant":
            relation(
                db,
                record_id,
                "published_community_beneficiary"
                if row["kind"] == "grant"
                else "community_in_published_case",
                nif,
                "verified",
                "published_valid_h",
            )
    else:
        nif = None
        literal = community_ref_key(name, row.get("municipality") or "", row.get("address") or "")
        if published:
            disposition = "identifier_review"
        elif not literal:
            disposition = "incomplete_literal"
        elif literal in historical_literals:
            disposition = "known_literal"
        else:
            disposition = "new_literal"
            historical_literals.add(literal)
    db.execute(
        "INSERT INTO s66_community_reference VALUES(?,?,?,?)",
        (record_id, nif, literal, disposition),
    )


def resolve_bdns(db, record_id, row, source) -> None:
    data = row.get("payload") or {}
    code = data.get("published_concession_id", "")
    call = data.get("call_id", "")
    amount = data.get("amount_cents")
    day = checked_date(row.get("date") or "")
    nif = organization_tax(row.get("nif") or "")
    if not (
        row["status"] == "concesion_publicada_snpsap"
        and data.get("source_namespace") == "bdns"
        and data.get("amount_kind") == "grant_award"
        and official(source["url"])
        and isinstance(code, str)
        and re.fullmatch(r"[1-9][0-9]+", code)
        and data.get("published_concession_literal") == "SB" + code
        and isinstance(call, str)
        and re.fullmatch(r"[1-9][0-9]+", call)
        and type(amount) is int
        and amount >= 0
        and day
        and nif
    ):
        return
    grant_id = "bdns:" + code
    existing = db.execute("SELECT 1 FROM grant_event WHERE id=?", (grant_id,)).fetchone()
    if existing:
        exact = db.execute(
            """SELECT 1 FROM grant_observation
               WHERE grant_id=? AND call_id=? AND nif=? AND amount_cents=? AND granted_on=?
                 AND amount_kind IN ('grant_award','approved_grant')""",
            (grant_id, call, nif, amount, day),
        ).fetchone()
        if not exact:
            relation(
                db,
                record_id,
                "historical_grant_candidate",
                grant_id,
                "candidate",
                "published_id_fields_conflict",
            )
            return
    else:
        if data.get("canonical_grant_id") != grant_id or data.get("s65_same_bdns_observations"):
            return
        db.execute("INSERT INTO grant_event VALUES (?)", (grant_id,))
    community = db.execute(
        "SELECT nif FROM s66_community_reference WHERE record_id=?", (record_id,)
    ).fetchone()
    community_nif = community[0] if community else None
    db.execute(
        "INSERT OR IGNORE INTO observation VALUES(?,?,?,?,?,?,?,?,?)",
        (
            "s66_snpsap",
            record_id,
            "grant",
            community_nif,
            source["url"],
            source["retrieved_at"],
            None,
            source["terms"],
            compact(row),
        ),
    )
    db.execute(
        "INSERT OR IGNORE INTO grant_observation VALUES(?,?,?,?,?,?,?,?,?,?)",
        (
            "s66_snpsap",
            record_id,
            "grant",
            grant_id,
            call,
            community_nif,
            amount,
            day,
            "concesion_publicada_snpsap",
            "grant_award",
        ),
    )
    relation(
        db, record_id, "published_bdns_concession", grant_id, "verified", "official_sb_identifier"
    )


def resolve_territorial_relation(db, record_id, row, ndps, postal_candidates) -> None:
    data = row.get("payload") or {}
    if row["kind"] in {"ceee", "inspire_ad"}:
        namespace = "CEEE" if row["kind"] == "ceee" else "INSPIRE_AD"
        keys = data.get("s65_key_ids", []) if namespace == "CEEE" else [data.get("s65_key_id")]
        for historical_key in keys:
            if (
                historical_key
                and db.execute(
                    "SELECT 1 FROM s65_territorial_key WHERE key_id=? AND namespace=? AND source_key=?",
                    (historical_key, namespace, row["key"]),
                ).fetchone()
            ):
                relation(
                    db,
                    record_id,
                    "historical_territorial_identifier",
                    historical_key,
                    "verified",
                    "same_official_identifier",
                )
        return
    rc14 = data.get("rc14_published") or ""
    scope = data.get("ine") or data.get("municipality_ine") or ""
    if re.fullmatch(r"[A-Z0-9]{14}", rc14) and re.fullmatch(r"28[0-9]{3}", scope):
        relation(
            db,
            record_id,
            "published_parcel_reference",
            scope + ":" + rc14,
            "documented",
            "publication_literal",
        )
        corroborated = db.execute(
            "SELECT key_id FROM s65_territorial_key WHERE namespace='RC14' AND scope=? AND source_key=?",
            (scope, rc14),
        ).fetchone()
        if corroborated:
            relation(
                db,
                record_id,
                "historical_territorial_identifier",
                corroborated[0],
                "verified",
                "same_scoped_rc14_code",
            )
    if row.get("municipality") not in {"Madrid", "28079"}:
        return
    ndp = str(data.get("ndp") or "").strip()
    if re.fullmatch(r"[0-9]+", ndp) and ndp in ndps:
        relation(db, record_id, "madrid_cadma_ndp", ndps[ndp], "verified", "exact_published_ndp")
    elif row["kind"] in {"order", "order_ite_mention"}:
        candidate = postal_candidates.get(normalized(row.get("address") or ""))
        if candidate:
            relation(
                db,
                record_id,
                "madrid_cadma_address_candidate",
                candidate,
                "candidate",
                "unique_equal_full_address_literal",
            )


def import_record(
    db, row, sources, builder, matcher, historical_literals, ndps, postal_candidates
) -> None:
    source = sources[row["source"]]
    if not all(str(row.get(field) or "").strip() for field in ("key", "kind", "locator", "status")):
        raise ValueError(f"Incomplete documentary identity: {row.get('source')}")
    record_id = stable_id("s66", row["kind"], row["key"])
    payload = compact(row)
    cursor = db.execute(
        "INSERT OR IGNORE INTO s66_record VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
        (
            record_id,
            row["kind"],
            row["key"],
            row["status"],
            row.get("municipality"),
            row.get("address"),
            checked_date(row.get("date") or ""),
            row.get("case_id"),
            row.get("name"),
            row.get("nif"),
            row.get("role"),
            source["source_id"],
            payload,
        ),
    )
    occurrence = (record_id, source["source_id"], str(row["locator"]))
    existing = db.execute(
        "SELECT payload FROM s66_occurrence WHERE record_id=? AND source_id=? AND locator=?",
        occurrence,
    ).fetchone()
    if existing is not None and existing[0] != payload:
        raise ValueError(f"Conflicting published row: {occurrence}")
    db.execute("INSERT OR IGNORE INTO s66_occurrence VALUES(?,?,?,?)", (*occurrence, payload))
    if not cursor.rowcount:
        if row["kind"] == "grant":
            resolve_bdns(db, record_id, row, source)
        return
    if row["kind"] in {"professional", "contract"}:
        resolve_professional(db, builder, matcher, record_id, row, source)
    resolve_community(db, record_id, row, source, historical_literals)
    if row["kind"] == "grant":
        resolve_bdns(db, record_id, row, source)
        for candidate in (row.get("payload") or {}).get("existing_grant_candidates", []):
            if (
                isinstance(candidate, str)
                and db.execute("SELECT 1 FROM grant_event WHERE id=?", (candidate,)).fetchone()
            ):
                relation(
                    db,
                    record_id,
                    "historical_grant_candidate",
                    candidate,
                    "candidate",
                    "matching_published_fields",
                )
    if row["kind"] == "community_candidate":
        data = row.get("payload") or {}
        literal = data.get("s65_community_key")
        tax = organization_tax(data.get("candidate_h") or "")
        if literal in historical_literals and tax.startswith("H"):
            relation(
                db,
                record_id,
                "historical_community_literal_candidate",
                tax,
                "candidate",
                "same_scoped_street_and_number",
            )
    resolve_territorial_relation(db, record_id, row, ndps, postal_candidates)


def historical_ndps(root: Path) -> tuple[dict[str, str], dict[str, str]]:
    path = root / "data/processed/addresses/session_20_01/addresses.sqlite"
    if not path.exists():
        return {}, {}
    matches = {}
    ambiguous = set()
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        ndps = {}
        for access, original, access_type in db.execute(
            "SELECT access_id,original,access_type FROM addresses WHERE access_id LIKE '28079:ndp:%'"
        ):
            ndps[access.rsplit(":", 1)[1]] = access
            literal = normalized(original or "")
            if access_type == "PORTAL" and literal:
                existing = matches.setdefault(literal, access)
                if existing != access:
                    ambiguous.add(literal)
    return ndps, {
        literal: access for literal, access in matches.items() if literal not in ambiguous
    }


def import_staging(db: sqlite3.Connection, staging: Path, root: Path = ROOT) -> dict[str, int]:
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys=ON")
    db.executescript(SCHEMA)
    batches = [
        (path, path.with_name(path.name.replace("_sources.jsonl", "_records.jsonl")))
        for path in sorted(staging.glob("*_sources.jsonl"))
    ]
    batches = [(sources, records) for sources, records in batches if records.is_file()]
    pending = []
    for manifests, records in batches:
        batch = manifests.name.removesuffix("_sources.jsonl")
        fingerprint = (digest(manifests), digest(records))
        prior = db.execute(
            "SELECT manifests_sha256,records_sha256 FROM s66_batch_checkpoint WHERE batch=?",
            (batch,),
        ).fetchone()
        if prior:
            if tuple(prior) != fingerprint:
                raise ValueError(f"Staging changed after committed import: {batch}")
            continue
        pending.append((batch, manifests, records, fingerprint))
    if pending:
        with db:
            for batch, manifests, _, _ in pending:
                for row in read_rows(manifests):
                    import_source(db, row, batch, root)
        sources = {row["source_id"]: row for row in db.execute("SELECT * FROM s66_source")}
        matcher = full_matcher(db)
        builder = ReviewedBuilder(db)
        literals = baseline_no_nif(db)
        for table, field in (
            ("s65_community_reference", "community_key"),
            ("s66_community_reference", "literal_key"),
        ):
            literals.update(
                row[0]
                for row in db.execute(
                    f"SELECT DISTINCT {field} FROM {table} WHERE {field} IS NOT NULL"
                )
            )
        ndps, postal_candidates = historical_ndps(root)
        for batch, _, records, fingerprint in pending:
            with db:
                before = scalar(db, "SELECT count(*) FROM s66_record")
                input_records = 0
                for input_records, row in enumerate(read_rows(records), 1):
                    import_record(
                        db, row, sources, builder, matcher, literals, ndps, postal_candidates
                    )
                net = scalar(db, "SELECT count(*) FROM s66_record") - before
                db.execute(
                    "INSERT INTO s66_batch_checkpoint VALUES(?,?,?,?,?)",
                    (batch, *fingerprint, input_records, net),
                )
            print(
                compact({"batch": batch, "input_records": input_records, "net_records": net}),
                flush=True,
            )
    return {
        table: scalar(db, f"SELECT count(*) FROM {table}")
        for table in (
            "s66_batch_checkpoint",
            "s66_source",
            "s66_record",
            "s66_occurrence",
            "s66_professional_decision",
            "s66_community_reference",
            "s66_relationship",
        )
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", type=Path, default=BASELINE)
    parser.add_argument("--output", type=Path, default=SESSION / "master_session66.sqlite")
    parser.add_argument("--staging", type=Path, default=SESSION / "staging")
    args = parser.parse_args()
    if (
        args.output.resolve() == args.baseline.resolve()
        or args.output.resolve() == BASELINE.resolve()
    ):
        parser.error("The S65 master is read-only")
    if not args.output.exists():
        copy_s63_to_s64(args.baseline, args.output)
    with sqlite3.connect(args.output, timeout=60) as db:
        db.execute("PRAGMA cache_size=-131072")
        print(compact(import_staging(db, args.staging)))


if __name__ == "__main__":
    main()
