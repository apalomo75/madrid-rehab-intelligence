"""Private task queues, explainable priorities and allowlisted campaign exports."""

from __future__ import annotations

import csv
import json
import sqlite3
import zipfile
from collections import Counter
from contextlib import closing

from madrid_rehab.session65_raw import stable_id
from madrid_rehab.session65_professionals import organization_tax

from . import model as m

CAMPAIGNS = {
    "rehabilitators_missing_contact": ("rehabilitators", ["phone", "email", "website"]),
    "administrators_missing_phone_email": ("administrators", ["phone", "email"]),
    "auxiliaries_missing_contact": ("auxiliaries", ["phone", "email", "website"]),
    "municipal_grants": ("grants", ["programme", "year", "status", "case_id", "source_url"]),
    "communities_without_nif": ("community", ["published_nif", "case_id", "source_url"]),
    "municipal_ite_iee": ("ite", ["obligation_year", "address", "case_id", "status", "source_url"]),
}
HINTS = {
    "grants": "https://datos.madrid.es/dataset/300349-0-subvenciones",
    "ite": "https://www.bocm.es/",
    "territory": "https://www.catastro.hacienda.gob.es/webinspire/",
    "ceee": "https://datos.comunidad.madrid/dataset/registro_certificados_eficiencia_energetica",
    "professionals": "https://www.boe.es/diario_borme/",
}


def json_file(path, data):
    path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True, default=sorted) + "\n",
        encoding="utf-8",
    )
    path.chmod(0o600)


def csv_file(path, rows, fields=()):
    rows = list(rows)
    columns = list(dict.fromkeys([*fields, *(key for row in rows for key in row)]))
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, columns)
        writer.writeheader()
        for row in rows:
            formatted = {}
            for key, value in row.items():
                if isinstance(value, (list, set, dict)):
                    value = json.dumps(value, ensure_ascii=False, sort_keys=True, default=sorted)
                if isinstance(value, str) and value.startswith(("=", "+", "-", "@", "\t", "\r")):
                    value = "'" + value
                formatted[key] = value
            writer.writerow(formatted)
    path.chmod(0o600)


def attachment_config(path):
    if path is None:
        return {"weights": m.WEIGHTS, "volume_cap": 1000}
    data = json.loads(path.read_bytes())
    weights = data["weights"]
    if (
        set(weights) != set(m.WEIGHTS)
        or any(type(v) not in {int, float} or not 0 <= v <= 100 for v in weights.values())
        or not sum(weights.values())
    ):
        raise ValueError("Invalid weight configuration")
    if type(data["volume_cap"]) is not int or data["volume_cap"] < 1:
        raise ValueError("volume_cap must be a positive integer")
    return data


def tasks_for_professionals(rows):
    tasks = []
    for r in rows:
        wanted = set(r["missing"])
        if r["family"] == "administrators":
            wanted.discard("declared_areas")
            wanted.discard("specialties")
        if not wanted:
            continue
        usable = [key for key in (*m.CHANNELS, "municipality", "tax_id", "address_known") if r[key]]
        tasks.append(
            {
                **r,
                "task_id": stable_id("gap-v1", "professional", r["entity_id"]),
                "missing_fields": sorted(wanted),
                "usable_fields": usable,
                "priority": "alta" if not r["any_contact"] else "media",
                "reason": "sin canal profesional publicado"
                if not r["any_contact"]
                else "campos o evidencias incompletos",
                "recommendation": "Cotejar nombre e identidad en fuente oficial o web corporativa. Registrar fuente y fecha.",
            }
        )
    return tasks


def tasks_for_communities(rows):
    return [
        {
            **r,
            "task_id": stable_id("gap-v1", "community", r["key"]),
            "missing_fields": ["nif_h"] if not r["nif"] else ["direccion_documentada"],
            "priority": "alta" if r["full_address"] and r["cases"] else "media",
            "recommendation": "Buscar el anexo del expediente y comprobar la identidad literal del beneficiario.",
        }
        for r in rows
        if (not r["nif"] or not r["address"]) and not r["verified_identity_resolution"]
    ]


