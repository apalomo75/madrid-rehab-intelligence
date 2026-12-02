"""Bounded S49 BDNS acquisition and additive private-master consolidation."""

import argparse
import fcntl
import hashlib
import json
import os
import shutil
import sqlite3
import tempfile
from difflib import SequenceMatcher
from pathlib import Path
from urllib.parse import urlsplit

from . import bdns, session46_communities as s46
from . import session47_bdns as s47_bdns
from . import session47_master as s47_master
from . import session48_admins as s48_admins
from . import territorial_pilot as pilot

ROOT = Path("data/private/session_49")
BDNS_ROOT = ROOT / "bdns"
SOURCE_DB = Path("data/private/session_48/master_03.sqlite")
OUTPUT_DB = ROOT / "master_01.sqlite"
REPORT = Path("reports/session_49/quality_01.json")
OFFICIAL = Path("data/private/session_47/official/normalized.json")
CONTRACTORS = ROOT / "rehabilitators.json"
ADMIN_CANDIDATES = ROOT / "sources" / "madrid_open_admin_activity_candidates.json"
CHECKED_ON = "2026-12-01"
MAX_QUERY = 100


def _digest(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def _write_json(path: Path, payload: dict | list) -> None:
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", encoding="utf-8", dir=path.parent, delete=False
    ) as handle:
        temp = Path(handle.name)
        try:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
            temp.replace(path)
        finally:
            temp.unlink(missing_ok=True)


def _source_nifs() -> tuple[list[dict], set[str], set[str]]:
    annex = s46.read_json(s46.ROOT / "annex.json")
    official = json.loads(OFFICIAL.read_text(encoding="utf-8"))
    ascensores_nifs = {row["nif"] for row in annex["records"]}
    official_nifs = {
        row["nif"]
        for row in official["communities"]
        if isinstance(row.get("nif"), str)
        and bdns.normalize_nif(row["nif"]) == row["nif"]
        and row["nif"].startswith("H")
    }
    return annex["records"], ascensores_nifs, official_nifs


def _nif_queue(
    ascensores_nifs: set[str],
    official_nifs: set[str],
    attempted: set[str],
    excluded: set[str] = frozenset(),
) -> list[str]:
    """Return verified, unprocessed NIFs with Ascensores cohort first."""
    priority = sorted(ascensores_nifs - attempted - excluded)
    secondary = sorted(official_nifs - ascensores_nifs - attempted - excluded)
    return priority + secondary


def _ensure_checkpoint() -> tuple[list[dict], dict, set[str], set[str]]:
    annex_rows, ascensores_nifs, official_nifs = _source_nifs()
    BDNS_ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    target = BDNS_ROOT / "checkpoint.json"
    if not target.exists():
        shutil.copyfile(s47_bdns.ROOT / "checkpoint.json", target)
        os.chmod(target, 0o600)
    # S47's validator intentionally limits attempts to the Ascensores annex.
    # S49 extends that audited checkpoint to other official H-NIF annexes, so
    # validate its immutable S47 baseline and the broader S49 union here.
    source = s46.read_json(s46.ROOT / "annex.json")
    baseline = s46.read_json(s47_bdns.ROOT / "checkpoint.json")
    progress = json.loads(target.read_text(encoding="utf-8"))
    if {r["nif"] for r in source["records"]} != ascensores_nifs:
        raise ValueError("S49 Ascensores queue differs from the verified S47 source")
    expected_inputs = progress.get("session47_inputs")
    baseline_inputs = baseline.get("session47_inputs")
    if expected_inputs != baseline_inputs:
        raise ValueError("S49 checkpoint has different source hashes from S47")
    baseline_completed = set(baseline["completed"])
    completed = set(progress["completed"])
    attempted = set(progress["attempted_nifs"])
    verified = ascensores_nifs | official_nifs
    if (
        not baseline_completed <= completed <= attempted <= verified
        or progress.get("requests_total", 0) < baseline.get("requests_total", 0)
        or any(progress["completed"].get(key) != row for key, row in baseline["completed"].items())
    ):
        raise ValueError("S49 checkpoint is incompatible with verified sources or S47 baseline")
    return source["records"], progress, ascensores_nifs, official_nifs


