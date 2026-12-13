"""Private BOTDOT 12 December fusion using S67 profiles and S68 documentary rules."""

from __future__ import annotations

import json
import re
import sqlite3
from contextlib import closing
from pathlib import Path
from urllib.parse import urldefrag

from madrid_rehab.acquisition.archive import blob_path
from madrid_rehab.acquisition.documentary import Documentary, normalize
from madrid_rehab.acquisition.engine import (
    encode,
    integrate,
    profile_cache,
    profile_rows,
    profession,
)
from madrid_rehab.session65_administrative import checked_date, normalized, official
from madrid_rehab.session65_master import save_json
from madrid_rehab.session65_professionals import EMAIL, FUNCTIONAL, PHONE, ReviewedBuilder, host
from madrid_rehab.session65_raw import stable_id
from madrid_rehab.session65_territory import values
from madrid_rehab.session66_master import ROOT, full_matcher, historical_ndps

SESSION = ROOT / "data/private/session_69"
OUT = ROOT / "reports/session_69"
STORE = ROOT / "data/private/acquisition"
BASE = ROOT / "data/private/session_66/master_session66.sqlite"
TERMS = "Entrega BOTDOT 12/12/2026; evidencia privada; reutilización externa pendiente por fuente"
SCHEMA = """
CREATE TABLE IF NOT EXISTS s69_interpretation (
 sha256 TEXT, dataset TEXT, locator TEXT, category TEXT, disposition TEXT, target TEXT, reason TEXT,
 PRIMARY KEY(sha256,dataset,locator)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS s69_done(sha256 TEXT PRIMARY KEY, selected INTEGER);
CREATE TABLE IF NOT EXISTS s69_location (
 source_sha256 TEXT,locator TEXT, namespace TEXT, scope TEXT, identifier TEXT,
 address TEXT,easting REAL,northing REAL,source_url TEXT,identity_match TEXT,
 PRIMARY KEY(source_sha256,locator)
);
CREATE TABLE IF NOT EXISTS s69_archive_resource (
 route TEXT PRIMARY KEY,sha256 TEXT,format TEXT,disposition TEXT
);
CREATE TABLE IF NOT EXISTS s69_historical_ledger (
 source_sha256 TEXT,dataset TEXT,locator INTEGER,state TEXT,target TEXT,
 PRIMARY KEY(source_sha256,dataset,locator)
) WITHOUT ROWID;
"""


def load(name):
    return json.loads((SESSION / name).read_bytes())


def first(row, *keys):
    return next(
        (str(row[k]).strip() for k in keys if row.get(k) is not None and str(row[k]).strip()), ""
    )


def selector(resource):
    route = "/".join(resource["route"])
    name = Path(resource["route"][-1]).name
    if name == "01_Indice_portales.csv":
        return "geography"
    if name == "02_Vinculos_zonales_CON_EVIDENCIA.csv":
        return "administrator" if "Administradores_100_" in route else "rehabilitator"
    if name in {
        "01_Altas_probables_administrador.csv",
        "01_Admin_candidatos_actualizados.csv",
        "03_Admin_contactos_despachos_existentes.csv",
        "Administradores_candidatos.csv",
    }:
        return "administrator"
    if name in {
        "02_Altas_probables_rehabilitador.csv",
        "04_Rehabilitadores_candidatos.csv",
        "06_Rehabilitadores_contactos_empresas_existentes.csv",
    }:
        return "rehabilitator"
    if name in {
        "01_ITE_IEE_pendientes_snapshot_Madrid.csv",
        "01_Observaciones_por_finca.csv",
        "01_Observaciones_documentales_por_finca.csv",
        "40_Licencias_adicionales_por_portal.csv",
        "42_Fuenlabrada_Declaraciones_interes_para_ICIO_por_portal.csv",
        "01_Expedientes_estado_observado.csv",
        "03_Plan_Rehabilita_2025_expedientes_por_fase.csv",
        "01_Getafe_ascensores_obra_justificada.csv",
    }:
        return "documentary"
    if (
        re.fullmatch(r"(?:0[7-9])_.*hechos_por_inmueble.csv", name)
        or "/DELTA_10_ZONAS/" in route
        and re.fullmatch(r"(?:0[1-9]|10)_Evidencias_.*\.csv", name)
    ):
        return "documentary"
    return ""