def rankings(snapshot, config, order="score"):
    rows = []

    def add(family, target, volume, reason, url, action, utility, evidence, ease, automation):
        factors = {
            "utility": utility,
            "volume": min(volume / config["volume_cap"], 1) if volume is not None else None,
            "evidence": evidence,
            "ease": ease,
            "automation": automation,
        }
        weights = config["weights"]
        known = {
            key: value for key, value in factors.items() if value is not None and weights[key] > 0
        }
        score = (
            round(
                100
                * sum(weights[key] * value for key, value in known.items())
                / sum(weights[key] for key in known),
                2,
            )
            if known
            else None
        )
        rows.append(
            {
                "task_id": stable_id("gap-v1", "ranking", family, target, reason),
                "category": family,
                "territory": target,
                "affected": volume,
                "reason": reason,
                "source": url,
                "recommendation": action,
                "score": score,
                "factors": factors,
                "unknown_factors": [key for key, value in factors.items() if value is None],
            }
        )

    for k, data in snapshot["summary"]["professionals"].items():
        if data["without_any"]:
            add(
                k,
                "Provincia",
                data["without_any"],
                "Sin canal profesional publicado",
                HINTS["professionals"],
                "Localizar contacto corporativo mediante evidencia de primera parte.",
                1,
                0.8,
                0.6,
                0.7,
            )
    prof_groups = Counter(
        (r["family"], r["municipality"] or "Municipio no acreditado", r["categorization"])
        for r in snapshot["professional"]
        if not r["any_contact"]
    )
    for (role, municipality, spec), volume in sorted(prof_groups.items()):
        add(
            role,
            municipality,
            volume,
            f"Sin canal en el grupo {spec}",
            HINTS["professionals"],
            "Revisar el lote de perfiles con la especialidad o el rol publicado.",
            0.75,
            0.65,
            0.6,
            0.65,
        )
    community = [
        r for r in snapshot["community"] if not r["nif"] and r["full_address"] and r["cases"]
    ]
    if community:
        add(
            "community",
            "Provincia",
            len(community),
            "Sin NIF H, con literal de dirección y expediente",
            HINTS["grants"],
            "Cotejar expediente y anexo de beneficiarios; dejar coincidencias parciales en revisión.",
            0.95,
            0.9,
            0.6,
            0.6,
        )
    for family, data in snapshot["coverage"].items():
        n = data["municipalities_without_integrated_evidence"]
        if n:
            add(
                family,
                "Provincia",
                n,
                "Municipios sin evidencia integrada en el universo comparado",
                HINTS[family],
                "Identificar publicaciones y períodos autorizados y registrar el resultado de búsqueda.",
                0.85,
                0.65,
                None,
                0.6,
            )
        no_year = sum(r["unresolved_year"] for r in data["rows"])
        if no_year:
            add(
                family,
                "Provincia",
                no_year,
                "Actos o padrones sin ejercicio normalizado",
                HINTS[family],
                "Recuperar el período literal y distinguir publicación de obligación.",
                0.75,
                0.75,
                0.55,
                0.8,
            )
    for ns, counts in snapshot["summary"]["territorial_totals"].items():
        if counts["unreconciled"]:
            add(
                ns,
                "Provincia",
                counts["unreconciled"],
                "Identificadores sin reconciliación exacta",
                HINTS["ceee" if ns == "CEEE" else "territory"],
                "Cotejar claves del mismo esquema y ámbito.",
                0.8,
                0.95,
                0.7,
                0.85,
            )
    for r in snapshot["territory"]:
        missing = r["known_keys"] - r["matched_codes"]
        if missing:
            add(
                r["namespace"],
                r["scope"] or "Ámbito sin código",
                missing,
                "Claves territoriales pendientes en el ámbito",
                HINTS["ceee" if r["namespace"] == "CEEE" else "territory"],
                "Cotejar el inventario oficial por municipio, sin inferir un inmueble.",
                0.65,
                0.9,
                0.7,
                0.85,
            )
    overview = snapshot["summary"]
    if overview.get("documentary_acts_without_verified_ndp_in_compared_relations"):
        add(
            "administrative_location",
            "Provincia",
            overview["documentary_acts_without_verified_ndp_in_compared_relations"],
            "Actos sin NDP verificado en las relaciones comparadas",
            HINTS["territory"],
            "Priorizar expedientes con dirección publicada y buscar identificador municipal verificable.",
            0.82,
            0.65,
            0.45,
            0.65,
        )
    candidates = overview.get("relationship_review_observations", {}).get("candidate", 0)
    if candidates:
        add(
            "relationships",
            "Provincia",
            candidates,
            "Relaciones candidatas explícitas",
            HINTS["grants"],
            "Cotejar identificador y publicar una afirmación solo si la fuente la acredita.",
            0.85,
            0.75,
            0.6,
            0.6,
        )
    for r in snapshot["sources"]:
        if r["hint"] and r["occurrences"] is None:
            add(
                "sources",
                r["family"],
                None,
                r["state"],
                r["url"],
                r["hint"],
                0.65,
                0.65,
                None,
                None,
            )

    def sort_key(row):
        value = (
            row["score"]
            if order == "score"
            else row["affected"]
            if order == "volume"
            else row["factors"][order]
        )
        return -(value if value is not None else -1), row["task_id"]

    return sorted(rows, key=sort_key)