def _query_other_nif(
    nif: str, progress: dict, client: bdns.BDNSClient, *, requests_at_start: int
) -> tuple[bool, str | None]:
    """Query one officially verified community NIF and checkpoint its result."""
    if nif in progress["attempted_nifs"]:
        raise ValueError("Refusing to query an already attempted NIF")
    previous_grants = {
        row["id_concesion"] for result in progress["completed"].values() for row in result["grants"]
    }
    seed = [{"nif": nif, "calidad_identificacion": "comunidad_identificada"}]
    results, stats, issues = pilot.capture(client, seed, bdns.utc_now())
    if set(stats) & {"error_red", "http_500", "http_502", "http_504"}:
        client.sleep(4)
        results, stats, issues = pilot.capture(client, seed, bdns.utc_now())
    progress["attempted_nifs"] = list(dict.fromkeys([*progress["attempted_nifs"], nif]))
    progress["session_requests"] = client.requests
    progress["requests_total"] = requests_at_start + client.requests
    result_by_id = {row.id_concesion: row for row in results}
    collision = previous_grants.intersection(result_by_id)
    anomaly = bool(
        collision
        or issues.get("fila_no_utilizable")
        or issues.get("id_repetido")
        or issues.get("ids_en_conflicto")
    )
    stop_codes = {
        "http_401",
        "http_403",
        "http_429",
        "http_503",
        "limite_paginas",
        "paginacion_inconsistente",
    }
    failure_codes = set(stats) & stop_codes
    if stats.get("completadas") and not anomaly:
        progress["completed"][nif] = {
            "grants": [
                pilot.asdict(row) if hasattr(pilot, "asdict") else row.__dict__ for row in results
            ],
            "issues": issues,
        }
        progress["failures"].pop(nif, None)
    else:
        progress["failures"][nif] = {
            **stats,
            **({"collision_ids": sorted(collision)} if collision else {}),
            **({"issues": issues} if anomaly else {}),
        }
    if anomaly or failure_codes or not stats.get("completadas"):
        progress["session49_stop"] = sorted(failure_codes or set(stats) or {"response_anomaly"})
        progress["session49_stop_nif"] = nif
    _write_json(BDNS_ROOT / "checkpoint.json", progress)
    return nif in progress["completed"], (progress.get("session49_stop") or [None])[0]