def professional_row(row, role):
    name = first(row, "organizacion", "nombre_comercial", "nombre")
    website = first(
        row,
        "web_contacto",
        "web_propia",
        "pagina_contacto_resultante",
        "web_evidencia",
        "pagina_contacto",
    )
    citation = first(
        row,
        "fuente_contacto",
        "fuente_contactos",
        "fuente_relacion",
        "fuente_actividad",
        "web_evidencia",
    )
    if set(citation.split()) and len(citation.split()) != 1:
        citation = ""
    if not host(website) or host(website) != host(citation):
        return None, None
    if any(
        token in host(website)
        for token in (
            "linkedin.",
            "facebook.",
            "google.",
            "paginasamarillas.",
            "instagram.",
            "solucionaf.",
        )
    ):
        return None, None
    scope = normalized(first(row, "tipo_relacion", "tipo_relacion_original"))
    office = "sede publicada" in scope or bool(
        first(row, "municipios_sede_publicada", "municipio_sede_publicada")
    )
    phone = first(row, "telefono", "telefono_publico", "telefono_fijo_resultante")
    email = first(row, "email", "correo_publico_funcional", "correo_funcional_resultante")
    nums = [re.sub(r"\D", "", v) for v in PHONE.findall(phone) if v.startswith(("8", "9"))]
    emails = [e for e in EMAIL.findall(email) if e.split("@")[0].lower() in FUNCTIONAL]
    record = {
        "display_name": name,
        "role": role,
        "website": website,
        "phone": ";".join(sorted(set(nums))),
        "email": ";".join(sorted(set(emails))),
        "office_municipality": first(
            row, "municipio", "municipio_sede_publicada", "municipios_sede_publicada"
        )
        if office
        else "",
        "office_address": first(
            row, "direccion_publicada", "direccion_literal", "direccion_oficina"
        )
        if office
        else "",
        "specialty": first(
            row, "servicios_publicados", "etiquetas_servicio", "especialidad_o_evidencia"
        ),
        "published_role": scope,
    }
    return record, citation


def documentary_row(row, resource):
    src = first(
        row,
        "fuente_url",
        "fuente",
        "fuente_lista",
        "fuente_BOCM",
        "fuente_concesion",
        "fuente_justificacion",
    )
    if not official(src) or host(src) in {"ssreyes.org", "web.trescantos.es"}:
        return None, None
    role = normalized(first(row, "tipo", "tipo_evidencia", "tipo_acto", "tipo_obra"))
    phase = first(
        row, "fase", "estado", "estado_observado", "fase_publicada", "estado_obra_historico"
    )
    tag = normalized(phase)
    name = Path(resource["route"][-1]).name
    address = first(
        row,
        "direccion_fuente",
        "direccion_publicada",
        "direccion_literal_acta",
        "direccion_en_acta",
        "direccion",
    )
    muni = first(row, "municipio")
    scope = first(row, "codigo_ine", "ine")
    case = first(
        row,
        "expediente",
        "expediente_padron",
        "numero_expediente_publicado",
        "expediente_urbanistico_mencionado",
    )
    day = first(
        row,
        "fecha_documento",
        "fecha_acto_o_publicacion",
        "fecha_estado",
        "fecha_evidencia",
        "fecha_acuerdo",
        "fecha_acto",
        "fecha",
    )
    ndp = first(row, "ndp")
    year = first(row, "anio_obligacion", "anio_consultado")
    rc = first(row, "rc14_fuente")
    facts = {
        "published_state": phase,
        "ine": scope,
        "obligation_year": year,
        "published_locator": first(row, "localizador", "pagina_pdf"),
        "rc14_published": rc,
        "ndp": ndp,
        "program": first(row, "programa", "entidad_o_programa", "convocatoria"),
    }
    if ("ite" in role.split() or "iee" in role.split() or "pendientes_snapshot" in name) and (
        "obligacion" in tag or "pendiente de presentar" in tag
    ):
        if not (address or ndp) or not re.fullmatch(r"20\d\d", year):
            return None, None
        if first(row, "id_previo_cuatro_distritos", "id_previo"):
            return "previous", src
        family = "inspections_v1"
        kind = "inspection"
        status = (
            "obligacion_ite_publicada"
            if role == "ite"
            else "obligacion_iee_publicada"
            if role == "iee"
            else "obligacion_padron_ite_o_iee"
        )
        signature = (scope, role, year, ndp or normalized(address), day, tag)
    elif "licencia" in tag or "Licencias_adicionales" in name:
        if not case or not phase:
            return None, None
        family, kind, status = "administrative_v1", "license", phase
        signature = (scope, case, day, tag)
    elif "ICIO" in name:
        if not phase or not address:
            return None, None
        family, kind, status = "administrative_v1", "declaration", phase
        signature = (scope, case, normalized(address), day, tag)
    elif any(x in name for x in ("Expedientes_estado_observado", "expedientes_por_fase")):
        phases = {
            "concesion": "concesion",
            "solicitud": "solicitud",
            "propuesta": "propuesta",
            "pago": "pago",
            "exclusion": "exclusion",
            "renuncia": "renuncia",
            "anulacion": "anulacion",
            "desistimiento": "exclusion",
            "denegacion": "exclusion",
        }
        status = next((phases[word] for word in tag.split() if word in phases), "")
        if not case or not status:
            return None, None
        family, kind = "grants_v1", "grant"
        signature = (scope, facts["program"], case, day, tag, urldefrag(src)[0])
    elif "obra_justificada" in name and address and phase:
        family, kind, status = "administrative_v1", "work", phase
        signature = (scope, case, normalized(address), day, tag)
    else:
        return None, None
    result = {
        "kind": kind,
        "key": "botdot69:" + stable_id(*signature),
        "status": status,
        "municipality": muni,
        "address": address,
        "date": checked_date(day) or "",
        "case_id": case,
        "payload": facts,
        "name": first(row, "beneficiario", "nombre_comunidad"),
        "nif": first(row, "nif_h_publicado", "nif_comunidad_publicado", "nif_h"),
    }
    if result["nif"].startswith("H") and kind == "grant":
        facts["community_beneficiary"] = True
    review = {
        "adapter": family,
        "url": src,
        "terms": TERMS,
        "published_or_retrieved_at": "2026-12-12",
    }
    return normalize(result, review)[0], review


