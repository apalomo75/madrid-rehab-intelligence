"""Plan and integrate ZIP occurrences with a resumable destination and typed admissions."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import sqlite3
import tempfile
from zipfile import BadZipFile
from collections import Counter
from contextlib import closing
from datetime import UTC, date, datetime
from pathlib import Path
from urllib.parse import urlsplit

from madrid_rehab.session64_master import copy_s63_to_s64
from madrid_rehab.session65_professionals import ReviewedBuilder, name_key, organization_tax
from madrid_rehab.session65_raw import stable_id
from madrid_rehab.session66_master import digest, full_matcher

from .documentary import FAMILIES, Documentary, normalize as normalize_document
from .archive import blob_path
from .readers import read

READERS = {
    "csv",
    "tsv",
    "json",
    "jsonl",
    "geojson",
    "sqlite",
    "sqlite3",
    "db",
    "parquet",
    "xlsx",
    "xml",
    "txt",
}
SCHEMA = """
CREATE TABLE IF NOT EXISTS acq_run(
  run_id TEXT PRIMARY KEY, package_id TEXT NOT NULL, received_at TEXT NOT NULL,
  base TEXT NOT NULL, destination TEXT NOT NULL, store TEXT NOT NULL, result TEXT,
  approvals TEXT NOT NULL, package_name TEXT NOT NULL, package_bytes INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS acq_resource(
  id TEXT PRIMARY KEY, run_id TEXT NOT NULL REFERENCES acq_run, route TEXT NOT NULL,
  sha256 TEXT, format TEXT NOT NULL, metadata TEXT NOT NULL, state TEXT NOT NULL,
  rows INTEGER NOT NULL, error TEXT, seconds REAL NOT NULL, UNIQUE(run_id,route)
);
CREATE TABLE IF NOT EXISTS acq_payload(
  hash TEXT PRIMARY KEY, row TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS acq_occurrence(
  resource_id TEXT NOT NULL REFERENCES acq_resource, dataset TEXT NOT NULL, locator TEXT NOT NULL,
  payload_hash TEXT NOT NULL REFERENCES acq_payload, category TEXT NOT NULL, state TEXT NOT NULL,
  entity_id TEXT REFERENCES commercial_entity, basis TEXT,
  PRIMARY KEY(resource_id,dataset,locator)
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS acq_occ_hash ON acq_occurrence(payload_hash);
"""
CACHE = """
CREATE TABLE IF NOT EXISTS profile (
 sha TEXT, format TEXT, locator TEXT, dataset TEXT, body TEXT, state TEXT,
 PRIMARY KEY (sha,format,dataset,locator)
);
CREATE TABLE IF NOT EXISTS done (
 sha TEXT, format TEXT, error TEXT, PRIMARY KEY(sha,format)
);
"""
ROLE = {"administrator", "administrator_individual", "rehabilitator", "auxiliary"}


def encode(obj):
    def typed(value):
        if isinstance(value, bytes):
            return {"$bytes_hex": value.hex()}
        if isinstance(value, (datetime, date)):
            return {"$date": value.isoformat()}
        return {"$literal": str(value), "$type": type(value).__name__}

    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=typed)


def category(payload):
    if not isinstance(payload, dict):
        return "unknown"
    columns = {str(key).strip().lower() for key in payload}
    rules = (
        ("professionals", {"display_name", "role"}),
        ("professional_evidence", {"entidad", "rol"}),
        ("energy_certificates", {"edif_codreg"}),
        ("portal", {"id_direccion_inspire"}),
        ("parcel_candidate", {"rc14"}),
        ("grant", {"amount_cents", "call_id"}),
        ("grant", {"importe_concedido_eur", "nif_comunidad_publicado"}),
        ("inspection", {"anio_obligacion", "direccion_publicada"}),
        ("contract", {"contract_register"}),
        ("geography", {"geometry", "properties"}),
    )
    return next((kind for kind, fields in rules if fields <= columns), "unknown")


def profile_cache(store):
    db = sqlite3.connect(store / "profiles-v1.sqlite", timeout=60)
    db.executescript(CACHE)
    return db


def profile(db, store, resource):
    sha, fmt = resource["sha256"], resource["format"]
    if resource["state"] != "captured" or fmt not in READERS:
        return None, 0
    lookup = "SELECT error FROM done WHERE sha=? AND format=?"
    done = db.execute(lookup, (sha, fmt)).fetchone()
    if done is None:
        with db:
            db.execute("BEGIN IMMEDIATE")
            done = db.execute(lookup, (sha, fmt)).fetchone()
            if done is None:
                error = None
                try:
                    for dataset, locator, row, state in read(blob_path(store, sha), fmt):
                        db.execute(
                            "INSERT INTO profile VALUES(?,?,?,?,?,?)",
                            (sha, fmt, locator, dataset, encode(row), state),
                        )
                except (
                    OSError,
                    ValueError,
                    TypeError,
                    KeyError,
                    IndexError,
                    SyntaxError,
                    RecursionError,
                    OverflowError,
                    BadZipFile,
                    sqlite3.Error,
                ) as exc:
                    error = f"{type(exc).__name__}: {exc}"
                db.execute("INSERT INTO done VALUES(?,?,?)", (sha, fmt, error))
                done = (error,)
    error = done[0]
    count = db.execute(
        "SELECT count(*) FROM profile WHERE sha=? AND format=? AND state NOT IN ('object_pending','document')",
        (sha, fmt),
    ).fetchone()[0]
    return error, count


def profile_rows(db, resource):
    return db.execute(
        "SELECT dataset,locator,body,state FROM profile WHERE sha=? AND format=? ORDER BY dataset,locator",
        (resource["sha256"], resource["format"]),
    )


def inspect_profiles(manifest, store):
    with closing(profile_cache(store)) as cache:
        for resource in manifest["resources"]:
            error, count = profile(cache, store, resource)
            categories = Counter()
            columns = set()
            totals = Counter()
            sample = []
            for _, _, body, status in profile_rows(cache, resource):
                payload = json.loads(body)
                totals[status] += 1
                if isinstance(payload, dict):
                    columns.update(payload)
                    if len(sample) < 128 and status == "readable":
                        sample.append(payload)
                categories[category(payload)] += 1
            id_fields = {
                name
                for name in columns
                if name.casefold().startswith(("id", "nif", "cif", "rc14", "ndp", "edif_codreg"))
            }
            resource["sample_types"] = {
                field: sorted({type(row[field]).__name__ for row in sample if field in row})
                for field in sorted(columns)
            }
            resource["candidate_keys_in_sample"] = sorted(
                field
                for field in id_fields
                if sample
                and all(row.get(field) not in (None, "") for row in sample)
                and len({encode(row[field]) for row in sample}) == len(sample)
            )
            resource.update(
                rows=count,
                error=error or resource.get("error"),
                columns=sorted(columns),
                categories=dict(categories),
                readability=dict(totals),
            )
    return manifest


def approvals(path):
    if path is None:
        return {}
    entries = json.loads(path.read_bytes())
    if not isinstance(entries, dict):
        raise ValueError("Approved sources must be a mapping keyed by SHA-256")
    for sha, entry in entries.items():
        url = urlsplit(entry["url"])
        if (
            len(sha) != 64
            or any(c not in "0123456789abcdef" for c in sha)
            or url.scheme not in {"https", "http"}
            or not url.hostname
            or not entry["terms"].strip()
            or entry["adapter"] not in {*FAMILIES, "professionals_v1"}
        ):
            raise ValueError(f"Invalid reviewed source: {sha}")
    return entries


def profession(matcher, payload, approved):
    name = payload.get("display_name")
    role = payload.get("role")
    if (
        not isinstance(name, str)
        or len(name_key(name)) < 4
        or not isinstance(role, str)
        or role not in ROLE
    ):
        return None, "identity_review", "nombre_o_rol_insuficiente", None
    record = {
        field: payload[field]
        for field in (
            "display_name",
            "legal_name",
            "website",
            "phone",
            "email",
            "office_address",
            "office_municipality",
            "specialty",
            "register_sheet",
        )
        if isinstance(payload.get(field), str)
    }
    if str(payload.get("identity_review", "")).lower() in {"true", "1", "yes"}:
        return None, "identity_review", "review_flag_from_adapter", record
    raw_tax = payload.get("tax_id")
    record["tax_id"] = organization_tax(raw_tax) if isinstance(raw_tax, str) else ""
    record["source_url"] = approved["url"]
    record["reuse_scope"] = approved["terms"]
    entity, basis, alternatives = matcher.match(record)
    corroborated = any(
        key not in {"name", "legal_name", "website_alias"}
        and entity in matcher.index.get((key, value), set())
        for key, value in matcher.keys(record)
    )
    if alternatives or (entity and not corroborated) or (raw_tax and not record["tax_id"]):
        return (
            None,
            "identity_review",
            basis if not raw_tax or record["tax_id"] else "nif_invalido",
            record,
        )
    if entity:
        return entity, "enriched", basis, record
    return None, "new_identity", basis, record


def decide(matcher, row, row_state, reviewed, kind, existing, body_hash):
    if row_state != "readable":
        return None, row_state, None, None
    if reviewed and reviewed["adapter"] == "professionals_v1" and kind == "professionals":
        return profession(matcher, row, reviewed)
    if reviewed and reviewed["adapter"] in FAMILIES:
        document, state = normalize_document(row, reviewed)
        return None, state, None, document
    if body_hash in existing:
        return None, "duplicate_evidence", "same_payload", None
    return None, "category_pending", "unreviewed_or_unmapped_schema", None


def baseline_hashes(db):
    result = set()
    for table, field in (("s65_observation", "payload_sha256"), ("acq_payload", "hash")):
        if db.execute("SELECT 1 FROM sqlite_schema WHERE name=?", (table,)).fetchone():
            result.update(row[0] for row in db.execute(f"SELECT {field} FROM {table}"))
    return result


def estimate(manifest, store, base, approved):
    totals = Counter()
    seen = set()
    matched_plan = {}
    with (
        closing(sqlite3.connect(base.resolve().as_uri() + "?mode=ro", uri=True)) as db,
        closing(profile_cache(store)) as cache,
    ):
        db.row_factory = sqlite3.Row
        matcher = full_matcher(db)
        seen.update(baseline_hashes(db))
        for resource in manifest["resources"]:
            profile(cache, store, resource)
            for _, _, body, state in profile_rows(cache, resource):
                payload = json.loads(body)
                h = hashlib.sha256(body.encode()).hexdigest()
                review = approved.get(resource["sha256"])
                key = (resource["sha256"], h)
                if review and key in matched_plan:
                    outcome = "duplicate_evidence"
                else:
                    _, outcome, _, _ = decide(
                        matcher, payload, state, review, category(payload), seen, h
                    )
                    if review:
                        matched_plan[key] = outcome
                totals[outcome] += 1
                seen.add(h)
    return {
        "package_id": manifest["package_id"],
        "estimates": dict(totals),
        "resources": len(manifest["resources"]),
        "pending_resources": sum(
            r["state"] != "captured"
            or r["format"] not in READERS | {"zip"}
            or not approved.get(r["sha256"])
            and r["format"] != "zip"
            for r in manifest["resources"]
        ),
    }


def integrate(manifest, store, base, output, approved):
    if base.resolve() == output.resolve() or (output.exists() and os.path.samefile(base, output)):
        raise ValueError("Output must be an independent work database")
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (output.parent / (output.name + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        return integrate_locked(manifest, store, base, output, approved)


def integrate_locked(manifest, store, base, output, approved):
    from time import monotonic

    captured = {r["sha256"] for r in manifest["resources"] if r["state"] == "captured"}
    if any(
        sha not in captured or entry.get("original_sha256", sha) not in captured
        for sha, entry in approved.items()
    ):
        raise ValueError("Reviewed resource or its declared original is absent from the ZIP")
    origin = str(base.resolve())
    if not output.exists():
        with closing(sqlite3.connect(base.resolve().as_uri() + "?mode=ro", uri=True)) as source:
            ensure_integrity(source, full=False)
        with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
            working = Path(tmp) / "copy.sqlite"
            copy_s63_to_s64(base, working)
            with closing(sqlite3.connect(working)) as replica, replica:
                replica.execute("CREATE TABLE IF NOT EXISTS acq_work_origin(base TEXT NOT NULL)")
                replica.execute("DELETE FROM acq_work_origin")
                replica.execute("INSERT INTO acq_work_origin VALUES (?)", (origin,))
            os.link(working, output)
    run_id = stable_id("acquisition-v1", manifest["package_id"], encode(approved))
    with closing(sqlite3.connect(output, timeout=60)) as db, closing(profile_cache(store)) as cache:
        db.row_factory = sqlite3.Row
        if not db.execute(
            "SELECT 1 FROM sqlite_schema WHERE name='acq_work_origin'"
        ).fetchone() or [row[0] for row in db.execute("SELECT base FROM acq_work_origin")] != [
            origin
        ]:
            raise ValueError("Existing output is not a registered work copy of this base")
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA cache_size=-131072")
        db.executescript(SCHEMA)
        previous = db.execute("SELECT * FROM acq_run WHERE run_id=?", (run_id,)).fetchone()
        if previous and previous["result"]:
            return json.loads(previous["result"]) | {"replay_new_rows": 0}
        if previous and previous["store"] != str(store.resolve()):
            raise ValueError("Resume requires the original content store")
        with db:
            db.execute(
                "INSERT OR IGNORE INTO acq_run VALUES(?,?,?,?,?,?,NULL,?,?,?)",
                (
                    run_id,
                    manifest["package_id"],
                    datetime.now(UTC).isoformat(),
                    str(base.resolve()),
                    str(output.resolve()),
                    str(store.resolve()),
                    encode(approved),
                    manifest["name"],
                    manifest["bytes"],
                ),
            )
        matcher = full_matcher(db)
        builder = ReviewedBuilder(db)
        documentary = Documentary(db)
        if any(source["adapter"] in FAMILIES for source in approved.values()):
            documentary.start()
        existing = baseline_hashes(db)
        for resource in manifest["resources"]:
            started = monotonic()
            route = encode(resource["route"])
            rid = stable_id(run_id, route)
            if db.execute("SELECT 1 FROM acq_resource WHERE id=?", (rid,)).fetchone():
                continue
            error, count = profile(cache, store, resource)
            review = approved.get(resource["sha256"])
            outcome = (
                "partial_read"
                if error
                else resource["state"]
                if resource["state"] != "captured"
                else "container"
                if resource["format"] == "zip"
                else "typed"
                if review
                else "pending_review"
            )
            with db:
                db.execute(
                    "INSERT INTO acq_resource VALUES(?,?,?,?,?,?,?,?,?,?)",
                    (
                        rid,
                        run_id,
                        route,
                        resource["sha256"],
                        resource["format"],
                        encode(review or {}),
                        outcome,
                        count,
                        error or resource.get("error"),
                        0,
                    ),
                )
                for dataset, locator, body, state in profile_rows(cache, resource):
                    payload = json.loads(body)
                    h = hashlib.sha256(body.encode()).hexdigest()
                    kind = category(payload)
                    entity, decision, basis, record = decide(
                        matcher, payload, state, review, kind, existing, h
                    )
                    if review and record and decision == "documentary_integrated":
                        kind = record["kind"]
                        decision, basis = documentary.add(
                            record, review, resource, dataset, locator
                        )
                    if review and record and decision in {"new_identity", "enriched"}:
                        source_key = stable_id(review["url"], h)
                        old = db.execute(
                            """SELECT entity_id FROM commercial_entity_source
                            WHERE source_table='acquisition' AND source_record_id=?""",
                            (source_key,),
                        ).fetchone()
                        if old:
                            entity, decision, basis = (
                                old[0],
                                "duplicate_evidence",
                                "same_reviewed_source_payload",
                            )
                        else:
                            entity = builder.add(
                                "acquisition",
                                source_key,
                                record,
                                forced_type=payload["role"],
                                level="C",
                                forced_entity_id=entity,
                            )
                            matcher.add(entity, record)
                    db.execute("INSERT OR IGNORE INTO acq_payload VALUES(?,?)", (h, body))
                    db.execute(
                        "INSERT INTO acq_occurrence VALUES(?,?,?,?,?,?,?,?)",
                        (rid, dataset, locator, h, kind, decision, entity, basis),
                    )
                    existing.add(h)
                if (
                    outcome == "typed"
                    and db.execute(
                        """SELECT 1 FROM acq_occurrence WHERE resource_id=?
                    AND state NOT IN ('new_identity','enriched','duplicate_evidence','documentary_integrated','documentary_enriched') LIMIT 1""",
                        (rid,),
                    ).fetchone()
                ):
                    outcome = "partial_review"
                if outcome == "typed" and not count:
                    outcome = "pending_review"
                db.execute(
                    "UPDATE acq_resource SET state=?,seconds=? WHERE id=?",
                    (outcome, monotonic() - started, rid),
                )
        ensure_integrity(db)
        result = report_run(db, run_id, finished=True)
        with db:
            db.execute("UPDATE acq_run SET result=? WHERE run_id=?", (encode(result), run_id))
        return result


def report_run(db, run_id, finished=None):
    run = db.execute("SELECT * FROM acq_run WHERE run_id=?", (run_id,)).fetchone()
    resources = [
        dict(row)
        for row in db.execute(
            "SELECT route,sha256,format,state,rows,error,seconds FROM acq_resource WHERE run_id=? ORDER BY route",
            (run_id,),
        )
    ]
    states = dict(
        db.execute(
            """SELECT o.state,count(*) FROM acq_occurrence o JOIN acq_resource r ON r.id=o.resource_id
         WHERE r.run_id=? GROUP BY o.state""",
            (run_id,),
        )
    )
    by_category = [
        dict(row)
        for row in db.execute(
            """SELECT category,o.state,count(*) AS records
         FROM acq_occurrence o JOIN acq_resource r ON r.id=o.resource_id
         WHERE r.run_id=? GROUP BY category,o.state ORDER BY category,o.state""",
            (run_id,),
        )
    ]
    impact = [
        dict(row)
        for row in db.execute(
            """
            SELECT e.entity_type AS role, o.state, count(*) AS occurrences,
                   count(DISTINCT o.entity_id) AS identities
            FROM acq_occurrence o JOIN acq_resource r ON r.id=o.resource_id
            JOIN commercial_entity e ON e.entity_id=o.entity_id
            WHERE r.run_id=? AND o.state IN ('new_identity','enriched')
            GROUP BY e.entity_type,o.state ORDER BY e.entity_type,o.state
        """,
            (run_id,),
        )
    ]
    if finished is None:
        finished = run["result"] is not None
    pending = sum(row["state"] not in {"typed", "container"} for row in resources)
    return {
        "run_id": run_id,
        "package_id": run["package_id"],
        "package_name": run["package_name"],
        "status": ("partial" if pending else "complete") if finished else "interrupted",
        "pending_resources": pending,
        "package_bytes": run["package_bytes"],
        "received_at": run["received_at"],
        "base": run["base"],
        "destination": run["destination"],
        "resource_count": len(resources),
        "represented_rows": sum(row["rows"] for row in resources),
        "identity_impact": impact,
        "resources": resources,
        "states": states,
        "categories": by_category,
    }


def ensure_integrity(db, full=True):
    pragma = "integrity_check" if full else "quick_check"
    if [row[0] for row in db.execute(f"PRAGMA {pragma}")] != ["ok"] or db.execute(
        "PRAGMA foreign_key_check"
    ).fetchone():
        raise ValueError("Destination integrity failed")


def verify(db):
    ensure_integrity(db)
    mismatch = db.execute("""SELECT count(*) FROM acq_resource r WHERE r.rows<>(
        SELECT count(*) FROM acq_occurrence o WHERE r.id=o.resource_id AND state NOT IN ('object_pending','document')
    )""").fetchone()[0]
    if mismatch:
        raise ValueError(f"Unbalanced resources: {mismatch}")
    for checksum, body in db.execute("SELECT hash,row FROM acq_payload"):
        if hashlib.sha256(body.encode()).hexdigest() != checksum:
            raise ValueError(f"Payload hash mismatch: {checksum}")
    known = {}
    for (
        store,
        sha,
    ) in db.execute("""SELECT DISTINCT a.store,r.sha256 FROM acq_resource r JOIN acq_run a USING(run_id)
        WHERE r.sha256 IS NOT NULL UNION SELECT store,package_id FROM acq_run"""):
        path = blob_path(Path(store), sha)
        if digest(path) != sha:
            raise ValueError(f"Unverified blob: {sha}")
        known[(store, sha)] = True
    unfinished = db.execute("SELECT count(*) FROM acq_run WHERE result IS NULL").fetchone()[0]
    if unfinished:
        raise ValueError(f"Unfinished runs: {unfinished}")
    return {
        "integrity": "ok",
        "foreign_key_violations": 0,
        "verified_blobs": len(known),
        "unbalanced_resources": 0,
    }