def query(limit: int) -> dict:
    if not 1 <= limit <= MAX_QUERY:
        raise ValueError(f"Each S49 API batch must be between 1 and {MAX_QUERY} NIFs")
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (BDNS_ROOT / ".capture.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise RuntimeError("Another S49 BDNS batch is in progress") from None
        annex_rows, progress, asc_nifs, official_nifs = _ensure_checkpoint()
        stopped = progress.get("session49_stop", progress.get("session47_stop"))
        if stopped:
            raise RuntimeError(f"Checkpoint is stopped for review: {stopped}")
        start_completed = set(progress["completed"])
        start_attempted = set(progress["attempted_nifs"])
        client = bdns.BDNSClient()
        requests_at_start = progress.get("requests_total", 0)
        remaining = limit
        # Reuse the audited campaign guard and pagination/checkpoint logic for the priority cohort.
        legacy_nifs = {
            row["nif_beneficiario"] for row in (s46.read_json(s46.S40) if s46.S40.exists() else ())
        }
        asc_pending = asc_nifs - set(progress["attempted_nifs"]) - legacy_nifs
        asc_limit = min(remaining, len(asc_pending))
        if asc_limit:
            s47_bdns.query(
                {"records": annex_rows},
                progress,
                client=client,
                root=BDNS_ROOT,
                limit=asc_limit,
                excluded_nifs=legacy_nifs,
            )
            progress = json.loads((BDNS_ROOT / "checkpoint.json").read_text(encoding="utf-8"))
            attempted_delta = len(set(progress["attempted_nifs"]) - start_attempted)
            remaining -= attempted_delta

        # Use other verified community NIFs only after the priority annex is complete.
        if (
            remaining
            and not (asc_nifs - set(progress["attempted_nifs"]) - legacy_nifs)
            and not progress.get("session47_stop")
        ):
            other_queue = _nif_queue(
                asc_nifs, official_nifs, set(progress["attempted_nifs"]), legacy_nifs
            )
            for nif in other_queue[:remaining]:
                success, stop = _query_other_nif(
                    nif, progress, client, requests_at_start=requests_at_start
                )
                remaining -= 1
                progress = json.loads((BDNS_ROOT / "checkpoint.json").read_text(encoding="utf-8"))
                if stop:
                    break

        _write_json(
            BDNS_ROOT / "query_log.json",
            {
                "checked_on": CHECKED_ON,
                "requested_limit": limit,
                "attempts_this_run": len(set(progress["attempted_nifs"]) - start_attempted),
                "completed_this_run": len(set(progress["completed"]) - start_completed),
                "nifs_completed_this_run": sorted(set(progress["completed"]) - start_completed),
                "stop": progress.get("session49_stop", progress.get("session47_stop", [])),
                "stop_nif": progress.get("session49_stop_nif"),
                "total_api_requests": progress.get("requests_total"),
                "session49_api_requests": progress.get("requests_total", 0) - 150,
            },
        )
        _summarize_campaign(annex_rows, progress)
        return {
            "attempts_this_run": len(set(progress["attempted_nifs"]) - start_attempted),
            "completed_this_run": len(set(progress["completed"]) - start_completed),
            "ascensores_pending": len(asc_nifs - set(progress["attempted_nifs"]) - legacy_nifs),
            "other_verified_pending": len(
                official_nifs - asc_nifs - set(progress["attempted_nifs"])
            ),
            "stop": progress.get("session49_stop", progress.get("session47_stop", [])),
            "requests_total": progress.get("requests_total"),
        }


def _summarize_campaign(annex_rows: list[dict], progress: dict) -> dict:
    ledger: list[dict] = []
    summary = s46.summarize(
        annex_rows,
        progress,
        previous=s46.read_json(s46.S40) if s46.S40.exists() else (),
        known_links=s46.read_json(s46.S41) if s46.S41.exists() else (),
        ledger=ledger,
    )
    _write_json(BDNS_ROOT / "links.json", ledger)
    baseline = json.loads((s47_bdns.ROOT / "checkpoint.json").read_text(encoding="utf-8"))
    new_nifs = set(progress["completed"]) - set(baseline["completed"])
    s49_summary = {
        "schema_version": 1,
        "session": 49,
        "checked_on": CHECKED_ON,
        "source": summary["source"],
        "metrics": summary["metrics"],
        "session49": {
            "baseline_completed_s47": len(baseline["completed"]),
            "completed_new_since_s47": len(new_nifs),
            "attempted_new_since_s47": len(
                set(progress["attempted_nifs"]) - set(baseline["attempted_nifs"])
            ),
            "nifs_from_ascensores_left": len(
                set(r["nif"] for r in annex_rows)
                - set(progress["attempted_nifs"])
                - {
                    row["nif_beneficiario"]
                    for row in (s46.read_json(s46.S40) if s46.S40.exists() else ())
                }
            ),
            "official_verified_h_nif_union": len(_source_nifs()[1] | _source_nifs()[2]),
            "total_api_requests": progress.get("requests_total", 0),
            "stop": progress.get("session49_stop", progress.get("session47_stop", [])),
        },
    }
    _write_json(BDNS_ROOT / "summary.json", s49_summary)
    return s49_summary


def _relevance(row: dict) -> tuple[str, str, str]:
    text = " ".join(
        str(row.get(key) or "")
        for key in ("programa", "administracion_concedente", "id_convocatoria")
    ).casefold()
    residential_terms = (
        "rehabilit",
        "ascensor",
        "accesibilidad",
        "vivienda",
        "edificio residencial",
        "eficiencia energ",
    )
    if any(term in text for term in residential_terms):
        relevance = "residential_rehabilitation_relevant"
        rationale = "The official call/program text names housing, residential rehabilitation, lifts, accessibility or building efficiency."
    else:
        relevance = "not_classified_as_residential_rehabilitation"
        rationale = "No explicit residential-rehabilitation keyword was found in the returned call/program/admin text."
    if row.get("fecha_concesion", "") >= "2027-01-01":
        horizon = "award_date_2027_or_later"
    else:
        horizon = "historical_award_before_2027"
    return relevance, rationale, horizon


def _import_contractors(
    db: sqlite3.Connection, payload: dict, valid_municipalities: set[str]
) -> dict:
    if payload.get("schema_version") != 1 or payload.get("visibility") != "private":
        raise ValueError("Unsupported private rehabilitator input")
    existing = db.execute(
        "SELECT id, name, website FROM professional WHERE role='contractor'"
    ).fetchall()
    old_hosts = {
        urlsplit(row[2]).hostname.casefold().removeprefix("www."): row[0]
        for row in existing
        if row[2]
    }
    norm = s48_admins._norm
    new = []
    weak = []
    for row in payload["professionals"]:
        if urlsplit(row["website"]).scheme != "https" or not urlsplit(row["website"]).hostname:
            raise ValueError("Rehabilitator website must use HTTPS")
        host = urlsplit(row["website"]).hostname.casefold().removeprefix("www.")
        if host in old_hosts:
            raise ValueError(f"Rehabilitator strong duplicate by domain: {row['id']}")
        if db.execute("SELECT 1 FROM professional WHERE id=?", (row["id"],)).fetchone():
            raise ValueError("Rehabilitator stable ID already exists")
        matches = [
            (old_id, old_name)
            for old_id, old_name, _ in existing
            if SequenceMatcher(None, norm(row["name"]), norm(old_name)).ratio() >= 0.78
        ]
        weak.extend(
            {
                "new_id": row["id"],
                "existing_id": match_id,
                "existing_name": match_name,
                "basis": "normalized_name_candidate",
            }
            for match_id, match_name in matches
        )
        links = []
        if row.get("municipality_code"):
            if row["municipality_code"] not in valid_municipalities:
                raise ValueError("Rehabilitator office uses an unverified municipality code")
            links.append(("office", f"municipality:{row['municipality_code']}", "documented"))
        for claim in row.get("territory_claims", []):
            if claim["scope"] == "region" and claim.get("territory_code") == "28":
                links.append(("declared_service", "region:28", "self_reported"))
        services_json = json.dumps(row["services"], ensure_ascii=False)
        db.execute(
            "INSERT INTO professional VALUES (?, 'contractor', ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                row["id"],
                row["name"],
                row.get("legal_name"),
                row.get("tax_id"),
                row.get("address"),
                row.get("postal_code"),
                row.get("phone"),
                row.get("email"),
                row["website"],
                services_json,
            ),
        )
        origin = ("s49_anerr_first_party", row["id"], "professional")
        db.execute(
            "INSERT INTO observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                *origin,
                row["id"],
                row["website"],
                payload["checked_on"],
                None,
                "private",
                json.dumps(row, ensure_ascii=False),
            ),
        )
        for kind, area, quality in links:
            db.execute(
                "INSERT OR IGNORE INTO relation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    f"professional_territory:{kind}",
                    row["id"],
                    area,
                    quality,
                    *origin,
                    row["website"],
                    payload["checked_on"],
                    None,
                ),
            )
        for project in row.get("projects", []):
            db.execute(
                "INSERT OR IGNORE INTO project VALUES (?, ?)",
                (project["project_id"], project["label"]),
            )
            project_origin = (
                "s49_anerr_first_party",
                f"{row['id']}:project:{project['project_id']}",
                "professional_link",
            )
            evidence = {
                "kind": "completed_work",
                "note": project["label"],
                "territory": project["municipality_code"],
                "quality": project["quality"],
            }
            db.execute(
                "INSERT INTO observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    *project_origin,
                    row["id"],
                    project["source_url"],
                    payload["checked_on"],
                    None,
                    "private",
                    json.dumps(evidence, ensure_ascii=False),
                ),
            )
            for kind, subject, target in (
                (
                    "professional_territory:completed_work",
                    row["id"],
                    f"municipality:{project['municipality_code']}",
                ),
                ("contractor_project:completed_work", row["id"], project["project_id"]),
                (
                    "project_territory",
                    project["project_id"],
                    f"municipality:{project['municipality_code']}",
                ),
            ):
                db.execute(
                    "INSERT OR IGNORE INTO relation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        kind,
                        subject,
                        target,
                        "first_party_self_reported",
                        *project_origin,
                        project["source_url"],
                        payload["checked_on"],
                        None,
                    ),
                )
        new.append(row["id"])
    return {
        "new_unique": len(new),
        "new_ids": new,
        "weak_name_candidates": len(weak),
        "_candidates": weak,
        "with_website": len(new),
        "with_phone": sum(bool(row.get("phone")) for row in payload["professionals"]),
        "with_email": sum(bool(row.get("email")) for row in payload["professionals"]),
    }