def geolocation(db, row, sha, locator, known_ndp, known_ad):
    label = first(row, "portal_id")
    scope = first(row, "codigo_ine")
    prefix, _, code = label.partition(":")
    if prefix not in {"AD", "NDP"} or not re.fullmatch(r"28\d{3}", scope):
        return "", "identifier_not_mapped"
    source = first(row, "fuente_geografica")
    valid = code in known_ad if prefix == "AD" else scope == "28079" and code in known_ndp
    try:
        x = float(first(row, "x_25830"))
        y = float(first(row, "y_25830"))
    except ValueError:
        return label, "missing_projected_coordinates"
    if not (350000 < x < 540000 and 4380000 < y < 4620000):
        return label, "projected_coordinates_outside_expected_extent"
    result = "exact_identifier_in_compared_snapshot" if valid else "source_reported_identifier"
    db.execute(
        "INSERT OR IGNORE INTO s69_location VALUES(?,?,?,?,?,?,?,?,?,?)",
        (sha, locator, prefix, scope, code, first(row, "direccion_oficial"), x, y, source, result),
    )
    return label, result


def semantics(db, cache, active):
    db.executescript(SCHEMA)
    matcher = full_matcher(db)
    builder = ReviewedBuilder(db)
    binder = Documentary(db)
    binder.start()
    ndps, _ = historical_ndps(ROOT)
    ads = {r[0] for r in db.execute("SELECT document_key FROM s66_record WHERE kind='inspire_ad'")}
    docs = {
        r[0]
        for r in db.execute(
            "SELECT source_record_id FROM s65_observation WHERE source_record_id IS NOT NULL"
        )
    }
    for r in active["resources"]:
        family = selector(r)
        sha = r["sha256"]
        if (
            not family
            or not sha
            or db.execute("SELECT 1 FROM s69_done WHERE sha256=?", (sha,)).fetchone()
        ):
            continue
        selected = 0
        with db:
            for dataset, locator, body, state in profile_rows(cache, r):
                if state != "readable":
                    continue
                row = json.loads(body)
                if not isinstance(row, dict):
                    continue
                target = ""
                reason = ""
                if family == "geography":
                    target, reason = geolocation(db, row, sha, locator, ndps, ads)
                    disposition = (
                        "territorial_evidence"
                        if reason
                        in {"exact_identifier_in_compared_snapshot", "source_reported_identifier"}
                        else "territorial_review"
                    )
                elif family == "documentary":
                    doc, review = documentary_row(row, r)
                    ident = first(row, "id_observacion", "clave_observacion")
                    if doc == "previous" or ident and ident in docs:
                        disposition, reason = (
                            "historical_reference",
                            "reported_previous_or_exact_source_id",
                        )
                    elif doc:
                        disposition, target = binder.add(doc, review, r, dataset, locator)
                        reason = "reviewed_documentary_profile"
                    else:
                        disposition, reason = (
                            "documentary_pending",
                            "status_provenance_or_mapping_pending",
                        )
                else:
                    record, source = professional_row(row, family)
                    if record:
                        review = {"url": source, "terms": TERMS}
                        target, disposition, reason, normalized_record = profession(
                            matcher, record, review
                        )
                        signature = stable_id("botdot69-professional", source, encode(record))
                        prior = db.execute(
                            """SELECT entity_id FROM commercial_entity_source
                            WHERE source_table='s69' AND source_record_id=?""",
                            (signature,),
                        ).fetchone()
                        if prior:
                            target, disposition, reason = (
                                prior[0],
                                "duplicate_professional_evidence",
                                "same_normalized_payload_and_source",
                            )
                        elif disposition in {"new_identity", "enriched"}:
                            normalized_record["checked_on"] = (
                                first(row, "fecha_consulta", "fecha_revision") or "2026-12-12"
                            )
                            target = builder.add(
                                "s69",
                                signature,
                                normalized_record,
                                forced_type=family,
                                level="C",
                                forced_entity_id=target,
                            )
                            matcher.add(target, normalized_record)
                    else:
                        disposition, reason = "identity_review", "corporate_source_not_corroborated"
                db.execute(
                    "INSERT INTO s69_interpretation VALUES(?,?,?,?,?,?,?)",
                    (sha, dataset, locator, family, disposition, target, reason),
                )
                selected += 1
            db.execute("INSERT INTO s69_done VALUES(?,?)", (sha, selected))
    return dict(db.execute("SELECT disposition,count(*) FROM s69_interpretation GROUP BY 1"))