def snapshot(db, as_of, research=()):
    prof = m.professionals(db, as_of)
    refs = m.communities(db)
    coverage, acts = m.administrative(db, m.municipalities(), research)
    territory = m.territorial(db)
    sources = m.source_gaps(db, as_of)
    relationship = m.relations(db)
    for row in relationship:
        row["task_id"] = stable_id(
            "gap-v1",
            "relationship",
            row["session"],
            row["record_id"],
            row["predicate"],
            row["target"],
        )
    energy = m.energy_diagnostics(db)
    return {
        "summary": m.summary(db, prof, refs, coverage, territory, sources, relationship, acts)
        | {
            "ceee_s66": {
                field: sum(row[field] for row in energy)
                for field in (
                    "certificates",
                    "without_published_address",
                    "without_published_cadastral_literal",
                )
            },
            "municipal_planner_size": len(m.municipalities()),
        },
        "energy": energy,
        "madrid": m.madrid_diagnostics(db),
        "professional": tasks_for_professionals(prof),
        "community": tasks_for_communities(refs),
        "coverage": coverage,
        "territory": territory,
        "sources": sources,
        "relationships": relationship,
        "known_professionals": {r["entity_id"] for r in prof},
    }


def update_ledger(path, groups, as_of, changes=None, run_id=""):
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("""CREATE TABLE IF NOT EXISTS task (
           id TEXT PRIMARY KEY, category TEXT, created TEXT, updated TEXT, status TEXT, detail TEXT,
           resolved TEXT, last_attempt TEXT, outcome TEXT, reference_run TEXT)""")
        db.execute("PRAGMA user_version=1")
        for family, rows in groups:
            for r in rows:
                detail = json.dumps(r, ensure_ascii=False, sort_keys=True, default=sorted)
                db.execute(
                    """INSERT INTO task VALUES(?,?,?,?,?,?,NULL,NULL,NULL,NULL)
                  ON CONFLICT(id) DO UPDATE SET category=excluded.category,updated=excluded.updated,
                         status='open',detail=excluded.detail,resolved=NULL""",
                    (r["task_id"], family, as_of.isoformat(), as_of.isoformat(), "open", detail),
                )
        if changes:
            for r in changes:
                if r["status"] in {"resolved", "partially_resolved"}:
                    db.execute(
                        """UPDATE task SET status=?,resolved=?,outcome=?,reference_run=?,last_attempt=? WHERE id=?""",
                        (
                            r["status"],
                            as_of.isoformat() if r["status"] == "resolved" else None,
                            json.dumps(r, ensure_ascii=False),
                            run_id,
                            as_of.isoformat() if run_id else None,
                            r["task_id"],
                        ),
                    )
    path.chmod(0o600)