def _import_admin_candidates(db: sqlite3.Connection, payload: dict) -> dict:
    """Keep open-data establishment matches as review candidates, never verified admins."""
    if (
        payload.get("schema_version") != 1
        or payload.get("resource_id") != "200085-5-censo-locales"
        or payload.get("license") != "CC BY 4.0"
    ):
        raise ValueError("Unsupported Madrid open-data candidate source")
    grouped: dict[str, list[dict]] = {}
    raw_count = 0
    for query in payload["queries"]:
        if query["total"] != len(query["records"]):
            raise ValueError("Candidate-source query is incomplete")
        for row in query["records"]:
            raw_count += 1
            local_id = str(row.get("id_local") or "")
            if not local_id.isdigit():
                raise ValueError("Candidate row lacks a stable Madrid local ID")
            grouped.setdefault(local_id, []).append(row)

    def explicit_admin_label(value: str) -> bool:
        label = value.upper()
        return ("ADMINISTR" in label and "FINCA" in label) or (
            "GESTION" in label and ("FINCA" in label or "COMUNIDAD" in label)
        )

    candidates = []
    for local_id, rows in sorted(grouped.items()):
        open_rows = [row for row in rows if str(row.get("id_situacion_local")) == "1"]
        labels = sorted(
            {str(row.get("rotulo") or "").strip() for row in open_rows if row.get("rotulo")}
        )
        if not open_rows or not any(explicit_admin_label(label) for label in labels):
            continue
        row = open_rows[0]
        address = (
            " ".join(
                part
                for part in (
                    str(row.get("clase_vial_acceso") or "").strip(),
                    str(row.get("desc_vial_acceso") or "").strip(),
                    str(row.get("num_acceso") or "").strip(),
                    str(row.get("cal_acceso") or "").strip(),
                )
                if part
            )
            or None
        )
        activities = sorted(
            {
                str(item.get("desc_epigrafe") or "").strip()
                for item in open_rows
                if item.get("desc_epigrafe")
            }
        )
        source_url = next(
            query["url"]
            for query in payload["queries"]
            if any(str(item.get("id_local")) == local_id for item in query["records"])
        )
        candidate = {
            "candidate_id": f"madrid_local:{local_id}",
            "local_id": local_id,
            "name": labels[0],
            "address": address,
            "district_id": str(row.get("id_distrito_local") or ""),
            "district_name": str(row.get("desc_distrito_local") or ""),
            "neighborhood_id": str(row.get("id_barrio_local") or ""),
            "neighborhood_name": str(row.get("desc_barrio_local") or ""),
            "activities": activities,
            "status": "open_local_candidate_not_verified",
            "source_url": source_url,
            "checked_on": payload["checked_on"],
            "source_updated_on": next(
                (str(item.get("fx_carga")) for item in open_rows if item.get("fx_carga")), None
            ),
            "source_record_count": len(rows),
        }
        candidates.append(candidate)

    db.execute(
        """CREATE TABLE session49_admin_candidate(
          candidate_id TEXT PRIMARY KEY,
          source_local_id TEXT NOT NULL UNIQUE,
          signboard_name TEXT NOT NULL,
          address TEXT,
          district_id TEXT NOT NULL,
          district_name TEXT NOT NULL,
          neighborhood_id TEXT NOT NULL,
          neighborhood_name TEXT NOT NULL,
          activities_json TEXT NOT NULL,
          status TEXT NOT NULL,
          source_url TEXT NOT NULL,
          checked_on TEXT NOT NULL,
          source_updated_on TEXT,
          evidence_json TEXT NOT NULL
        )"""
    )
    existing_admins = db.execute(
        "SELECT id, name FROM professional WHERE role='administrator'"
    ).fetchall()
    weak = []
    norm = s48_admins._norm
    for row in candidates:
        evidence = json.dumps(row, ensure_ascii=False)
        origin = ("madrid_open_admin_activity", row["local_id"], "administrator_candidate")
        db.execute(
            "INSERT INTO session49_admin_candidate VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?) ",
            (
                row["candidate_id"],
                row["local_id"],
                row["name"],
                row["address"],
                row["district_id"],
                row["district_name"],
                row["neighborhood_id"],
                row["neighborhood_name"],
                json.dumps(row["activities"], ensure_ascii=False),
                row["status"],
                row["source_url"],
                row["checked_on"],
                row["source_updated_on"],
                evidence,
            ),
        )
        db.execute(
            "INSERT INTO observation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                *origin,
                row["candidate_id"],
                row["source_url"],
                row["checked_on"],
                row["source_updated_on"],
                "CC BY 4.0",
                evidence,
            ),
        )
        db.execute(
            "INSERT INTO relation VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                "candidate_office_municipality",
                row["candidate_id"],
                "municipality:28079",
                "official_open_local_candidate",
                *origin,
                row["source_url"],
                row["checked_on"],
                None,
            ),
        )
        matches = [
            (admin_id, admin_name)
            for admin_id, admin_name in existing_admins
            if _name_match_candidate(norm(row["name"]), norm(admin_name))
        ]
        weak.extend((row["candidate_id"], admin_id) for admin_id, _ in matches)
    return {
        "raw_activity_rows": raw_count,
        "unique_local_ids_in_query_results": len(grouped),
        "active_admin_label_candidates": len(candidates),
        "candidate_rows_integrated": len(candidates),
        "confirmed_administrators_added": 0,
        "municipalities": 1 if candidates else 0,
        "districts": len({row["district_id"] for row in candidates}),
        "neighborhoods": len({row["neighborhood_id"] for row in candidates}),
        "with_phone": 0,
        "with_email": 0,
        "with_website": 0,
        "weak_name_candidates": len(weak),
        "_weak_candidates": weak,
    }