def historical(db, original, active):
    active_routes = {encode(r["route"]) for r in active["resources"]}
    known = {r[0] for r in db.execute("SELECT sha256 FROM s65_resource")}
    known_codes = {
        r[0] for r in db.execute("SELECT document_key FROM s66_record WHERE kind='ceee'")
    }
    known_codes.update(
        values(
            ROOT / "data/processed/energy/session_13_final_03/energy_source_records.parquet",
            "edif_codreg",
        )
    )
    with db:
        for r in original["resources"]:
            rh = encode(r["route"])
            state = (
                "engine_profiled"
                if rh in active_routes
                else "historical_exact_resource"
                if r["sha256"] in known
                else "historical_retained_for_comparison"
            )
            db.execute(
                "INSERT OR IGNORE INTO s69_archive_resource VALUES(?,?,?,?)",
                (rh, r["sha256"], r["format"], state),
            )
            if r["route"][-1] != "Madrid_Rehab_barrido_2026-12-08.sqlite":
                continue
            sha = r["sha256"]
            if db.execute(
                "SELECT 1 FROM s69_historical_ledger WHERE source_sha256=? LIMIT 1", (sha,)
            ).fetchone():
                continue
            with closing(
                sqlite3.connect(blob_path(STORE, sha).as_uri() + "?mode=ro&immutable=1", uri=True)
            ) as raw:
                raw.execute("PRAGMA trusted_schema=OFF")
                raw.execute("PRAGMA query_only=ON")
                tables = [
                    row[0]
                    for row in raw.execute("SELECT name FROM sqlite_schema WHERE type='table'")
                ]
                for name in tables:
                    quoted = '"' + name.replace('"', '""') + '"'
                    records = raw.execute(
                        f"SELECT rowid{',registro' if name == 'ceee' else ''} FROM {quoted}"
                    )
                    db.executemany(
                        "INSERT INTO s69_historical_ledger VALUES(?,?,?,?,?)",
                        (
                            (
                                sha,
                                name,
                                row[0],
                                "historical_same_certificate_code"
                                if name == "ceee" and row[1] in known_codes
                                else "historical_original_row_pending_comparison",
                                row[1] if name == "ceee" else "",
                            )
                            for row in records
                        ),
                    )
    return dict(db.execute("SELECT state,count(*) FROM s69_historical_ledger GROUP BY 1"))