def report(base, out, as_of, config, research=(), changes=None, run_id=""):
    out.mkdir(mode=0o700, parents=True, exist_ok=True)
    with m.connect(base) as db:
        data = snapshot(db, as_of, research)
    ranking = rankings(data, config)
    strategic = [r for r in ranking if r["territory"] == "Provincia" or r["category"] == "sources"]
    csv_file(out / "strategic_gap_rankings.csv", strategic)
    csv_file(out / "ceee_coverage_gaps.csv", data["energy"])
    csv_file(out / "madrid_district_neighborhood_gaps.csv", data["madrid"])
    json_file(
        out / "gap_summary.json",
        data["summary"] | {"as_of": as_of.isoformat(), "ranking_config": config},
    )
    csv_file(out / "gap_rankings.csv", ranking)
    for family in m.ROLES.values():
        csv_file(
            out / f"{family}_missing_data.csv",
            [r for r in data["professional"] if r["family"] == family],
            ("task_id", "entity_id", "display_name", "municipality", "missing_fields"),
        )
    csv_file(
        out / "communities_pending_identity.csv",
        data["community"],
        ("task_id", "record_id", "key", "missing_fields"),
    )
    csv_file(out / "grants_coverage_matrix.csv", data["coverage"]["grants"]["rows"])
    csv_file(out / "ite_iee_coverage.csv", data["coverage"]["ite"]["rows"])
    csv_file(
        out / "territorial_reconciliation_gaps.csv",
        [r | {"unreconciled": r["known_keys"] - r["matched_codes"]} for r in data["territory"]],
    )
    csv_file(out / "source_processing_gaps.csv", data["sources"])
    csv_file(
        out / "relationship_gaps.csv",
        data["relationships"],
        ("record_id", "predicate", "evidence", "target"),
    )
    csv_file(
        out / "campaign_recommendations.csv",
        ({"campaign_type": k, "family": v[0], "fields": v[1]} for k, v in CAMPAIGNS.items()),
    )
    if changes is not None:
        csv_file(out / "task_changes.csv", changes, ("task_id", "status"))
    update_ledger(
        out / "task_ledger.sqlite",
        [
            ("professional", data["professional"]),
            ("community", data["community"]),
            ("relationship", data["relationships"]),
            ("ranking", ranking),
        ],
        as_of,
        changes,
        run_id,
    )
    return data["summary"]


def professional_export(db):
    result = {}
    for r in db.execute("""
        SELECT d.entity_id,r.published_name,r.published_nif,r.municipality,s.url,s.terms
        FROM s66_professional_decision d JOIN s66_record r USING(record_id)
        JOIN s66_source s ON s.source_id=r.first_source_id
        WHERE d.entity_id IS NOT NULL AND s.url LIKE 'https://datos.madrid.es/%'
        AND lower(s.terms) LIKE '%cc by 4.0%' ORDER BY s.url,r.record_id
    """):
        nif = organization_tax(r["published_nif"] or "")
        if nif and nif[0] in "ABCF":
            result.setdefault(r["entity_id"], r)
    return result