def _name_match_candidate(left: str, right: str) -> bool:
    left_tokens, right_tokens = set(left.split()), set(right.split())
    union = left_tokens | right_tokens
    overlap = len(left_tokens & right_tokens) / len(union) if union else 0
    return SequenceMatcher(None, left, right).ratio() >= 0.9 and overlap >= 0.5


def build(output: Path = OUTPUT_DB, report: Path = REPORT) -> dict:
    if output.exists() or report.exists():
        raise FileExistsError("S49 outputs are immutable; choose new output/report paths")
    if not (BDNS_ROOT / "checkpoint.json").exists():
        raise FileNotFoundError("Run or initialize the S49 BDNS checkpoint first")
    output.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    report.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    progress = json.loads((BDNS_ROOT / "checkpoint.json").read_text(encoding="utf-8"))
    annex_rows, asc_nifs, official_nifs = _source_nifs()
    _summarize_campaign(annex_rows, progress)
    grants, repeats, conflicts = s46.unique_grants(progress)
    if repeats or conflicts:
        raise ValueError("BDNS checkpoint contains duplicate or conflicting concession IDs")
    baseline_checkpoint = json.loads(
        (s47_bdns.ROOT / "checkpoint.json").read_text(encoding="utf-8")
    )
    base = sqlite3.connect(f"file:{SOURCE_DB.resolve()}?mode=ro", uri=True)
    temp = tempfile.NamedTemporaryFile(dir=output.parent, suffix=".sqlite", delete=False)
    temp_path = Path(temp.name)
    temp.close()
    dest = sqlite3.connect(temp_path)
    try:
        base.backup(dest)
        base.close()
        dest.execute("PRAGMA foreign_keys=ON")
        dest.executescript("""
            CREATE TABLE session49_bdns_assessment(
              grant_id TEXT PRIMARY KEY,
              relevance TEXT NOT NULL,
              rationale TEXT NOT NULL,
              temporal_status TEXT NOT NULL,
              checked_on TEXT NOT NULL,
              source_url TEXT NOT NULL
            );
            CREATE TABLE session49_duplicate_candidate(
              candidate_id TEXT PRIMARY KEY,
              entity_type TEXT NOT NULL,
              new_id TEXT NOT NULL,
              existing_id TEXT NOT NULL,
              basis TEXT NOT NULL,
              status TEXT NOT NULL
            );
        """)
        initial_events = dest.execute("SELECT count(*) FROM grant_event").fetchone()[0]
        initial_communities = dest.execute("SELECT count(*) FROM community").fetchone()[0]
        initial_bdns_ids = {
            row[0].removeprefix("bdns:")
            for row in dest.execute("SELECT id FROM grant_event WHERE id LIKE 'bdns:%'")
        }
        geography = s47_master._geography()
        master = s47_master.Master(dest, geography)
        new_grants = [row for row in grants if row["id_concesion"] not in initial_bdns_ids]
        official_rows = {row["expediente"]: row for row in annex_rows}
        ledger_rows = s46.read_json(BDNS_ROOT / "links.json")
        ledger_by_grant = {row["id_concesion"]: row for row in ledger_rows}
        crosswalks = 0
        new_addresses = 0
        new_parcels = 0
        for row in new_grants:
            sid = str(row["id_concesion"])
            s47_master._store_bdns(master, row, "bdns_s49")
            relevance, rationale, temporal = _relevance(row)
            dest.execute(
                "INSERT INTO session49_bdns_assessment VALUES (?, ?, ?, ?, ?, ?)",
                (
                    f"bdns:{sid}",
                    relevance,
                    rationale,
                    temporal,
                    row["fecha_extraccion"],
                    s47_master.BDNS_URL,
                ),
            )
            link = ledger_by_grant.get(sid)
            if link:
                annex_row = official_rows.get(link["expediente"])
                if not annex_row or annex_row["nif"] != row["nif_beneficiario"]:
                    raise ValueError(
                        "Official Ascensores crosswalk points to a different beneficiary"
                    )
                old_event = f"cam_ascensores_2023:{link['expediente']}"
                exact = dest.execute(
                    "SELECT nif, call_id, amount_cents, granted_on FROM grant_observation "
                    "WHERE source='cam_ascensores_2023' AND source_id=?",
                    (link["expediente"],),
                ).fetchone()
                if exact != (
                    row["nif_beneficiario"],
                    str(row["id_convocatoria"]),
                    row["importe"],
                    row["fecha_concesion"],
                ):
                    raise ValueError("Crosswalk no longer matches NIF/call/amount/date")
                # Canonicalize the already-counted official annex event to its exact BDNS ID.
                dest.execute(
                    "UPDATE grant_observation SET grant_id=? WHERE grant_id=?",
                    (f"bdns:{sid}", old_event),
                )
                dest.execute(
                    "UPDATE relation SET to_id=? WHERE type='community_grant' AND to_id=?",
                    (f"bdns:{sid}", old_event),
                )
                dest.execute(
                    "UPDATE relation SET from_id=? WHERE type='grant_property' AND from_id=?",
                    (f"bdns:{sid}", old_event),
                )
                dest.execute(
                    "UPDATE observation SET entity_id=? WHERE entity_id=?",
                    (f"bdns:{sid}", old_event),
                )
                dest.execute(
                    "DELETE FROM grant_event WHERE id=? AND NOT EXISTS (SELECT 1 FROM grant_observation WHERE grant_id=?)",
                    (old_event, old_event),
                )
                crosswalks += 1
                new_addresses += bool(link.get("direccion_actuacion"))
                new_parcels += bool(link.get("referencia_catastral"))
        contractors = json.loads(CONTRACTORS.read_text(encoding="utf-8"))
        valid_municipalities = {
            key.split(":", 1)[1] for key in geography if key.startswith("municipality:")
        }
        contractor_metrics = _import_contractors(dest, contractors, valid_municipalities)
        for candidate_index, candidate in enumerate(
            contractor_metrics.pop("_candidates", []), start=1
        ):
            dest.execute(
                "INSERT INTO session49_duplicate_candidate VALUES (?, ?, ?, ?, ?, ?)",
                (
                    f"contractor-name:{candidate_index}",
                    "contractor",
                    candidate["new_id"],
                    candidate["existing_id"],
                    candidate["basis"],
                    "pending_review",
                ),
            )
        admin_candidates = json.loads(ADMIN_CANDIDATES.read_text(encoding="utf-8"))
        admin_candidate_metrics = _import_admin_candidates(dest, admin_candidates)
        for index, (candidate_id, existing_id) in enumerate(
            admin_candidate_metrics.pop("_weak_candidates"), start=1
        ):
            dest.execute(
                "INSERT INTO session49_duplicate_candidate VALUES (?, ?, ?, ?, ?, ?)",
                (
                    f"admin-candidate-name:{index}",
                    "administrator_candidate",
                    candidate_id,
                    existing_id,
                    "normalized_name_candidate",
                    "pending_review",
                ),
            )
        source_xlsx = ROOT / "sources" / "Asociaciones_tabla_v1.xlsx"
        input_paths = [
            ("session48_master", SOURCE_DB),
            ("session49_bdns_checkpoint", BDNS_ROOT / "checkpoint.json"),
            ("session49_bdns_summary", BDNS_ROOT / "summary.json"),
            ("session49_rehabilitators", CONTRACTORS),
            ("session49_admin_candidates", ADMIN_CANDIDATES),
        ]
        if source_xlsx.exists():
            input_paths.append(("facilita_madrid_roster", source_xlsx))
        for name, path in input_paths:
            dest.execute(
                "INSERT OR REPLACE INTO input_file VALUES (?, ?)", (str(path), _digest(path))
            )
        db_events = dest.execute("SELECT count(*) FROM grant_event").fetchone()[0]
        db_nifs = dest.execute("SELECT count(*) FROM community").fetchone()[0]
        verified_nifs = asc_nifs | official_nifs
        new_completed = set(progress["completed"]) - set(baseline_checkpoint["completed"])
        current_ids = {
            row[0].removeprefix("bdns:")
            for row in dest.execute("SELECT id FROM grant_event WHERE id LIKE 'bdns:%'")
        }
        linked_addresses = {
            row[0]
            for row in dest.execute(
                "SELECT DISTINCT from_id FROM relation WHERE type='grant_property' AND from_id LIKE 'bdns:%' AND to_id LIKE 'address:%'"
            )
        }
        linked_parcels = {
            row[0]
            for row in dest.execute(
                "SELECT DISTINCT from_id FROM relation WHERE type='grant_property' AND from_id LIKE 'bdns:%' AND to_id LIKE 'parcel:%'"
            )
        }
        metrics = {
            "schema_version": 1,
            "session": 49,
            "checked_on": CHECKED_ON,
            "source_master": {
                "path": str(SOURCE_DB),
                "sha256": _digest(SOURCE_DB),
                "admins": 62,
                "rehabilitators_before": 39,
                "community_rows": 1605,
                "canonical_events_before": initial_events,
                "bdns_ids_before": len(initial_bdns_ids),
            },
            "administrators": {
                "before": 62,
                "after": dest.execute(
                    "SELECT count(*) FROM professional WHERE role='administrator'"
                ).fetchone()[0],
                "new": 0,
                **admin_candidate_metrics,
            },
            "rehabilitators": {
                "before": 39,
                "after": dest.execute(
                    "SELECT count(*) FROM professional WHERE role='contractor'"
                ).fetchone()[0],
                **contractor_metrics,
            },
            "communities": {
                "rows_after": db_nifs,
                "officially_verified_nif_union": len(verified_nifs),
                "new_community_entities": db_nifs - initial_communities,
                "s48_reported_distinct_queries": 149,
                "checkpoint_completed_before_s49": len(baseline_checkpoint["completed"]),
                "nifs_attempted_this_session": len(
                    set(progress["attempted_nifs"]) - set(baseline_checkpoint["attempted_nifs"])
                ),
                "nifs_completed_this_session": len(new_completed),
                "new_nifs_with_awards": sum(
                    bool(progress["completed"][nif]["grants"]) for nif in new_completed
                ),
                "new_nifs_without_awards": sum(
                    not progress["completed"][nif]["grants"] for nif in new_completed
                ),
                "nifs_completed_accumulated_from_checkpoint": len(
                    set(progress["completed"]) & verified_nifs
                ),
                "ascensores_pending": len(
                    asc_nifs
                    - set(progress["attempted_nifs"])
                    - {
                        row["nif_beneficiario"]
                        for row in (s46.read_json(s46.S40) if s46.S40.exists() else ())
                    }
                ),
                "other_verified_pending": len(
                    official_nifs - asc_nifs - set(progress["attempted_nifs"])
                ),
                "unverified_h_entities_in_master": db_nifs - len(verified_nifs),
            },
            "bdns": {
                "concessions_unique_before": len(initial_bdns_ids),
                "new_unique_concessions": len(new_grants),
                "concessions_unique_after": len(current_ids),
                "new_call_ids": len({row["id_convocatoria"] for row in new_grants}),
                "new_community_grant_relations": dest.execute(
                    "SELECT count(*) FROM relation WHERE type='community_grant' AND source='bdns_s49'"
                ).fetchone()[0],
                "exact_ascensores_crosswalks_new": crosswalks,
                "canonical_events_before": initial_events,
                "canonical_events_after": db_events,
                "canonical_events_net_new": db_events - initial_events,
                "grant_source_observations_after": dest.execute(
                    "SELECT count(*) FROM grant_observation"
                ).fetchone()[0],
                "grant_source_observations_by_source": dict(
                    dest.execute(
                        "SELECT source, count(*) FROM grant_observation GROUP BY source ORDER BY source"
                    )
                ),
                "new_address_links": new_addresses,
                "new_parcel_links": new_parcels,
                "all_bdns_ids_with_documented_address": len(linked_addresses),
                "all_bdns_ids_with_confirmed_parcel": len(linked_parcels),
                "duplicate_rows": repeats,
                "conflicting_ids": conflicts,
                "relevance": dict(
                    dest.execute(
                        "SELECT relevance, count(*) FROM session49_bdns_assessment GROUP BY relevance"
                    )
                ),
                "temporal_status": dict(
                    dest.execute(
                        "SELECT temporal_status, count(*) FROM session49_bdns_assessment GROUP BY temporal_status"
                    )
                ),
                "addresses_from_exact_ascensores_crosswalk_only": True,
            },
            "sources": {
                "facilita_madrid_excel": {
                    "raw_rows": 82,
                    "organizations_in_rows": 77,
                    "direct_contractor_companies_added": 0,
                    "reason": "Roster is headed for rehabilitation of public buildings and contains associations, colleges and facilitating organizations rather than a reusable list of residential contractors.",
                },
                "anerr_associated_companies": {
                    "directory_url": "https://www.anerr.es/empresas-asociadas/",
                    "entries_reviewed": 23,
                    "new_first_party_verified_contractors": contractor_metrics["new_unique"],
                    "records_integrated": contractor_metrics["new_unique"],
                    "private_source_downloads": 0,
                },
                "madrid_open_admin_activity": {
                    "source_url": "https://datos.madrid.es/dataset/200085-0-censo-locales/resource/200085-1-censo-locales",
                    "api_url": "https://datos.madrid.es/api/3/action/datastore_search",
                    "activity_resource_id": "200085-5-censo-locales",
                    "license": "CC BY 4.0",
                    "dataset_activity_rows": 225975,
                    "dataset_local_rows": 407686,
                    "query_terms": [
                        "ADMINISTRACION DE FINCAS",
                        "ADMINISTRADOR DE FINCAS",
                        "GESTION DE FINCAS",
                        "GESTION DE COMUNIDADES",
                    ],
                    **admin_candidate_metrics,
                    "limitations": "One-municipality establishment census; signboard/activity text is only a candidate signal, not proof of a professional administrator, company identity, current service, or client community. No contact fields are supplied.",
                },
                "madrid_public_contracts": {
                    "csv_export_available": True,
                    "downloaded_or_integrated": 0,
                    "reason": "No filtered CSV export acquired this session; general public-building awards do not establish residential community rehabilitation.",
                },
            },
            "territorial_coverage": {
                "municipality_catalogue": 179,
                "administrator_municipalities_office": 26,
                "administrator_municipalities_declared_service": 31,
                "contractor_municipalities_office": len(
                    {
                        r[0]
                        for r in dest.execute(
                            "SELECT DISTINCT to_id FROM relation WHERE type='professional_territory:office' AND from_id IN (SELECT id FROM professional WHERE role='contractor') AND to_id LIKE 'municipality:%'"
                        )
                    }
                ),
                "contractor_municipalities_service_specific": len(
                    {
                        r[0]
                        for r in dest.execute(
                            "SELECT DISTINCT to_id FROM relation WHERE type='professional_territory:declared_service' AND from_id IN (SELECT id FROM professional WHERE role='contractor') AND to_id LIKE 'municipality:%'"
                        )
                    }
                ),
                "new_offices_madrid": sum(
                    bool(row.get("municipality_code")) for row in contractors["professionals"]
                ),
            },
            "deduplication": {
                "confirmed_company_duplicates": 0,
                "weak_name_candidates": contractor_metrics["weak_name_candidates"]
                + admin_candidate_metrics["weak_name_candidates"],
                "administrator_candidate_name_matches_pending_review": admin_candidate_metrics[
                    "weak_name_candidates"
                ],
                "unlinked_communities": db_nifs - len(verified_nifs),
            },
            "quality": {
                "quick_check": dest.execute("PRAGMA quick_check").fetchone()[0],
                "foreign_key_violations": len(dest.execute("PRAGMA foreign_key_check").fetchall()),
                "source_checkpoint_sha256": _digest(BDNS_ROOT / "checkpoint.json"),
                "source_checkpoint_path": str(BDNS_ROOT / "checkpoint.json"),
                "mode": "0600",
            },
        }
        if (
            metrics["quality"]["quick_check"] != "ok"
            or metrics["quality"]["foreign_key_violations"]
        ):
            raise ValueError("S49 master integrity failed")
        dest.commit()
    finally:
        try:
            dest.close()
        except Exception:
            pass
        try:
            base.close()
        except Exception:
            pass
    os.chmod(temp_path, 0o600)
    os.link(temp_path, output)
    temp_path.unlink(missing_ok=True)
    try:
        _write_json(report, metrics)
    except Exception:
        output.unlink(missing_ok=True)
        raise
    os.chmod(output, 0o600)
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    subparsers = parser.add_subparsers(dest="command", required=True)
    query_parser = subparsers.add_parser("query", help="Run a bounded BDNS NIF batch")
    query_parser.add_argument("--limit", type=int, required=True, choices=range(1, MAX_QUERY + 1))
    build_parser = subparsers.add_parser("build", help="Build an additive S48/S49 master copy")
    build_parser.add_argument("--output", type=Path, default=OUTPUT_DB)
    build_parser.add_argument("--report", type=Path, default=REPORT)
    args = parser.parse_args()
    if os.environ.get("MADRID_REHAB_PUBLIC") == "1":
        parser.error("The S49 private acquisition requires private mode")
    if args.command == "query":
        print(json.dumps(query(args.limit), ensure_ascii=False))
    else:
        print(json.dumps(build(args.output, args.report), ensure_ascii=False))


if __name__ == "__main__":
    main()