def run():
    original = load("manifest.json")
    active = load("active_manifest.json")
    work = SESSION / "working.sqlite"
    if (SESSION / "master_session69.sqlite").exists():
        raise FileExistsError("S69 already promoted")
    if not ((OUT / "preview.json").is_file() and work.is_file()):
        raise FileNotFoundError("Run --prepare before integration")
    with closing(sqlite3.connect(work, timeout=60)) as db, closing(profile_cache(STORE)) as cache:
        db.row_factory = sqlite3.Row
        assert db.execute("SELECT base FROM acq_work_origin").fetchone()[0] == str(BASE)
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA cache_size=-131072")
        print(semantics(db, cache, active), flush=True)
        print(historical(db, original, active), flush=True)
    save_json(OUT / "engine_result.json", integrate(active, STORE, BASE, work, {}))
    validate(work, original)


def validate(work, original):
    from madrid_rehab.session65_master import (
        ROLE_GROUPS,
        attach_readonly,
        has_missing_rows,
        table_names,
    )
    from madrid_rehab.session65_raw import write_report
    from madrid_rehab.session66_master import digest

    resources = {encode(r["route"]): r for r in original["resources"]}
    with closing(sqlite3.connect(work.resolve().as_uri(), uri=True)) as db:
        db.row_factory = sqlite3.Row
        for schema, path in (
            ("s65", BASE.parent.parent / "session_65/master_session65.sqlite"),
            ("baseline", BASE),
        ):
            attach_readonly(db, path, schema)
        db.execute("PRAGMA main.cache_size=-131072")
        db.execute("PRAGMA baseline.cache_size=-131072")
        raw_tables = table_names(db, "baseline")
        differences = []
        # Indexed append-only comparisons include every original row, not just totals.
        for table in raw_tables:
            if has_missing_rows(db, table, "baseline", "main"):
                differences.append(table)
        violations = [list(r) for r in db.execute("PRAGMA main.foreign_key_check")]
        assert not differences and not violations, (differences, violations)
        engine = json.loads((OUT / "engine_result.json").read_bytes())
        replay = integrate(load("active_manifest.json"), STORE, BASE, work, {})
        assert replay["replay_new_rows"] == 0
        changes = {}
        for label, roles in ROLE_GROUPS.items():
            placeholders = ",".join("?" for _ in roles)
            q = f"SELECT count(*) FROM {{schema}}.commercial_entity WHERE entity_type IN ({placeholders})"
            changes[label] = {
                tag: db.execute(q.format(schema=schema), roles).fetchone()[0]
                for tag, schema in (("S65", "s65"), ("S66", "baseline"), ("S69", "main"))
            }
        for label, q in {
            "community_h": "SELECT count(*) FROM {schema}.community WHERE nif LIKE 'H%'",
            "canonical_grants": "SELECT count(*) FROM {schema}.grant_event",
            "canonical_bdns": "SELECT count(*) FROM {schema}.grant_event WHERE id LIKE 'bdns:%'",
            "distinct_contact_values": """SELECT count(*) FROM
                (SELECT DISTINCT entity_id,contact_type,contact_value FROM {schema}.commercial_entity_contact)""",
        }.items():
            changes[label] = {
                tag: db.execute(q.format(schema=schema)).fetchone()[0]
                for tag, schema in (("S65", "s65"), ("S66", "baseline"), ("S69", "main"))
            }
        save_json(
            OUT / "before_after_metrics.json",
            {
                "catalogue": changes,
                "typed_decisions": [
                    dict(r)
                    for r in db.execute(
                        "SELECT category,disposition,count(*) AS rows,count(DISTINCT target) AS distinct_targets FROM s69_interpretation GROUP BY 1,2 ORDER BY 1,2"
                    )
                ],
                "archive": {
                    "members": len(resources),
                    "expanded_bytes": original["expanded"],
                    "outer_sha256": original["package_id"],
                },
                "engine": engine["states"],
                "historical_records": [
                    dict(r)
                    for r in db.execute(
                        "SELECT dataset,state,count(*) AS rows FROM s69_historical_ledger GROUP BY 1,2 ORDER BY 1,2"
                    )
                ],
            },
        )
        write_report(
            OUT / "professional_enrichments.csv",
            ["category", "decision", "entity_id", "resource_sha256", "locator", "basis"],
            db.execute("""SELECT category,disposition,target,sha256,locator,reason FROM s69_interpretation
                                  WHERE category IN ('administrator','rehabilitator','auxiliary') ORDER BY 1,2,3"""),
        )
        write_report(
            OUT / "territorial_enrichments.csv",
            [
                "sha256",
                "locator",
                "namespace",
                "scope",
                "identifier",
                "address",
                "x_25830",
                "y_25830",
                "source_url",
                "identity_status",
            ],
            db.execute("SELECT * FROM s69_location ORDER BY namespace,scope,identifier"),
        )
        write_report(
            OUT / "new_data_categories.csv",
            ["category", "decision", "rows"],
            db.execute(
                "SELECT category,disposition,count(*) FROM s69_interpretation GROUP BY 1,2 ORDER BY 1,2"
            ),
        )
        profiles = {row["route"]: row for row in engine["resources"]}
        payload_rows = db.execute("""SELECT count(*) FROM acq_occurrence o JOIN acq_resource r ON r.id=o.resource_id
                                    WHERE o.state NOT IN ('object_pending','document')""").fetchone()[
            0
        ]
        if payload_rows != sum(r["rows"] for r in profiles.values()):
            raise ValueError("S67 occurrence count does not balance")
        inventory = []
        ledger = []
        for row in db.execute(
            "SELECT route,sha256,format,disposition FROM s69_archive_resource ORDER BY route"
        ):
            route, sha, fmt, state = tuple(row)
            found = resources[route]
            profile = profiles.get(route)
            inventory.append(
                (route, sha, fmt, found["bytes"], found["crc32"], found["state"], state)
            )
            ledger.append(
                (
                    route,
                    sha,
                    fmt,
                    state,
                    profile["rows"] if profile else None,
                    profile["state"] if profile else state,
                    profile["error"] if profile else None,
                )
            )
        write_report(
            OUT / "package_inventory.csv",
            ["route", "sha256", "format", "bytes", "crc32", "capture_status", "classification"],
            inventory,
        )
        fields = [
            "route",
            "sha256",
            "format",
            "classification",
            "structured_rows_in_acq",
            "state",
            "error",
        ]
        write_report(OUT / "row_reconciliation.csv", fields, ledger)
        write_report(
            OUT / "pending_resources.csv",
            fields,
            [r for r in ledger if r[5] not in {"container", "historical_exact_resource", "typed"}],
        )
        save_json(
            OUT / "integration_validation.json",
            {
                "integrity_check": ["ok"],
                "integrity_check_basis": "S67 ran full integrity_check after the last committed integration batch",
                "foreign_key_violations": violations,
                "historical_tables_compared": len(raw_tables),
                "historical_rows_missing_or_changed": differences,
                "replay_new_rows": 0,
                "active_structured_rows_reconciled": payload_rows,
                "package_members": len(resources),
                "package_sha256": original["package_id"],
                "baseline_sha256": digest(BASE),
                "pending_semantic_resources": sum(
                    r[5] not in {"container", "historical_exact_resource", "typed"} for r in ledger
                ),
            },
        )
    destination = SESSION / "master_session69.sqlite"
    if destination.exists():
        raise FileExistsError(destination)
    work.rename(destination)