def campaign(db, data, kind, out, as_of, ledger=None):
    family, fields = CAMPAIGNS[kind]
    targets = []
    if family in {"grants", "ite"}:
        seen = set()
        restricted = {
            r["municipality_code"]
            for r in data["coverage"][family]["rows"]
            if r["coverage"] == "restringida" and not r["year"]
        }
        for r in data["coverage"][family]["rows"]:
            code = r["municipality_code"]
            if (
                not code
                or code in restricted
                or r["coverage"]
                in {
                    "investigada_integrada",
                    "restringida",
                    "investigada_sin_resultados_pertinentes",
                }
            ):
                continue
            key = (code, r["programme"], r["year"])
            if key in seen:
                continue
            seen.add(key)
            targets.append(
                {
                    "task_id": stable_id("gap-v1", family, *key),
                    "municipality_code": code,
                    "municipality": r["municipality"],
                    "programme": r["programme"],
                    "year": r["year"],
                    "gap": r["coverage"],
                    "source_hint": HINTS[family],
                    "suggested_years": r["year"] or f"{as_of.year},{as_of.year + 1}",
                    "research_query": f"{r['municipality']} "
                    + (
                        "padrón obligación ITE IEE edicto"
                        if family == "ite"
                        else "ayudas rehabilitación convocatoria resolución beneficiarios"
                    ),
                }
            )
    elif family != "community":
        public = professional_export(db)
        for r in data["professional"]:
            record = public.get(r["entity_id"])
            if (
                r["family"] != family
                or r["entity_type"] == "administrator_individual"
                or any(r[k] for k in fields)
                or not record
            ):
                continue
            targets.append(
                {
                    "task_id": r["task_id"],
                    "entity_id": r["entity_id"],
                    "name": record["published_name"],
                    "municipality": record["municipality"],
                    "source_hint": record["url"],
                    "missing_fields": fields,
                    "reuse_terms": record["terms"],
                }
            )
    if ledger and ledger.exists():
        with closing(sqlite3.connect(ledger)) as local:
            reserved = set()
            if m.table(local, "campaign_reservation"):
                reserved.update(
                    r[0]
                    for r in local.execute(
                        "SELECT task_id FROM campaign_reservation WHERE campaign_type=?", (kind,)
                    )
                )
            if m.table(local, "task"):
                reserved.update(
                    r[0]
                    for r in local.execute(
                        "SELECT id FROM task WHERE status IN ('resolved','blocked')"
                    )
                )
        targets = [r for r in targets if r["task_id"] not in reserved]
    # Relevant private community literals require explicit export approval and stay in the local queue.
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    cid = stable_id("gap-campaign-v1", kind, *(r["task_id"] for r in targets))
    json_file(
        out / "campaign_manifest.json",
        {
            "campaign_id": cid,
            "type": kind,
            "as_of": as_of.isoformat(),
            "status": "ready" if targets else "no_eligible_targets",
            "targets": len(targets),
            "research_performed": False,
        },
    )
    csv_file(out / "targets.csv", targets, ("task_id",))
    csv_file(
        out / "source_hints.csv",
        (
            {"url": u, "scope": "Pista de consulta; comprobar términos y ámbito del documento"}
            for u in sorted({r["source_hint"] for r in targets})
        ),
        ("url", "scope"),
    )
    json_file(
        out / "required_fields.json",
        {
            "expected_fields": fields,
            "required_evidence": ["source_url", "source_date", "locator", "reuse_terms"],
        },
    )
    json_file(
        out / "baseline_metrics.json", {"eligible_targets": len(targets), "campaign_type": kind}
    )
    (out / "instructions.md").write_text(
        f"# Campaña {kind}\n\nRevisar únicamente los objetivos listados y devolver un ZIP con originales autorizados y un JSONL normalizado. "
        "Registrar municipio, período y alcance. Conservar URL, localizador, condiciones y fecha. "
        "Cuando la fuente no esté disponible o permita una revisión parcial, registrar el resultado de acceso. "
        "En ITE/IEE conservar por separado obligación, inspección realizada y resultado publicado. "
        "Evitar datos personales y enviar por separado el manifiesto de fuentes para validación.\n",
        encoding="utf-8",
    )
    artifact = out.with_suffix(".zip")
    with zipfile.ZipFile(artifact, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(out.iterdir()):
            archive.write(path, path.name)
    artifact.chmod(0o600)
    if ledger:
        ledger.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        with closing(sqlite3.connect(ledger)) as local, local:
            local.execute("""CREATE TABLE IF NOT EXISTS campaign_reservation (
              task_id TEXT, campaign_type TEXT, campaign_id TEXT, created TEXT,
              PRIMARY KEY(task_id,campaign_type))""")
            local.executemany(
                "INSERT OR IGNORE INTO campaign_reservation VALUES(?,?,?,?)",
                ((r["task_id"], kind, cid, as_of.isoformat()) for r in targets),
            )
        ledger.chmod(0o600)
    return {"path": str(artifact), "targets": len(targets), "campaign_id": cid}


def compare_professionals(before, after, as_of):
    with m.connect(before) as db:
        previous = {r["entity_id"]: r for r in m.professionals(db, as_of)}
    with m.connect(after) as db:
        current = {r["entity_id"]: r for r in m.professionals(db, as_of)}
    changes = []
    for identifier, row in sorted(previous.items()):
        old = {r["task_id"]: r for r in tasks_for_professionals([row])}
        if not old:
            continue
        candidate = current.get(identifier)
        new = tasks_for_professionals([candidate]) if candidate else []
        task = next(iter(old.values()))
        fields = set(task["missing_fields"])
        remaining = set(new[0]["missing_fields"]) if new else set()
        recovered = sorted(fields - remaining) if candidate else []
        changes.append(
            {
                "task_id": task["task_id"],
                "entity_id": identifier,
                "status": "not_comparable"
                if not candidate
                else "resolved"
                if not remaining
                else "partially_resolved"
                if recovered
                else "unchanged",
                "resolved_fields": recovered,
                "remaining_fields": sorted(remaining) if candidate else sorted(fields),
                "contact_gap_resolved": bool(
                    candidate and not row["any_contact"] and candidate["any_contact"]
                ),
            }
        )
    before_tasks = {r["task_id"] for r in changes}
    for task in tasks_for_professionals(current.values()):
        if task["task_id"] not in before_tasks:
            changes.append(
                {
                    "task_id": task["task_id"],
                    "entity_id": task["entity_id"],
                    "status": "new",
                    "resolved_fields": [],
                    "remaining_fields": task["missing_fields"],
                    "contact_gap_resolved": False,
                }
            )
    return {
        "counts": dict(Counter(r["status"] for r in changes)),
        "contact_gaps_resolved": sum(r["contact_gap_resolved"] for r in changes),
        "tasks": changes,
    }


def documentary_comparison(before, after):
    """Report evidenced documentary deltas separately from professional closures."""
    with m.connect(after) as db:
        statements = {
            "community_h": "SELECT count(*) FROM {s}.community WHERE nif LIKE 'H%'",
            "canonical_grants": "SELECT count(*) FROM {s}.grant_event",
            "documentary_acts": "SELECT count(*) FROM {s}.s66_record WHERE kind IN ('grant','inspection','work')",
            "exact_territorial_links": """SELECT count(DISTINCT target) FROM {s}.s66_relationship
                WHERE predicate='historical_territorial_identifier' AND evidence='verified'""",
        }
        # The session authorizer only sets query_only. ATTACH itself does not mutate either file.
        db.execute("ATTACH DATABASE ? AS earlier", (before.resolve().as_uri() + "?mode=ro",))
        result = {}
        for name, sql in statements.items():
            prior = db.execute(sql.format(s="earlier")).fetchone()[0]
            current = db.execute(sql.format(s="main")).fetchone()[0]
            result[name] = {"before": prior, "after": current, "delta": current - prior}
        prior_refs = {
            r[0]
            for r in db.execute("""SELECT target FROM earlier.s66_relationship
            WHERE predicate='community_reference_resolution' AND evidence='verified'""")
        }
        later_refs = {
            r[0]
            for r in db.execute("""SELECT target FROM main.s66_relationship
            WHERE predicate='community_reference_resolution' AND evidence='verified'""")
        }
        result["new_verified_community_reference_resolutions"] = len(later_refs - prior_refs)
    return result


def compare_community_tasks(before, after):
    with m.connect(before) as db:
        initial = {r["key"]: r for r in m.communities(db) if not r["nif"]}
    with m.connect(after) as db:
        final = {r["key"]: r for r in m.communities(db) if not r["nif"]}
    changes = []
    for key, row in sorted(initial.items()):
        updated = final.get(key)
        if not updated or updated.get("resolved_occurrences", 0) <= row.get(
            "resolved_occurrences", 0
        ):
            continue
        resolved = updated["verified_identity_resolution"]
        changes.append(
            {
                "task_id": stable_id("gap-v1", "community", key),
                "status": "resolved" if resolved else "partially_resolved",
                "resolved_fields": ["nif_h"] if resolved else [],
                "remaining_fields": [] if resolved else ["nif_h"],
            }
        )
    return changes


def import_update(base, output, directory, result, as_of):
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    identity = result["run_id"]
    checkpoint = directory / f"{identity}.json"
    if checkpoint.exists():
        return json.loads(checkpoint.read_bytes())
    states = result["states"]
    has_professional = any(states.get(s) for s in ("enriched", "new_identity"))
    professional = (
        compare_professionals(base, output, as_of)
        if has_professional
        else {"counts": {}, "contact_gaps_resolved": 0, "tasks": []}
    )
    if has_professional:
        with m.connect(output) as db:
            group = tasks_for_professionals(m.professionals(db, as_of))
        csv_file(
            directory / "import_task_changes.csv", professional["tasks"], ("task_id", "status")
        )
        update_ledger(
            directory / "task_ledger.sqlite",
            [("professional", group)],
            as_of,
            professional["tasks"],
            identity,
        )
    else:
        update_ledger(directory / "task_ledger.sqlite", [], as_of)
    adjustments = (
        documentary_comparison(base, output)
        if any(s.startswith("documentary") for s in states)
        else {}
    )
    community_changes = (
        compare_community_tasks(base, output)
        if adjustments.get("new_verified_community_reference_resolutions")
        else []
    )
    if community_changes:
        csv_file(directory / "import_community_task_changes.csv", community_changes)
        with m.connect(base) as db:
            prior_tasks = tasks_for_communities(m.communities(db))
        ids = {row["task_id"] for row in community_changes}
        update_ledger(
            directory / "task_ledger.sqlite",
            [("community", [row for row in prior_tasks if row["task_id"] in ids])],
            as_of,
            community_changes,
            identity,
        )
    output_data = {
        "run_id": identity,
        "community_task_status": dict(Counter(row["status"] for row in community_changes)),
        "professional_task_status": professional["counts"],
        "contact_gaps_resolved": professional["contact_gaps_resolved"],
        "documentary_deltas": adjustments,
        "next_campaign": "rehabilitators_missing_contact"
        if has_professional
        else "municipal_ite_iee",
    }
    json_file(checkpoint, output_data)
    return output_data