def prepare(zip_path):
    from zipfile import ZipFile

    from madrid_rehab.acquisition.archive import Limits, inspect_zip
    from madrid_rehab.acquisition.engine import estimate
    from madrid_rehab.session64_master import copy_s63_to_s64
    from madrid_rehab.session65_raw import write_report
    from madrid_rehab.session65_master import save_json

    SESSION.mkdir(mode=0o700, parents=True, exist_ok=True)
    OUT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with ZipFile(zip_path) as archive:
        instructions = archive.read("00_EMPEZAR_AQUI.txt").decode("utf-8-sig")
        declared = json.loads(archive.read("00_INVENTARIO_FUSION.json"))
    (SESSION / "instructions.txt").write_text(instructions, encoding="utf-8")
    manifest = inspect_zip(zip_path, STORE, Limits(expanded=6 * 1024**3, member=2 * 1024**3))
    save_json(SESSION / "manifest.json", manifest)
    original = manifest["resources"]
    by_hash = {(row["sha256"], row["bytes"]) for row in original if row["format"] == "zip"}
    write_report(
        OUT / "manifest_verification.csv",
        ["name", "sha256", "declared_bytes", "classification", "declared_path", "action"],
        [
            (
                row["nombre"],
                row["sha256"],
                row["bytes"],
                "zip_hash_and_bytes_verified"
                if (row["sha256"], row["bytes"]) in by_hash
                else "directory_equivalence_declared_no_original_zip_hash"
                if row.get("equivalencia")
                else "unresolved",
                row["ubicacion_en_paquete"],
                row["accion"],
            )
            for row in declared
        ],
    )
    manifest["resources"] = [
        row
        for row in original
        if "Madrid_Rehab_Fusion_Local.zip" not in "/".join(row["route"])
        and not row["route"][0].startswith("05_HISTORICO")
    ]
    save_json(SESSION / "active_manifest.json", manifest)
    preview = estimate(manifest, STORE, BASE, {})
    preview["historical_members_deferred_to_comparison"] = len(original) - len(
        manifest["resources"]
    )
    save_json(OUT / "preview.json", preview)
    work = SESSION / "working.sqlite"
    if not work.exists():
        copy_s63_to_s64(BASE, work)
        with closing(sqlite3.connect(work)) as db, db:
            db.execute("CREATE TABLE acq_work_origin(base TEXT NOT NULL)")
            db.execute("INSERT INTO acq_work_origin VALUES (?)", (str(BASE),))


def gaps_after():
    from datetime import date

    from madrid_rehab.gap_analysis.model import csv_rows
    from madrid_rehab.gap_analysis.workflow import attachment_config, csv_file, report

    master = SESSION / "master_session69.sqlite"
    if not (OUT / "integration_validation.json").is_file() or not master.is_file():
        raise ValueError("Validate and promote S69 before reporting gaps")
    research = csv_rows(ROOT / "config/gap_municipal_research_session68.csv")
    summary = report(master, OUT, date(2026, 12, 12), attachment_config(None), research)
    old = json.loads((ROOT / "reports/session_68/gap_summary.json").read_bytes())
    common = {
        "communities_without_linked_h": (
            old["community_references_without_h"],
            summary["community_references_without_h"],
        ),
        "grants_municipalities_without_integrated_evidence": (
            old["municipal_coverage"]["grants"],
            summary["municipal_coverage"]["grants"],
        ),
        "ite_municipalities_without_integrated_evidence": (
            old["municipal_coverage"]["ite"],
            summary["municipal_coverage"]["ite"],
        ),
        "acts_without_verified_ndp": (
            old["documentary_acts_without_verified_ndp_in_compared_relations"],
            summary["documentary_acts_without_verified_ndp_in_compared_relations"],
        ),
        "candidate_relationships": (
            old["relationship_review_observations"]["candidate"],
            summary["relationship_review_observations"]["candidate"],
        ),
        "source_pending_register_entries": (
            old["source_pending_register_entries"],
            summary["source_pending_register_entries"],
        ),
    }
    for namespace, metrics in summary["territorial_totals"].items():
        if namespace in old["territorial_totals"]:
            common[f"{namespace}_unreconciled"] = (
                old["territorial_totals"][namespace]["unreconciled"],
                metrics["unreconciled"],
            )
    for role, metrics in summary["professionals"].items():
        common[f"{role}_without_contact"] = (
            old["professionals"][role]["without_any"],
            metrics["without_any"],
        )
    csv_file(
        OUT / "gap_comparison_s66_s69.csv",
        (
            {"metric": key, "S66": a, "S69": b, "delta": b - a}
            for key, (a, b) in sorted(common.items())
        ),
    )


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    args_group = parser.add_mutually_exclusive_group()
    args_group.add_argument("--prepare", type=Path)
    args_group.add_argument("--gaps-after", action="store_true")
    args = parser.parse_args()
    if args.prepare:
        prepare(args.prepare)
    elif args.gaps_after:
        gaps_after()
    else:
        run()
