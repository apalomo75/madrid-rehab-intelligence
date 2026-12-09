"""Reconcile BOTDOT administrative evidence without promoting source assertions."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import sqlite3
import unicodedata
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import urldefrag, urlsplit

from madrid_rehab.bdns import normalize_nif

SCHEMA = """
CREATE TABLE IF NOT EXISTS s65_administrative_observation (
    observation_id TEXT PRIMARY KEY REFERENCES s65_observation(observation_id),
    administrative_kind TEXT NOT NULL,
    fact_key TEXT NOT NULL,
    municipality TEXT,
    municipality_code TEXT,
    published_state TEXT,
    program_or_label TEXT,
    published_address TEXT,
    case_id TEXT,
    published_concession_id TEXT,
    event_date TEXT,
    amount_cents INTEGER CHECK(amount_cents >= 0),
    amount_kind TEXT,
    existing_grant_id TEXT REFERENCES grant_event(id),
    match_status TEXT NOT NULL,
    evidence_level TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS s65_administrative_fact_idx
    ON s65_administrative_observation(fact_key);
CREATE TABLE IF NOT EXISTS s65_community_reference (
    observation_id TEXT PRIMARY KEY REFERENCES s65_observation(observation_id),
    published_identifier TEXT,
    published_name TEXT,
    community_nif TEXT REFERENCES community(nif),
    community_key TEXT,
    published_address TEXT,
    municipality TEXT,
    identity_status TEXT NOT NULL,
    evidence_level TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS s65_documentary_relationship (
    relationship_id TEXT PRIMARY KEY,
    observation_id TEXT NOT NULL REFERENCES s65_observation(observation_id),
    relation_type TEXT NOT NULL,
    subject_key TEXT NOT NULL,
    object_label TEXT NOT NULL,
    relation_status TEXT NOT NULL,
    evidence_level TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS s65_documentary_subject_idx
    ON s65_documentary_relationship(subject_key, relation_type);
CREATE TABLE IF NOT EXISTS s65_action_s64_comparison (
    observation_id TEXT NOT NULL REFERENCES s65_observation(observation_id),
    baseline_table TEXT NOT NULL,
    baseline_record_id TEXT NOT NULL,
    comparison_basis TEXT NOT NULL,
    PRIMARY KEY (observation_id, baseline_table, baseline_record_id, comparison_basis)
);
"""

OFFICIAL_SUFFIXES = (
    "bocm.es",
    "comunidad.madrid",
    "madrid.es",
    "contrataciondelestado.es",
    "infosubvenciones.es",
    "boe.es",
    "leganes.org",
    "ayto-alcala.es",
    "ayto-alcaladehenares.es",
    "coslada.es",
    "ayto-torrejon.es",
    "ayto-getafe.org",
    "ayto-fuenlabrada.es",
    "getafe.es",
    "ayto-mostoles.es",
    "ayto-alcorcon.es",
    "ayto-sanfernando.com",
    "emvialsa.org",
)
COMMUNITY_MARKER = re.compile(
    r"^(?:comunidad (?:de )?(?:propietarios|prop)|cdad (?:de )?prop|"
    r"c p|com prop|comun prop|comunidad vecinos|cdad propietarios)\b"
)
IDENTIFIER_FIELDS = ("nif_comunidad_publicado", "nif_h_publicado", "nif_h")
ADDRESS_FIELDS = (
    "direccion_publicada",
    "direccion_o_regla",
    "direccion",
    "direccion_original",
)
ACT_TYPES = {
    "obra_rehabilitacion",
    "obra_ascensor",
    "obra_publica",
    "reparacion_emergencia",
    "orden_ejecucion_estructural",
    "orden_conservacion",
    "demolicion_emergencia",
    "obra_emergencia",
    "rehabilitacion_stock_publico",
    "proyecto_rehabilitacion",
    "proyecto_equipamiento",
    "proyecto_municipal",
    "proyecto_tecnico",
    "proyecto_urbanizacion",
    "urbanizacion_contexto",
    "regenera_obra_publica_en_ejecucion",
    "regenera_obra_publica_prevision",
    "rehabilitacion_equipamiento_publico",
    "conservacion_de_edificio",
}
LICENSE_TYPES = {
    "licencias",
    "licencia_residencial",
    "licencia_rehabilitacion",
    "declaracion_responsable_residencial",
}
PROJECT_TYPES = {
    "contrato_obra",
    "contrato_tecnico",
    "contrato_emergencia",
    "contrato_emergencia_consolidacion",
    "contrato_asistencia_rehabilitacion",
    "contrato_gestion_rehabilitacion",
    "licitacion_rehabilitacion_patrimonio",
}
EXCLUDED_PATHS = ("Por_municipio/", "Por_distrito/", "Revisar_primero")
AWARD_PREFIX = ("concesion", "concesiones")
GRANT_TYPES = {
    "ayudas",
    "ayuda",
    "subvencion",
    "ayuda_municipal_obra",
    "ascensores_ayuda",
    "ayuda_habitabilidad",
    "solicitud_inmueble_arrur",
}


def clean(value: str | None) -> str:
    return str(value or "").strip()


def first(row: dict, *fields: str) -> str:
    return next((clean(row.get(field)) for field in fields if clean(row.get(field))), "")


def normalized(value: str) -> str:
    ascii_text = "".join(
        char
        for char in unicodedata.normalize("NFKD", value.casefold())
        if not unicodedata.combining(char)
    )
    return " ".join(re.findall(r"[a-z0-9]+", ascii_text))


def doc_url(value: str) -> str:
    try:
        # Keep query parameters. They can identify different publications.
        return urldefrag(value)[0]
    except ValueError:
        return value


def official(value: str) -> bool:
    try:
        host = urlsplit(value).hostname or ""
    except ValueError:
        return False
    return any(host == suffix or host.endswith(f".{suffix}") for suffix in OFFICIAL_SUFFIXES)


def key(prefix: str, *parts: str) -> str:
    return prefix + ":" + hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def checked_date(value: str) -> str | None:
    try:
        return date.fromisoformat(value).isoformat()
    except ValueError:
        return None


def checked_amount(value: str) -> int | None:
    value = value.strip().replace("\u00a0", "").replace(" ", "").removesuffix("€")
    if "," in value:
        if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:\.[0-9]{3})+),[0-9]{1,2}", value):
            return None
        value = value.replace(".", "").replace(",", ".")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", value):
        return None
    cents = int(Decimal(value) * 100)
    return cents if cents < 2**63 else None


def community_ref_key(name: str, municipality: str, address: str) -> str | None:
    label = normalized(name)
    if not label or not municipality or not COMMUNITY_MARKER.match(label):
        return None
    distinction = COMMUNITY_MARKER.sub("", label).strip()
    if not (distinction or address):
        return None
    return key("community-reference", normalized(municipality), distinction, normalized(address))


def classify(kind: str, status: str, path: str) -> str | None:
    simple = kind.replace(" ", "_")
    if Path(path).name == "Planificacion_Madrid_2027.csv":
        return "budget_proposal_or_phase"
    if Path(path).name == "Evidencias_e_hitos_442.csv":
        return "historical_case_milestone"
    if kind == "registro_municipal_contrato":
        return "contract_observation"
    if kind in LICENSE_TYPES or status.startswith("licencia") or "demanial" in status:
        return "license_or_demanial_act"
    if kind.startswith(AWARD_PREFIX) and kind not in {"concesion_demanial_no_subvencion"}:
        return "aid_aggregate" if "agregada" in kind else "aid_observation"
    if kind in GRANT_TYPES:
        return "aid_aggregate" if "agregada" in status else "aid_observation"
    if kind in ACT_TYPES:
        return "work_or_administrative_action"
    if kind in PROJECT_TYPES:
        return "contract_observation"
    if simple.startswith(("ite", "iee", "inspeccion", "subsanacion_ite")):
        return "inspection_or_obligation"
    if any(fragment in simple for fragment in ("delimitacion", "elegibilidad", "perimetro")):
        return "territorial_scope"
    if simple.startswith(("errp_hito", "adenda", "hito_financiacion", "estado_ejecucion")):
        return "programme_milestone"
    if simple.startswith(("plan", "programa", "regenera", "convocatoria", "planeamiento")):
        return "planning_or_programme"
    return None


def write_report(path: Path, fields: tuple[str, ...], rows) -> None:
    with path.open("w", encoding="utf-8", newline="") as out:
        path.chmod(0o600)
        writer = csv.writer(out)
        writer.writerow(fields)
        writer.writerows(rows)


def select_rows(db: sqlite3.Connection):
    for row in db.execute(
        """
        SELECT o.observation_id, o.locator, o.payload_json, o.source_url,
               o.source_record_id, r.lot, r.path
        FROM s65_observation o JOIN s65_resource r USING (resource_id)
        WHERE lower(r.path) LIKE '%.csv'
          AND o.category IN ('documentary_observation', 'professional_source',
                             'historical_enrichment', 'planning_context')
        ORDER BY r.lot, r.path, o.locator, o.observation_id
        """
    ):
        oid, locator, payload, source, source_id, lot, path = row
        if not any(prefix in path for prefix in EXCLUDED_PATHS):
            yield oid, locator, json.loads(payload), source or "", source_id, lot, path


def baseline_no_nif(db: sqlite3.Connection) -> set[str]:
    queries = (
        "SELECT name_as_published, municipality, address_as_published FROM session63_community_reference WHERE nif_h IS NULL",
        "SELECT beneficiary_name, municipality, address FROM session62_community_reference WHERE beneficiary_nif IS NULL",
        "SELECT name, municipality, address FROM session61_community_reference WHERE nif IS NULL",
        "SELECT name, municipality, address FROM session60_community_reference WHERE nif IS NULL",
    )
    return {
        identity
        for query in queries
        for name, municipality, address in db.execute(query)
        if (identity := community_ref_key(name or "", municipality or "", address or ""))
    }


def baseline_grants(db: sqlite3.Connection):
    source_ids: dict[str, set[str]] = defaultdict(set)
    signatures: dict[tuple[str, int, str], set[str]] = defaultdict(set)
    cases: dict[tuple[str, str], set[str]] = defaultdict(set)
    for grant_id, source_id, nif, amount, day in db.execute(
        "SELECT grant_id, source_id, nif, amount_cents, granted_on FROM grant_observation"
    ):
        source_ids[source_id].add(grant_id)
        if grant_id.startswith("bdns:"):
            source_ids[grant_id.removeprefix("bdns:")].add(grant_id)
        if nif and amount is not None and day:
            signatures[nif, amount, day].add(grant_id)
    for case, url, grant_id in db.execute(
        """SELECT case_id, source_url, canonical_concession_id
           FROM session64_award_observation
           WHERE case_id IS NOT NULL AND canonical_concession_id IS NOT NULL"""
    ):
        canon = grant_id if grant_id.startswith("bdns:") else f"bdns:{grant_id}"
        if canon in source_ids.get(canon.removeprefix("bdns:"), ()):
            cases[doc_url(url), normalized(case)].add(canon)
    return source_ids, signatures, cases


def award_match(indexes, published_id, url, case, nif, amount, day):
    source_ids, signatures, cases = indexes
    same_id = source_ids.get(published_id, ()) if published_id else ()
    same_case = cases.get((doc_url(url), normalized(case)), ()) if case else ()
    same_fields = (
        signatures.get((nif, amount, day), ()) if nif and amount is not None and day else ()
    )
    matches = set(same_id) | set(same_case) | set(same_fields)
    if len(matches) > 1:
        return None, "ambiguous_s64"
    if not matches:
        return None, "unreconciled_source_observation"
    method = (
        "published_id_s64"
        if same_id
        else "document_case_s64"
        if same_case
        else "unique_h_amount_date_candidate_s64"
    )
    return matches.pop(), method


def baseline_actions(db: sqlite3.Connection) -> dict:
    """Index document-specific project statements and Madrid's contract registry IDs."""
    index = defaultdict(set)
    for source, source_id, kind, url, payload in db.execute(
        """SELECT source, source_id, record_type, url, payload_json FROM observation
           WHERE record_type IN ('project_address', 'project_evidence', 'professional_project')"""
    ):
        row = json.loads(payload)
        document = doc_url(url)
        baseline = ("observation", f"{source}/{source_id}/{kind}")
        references = (source_id, first(row, "expediente", "case_id", "contract_reference"))
        for reference in references:
            if reference:
                index["reference", document, normalized(reference)].add(baseline)
        if address := first(row, "address", "work_address"):
            index["address", document, normalized(address)].add(baseline)
    for source_id, url, reference in db.execute(
        "SELECT contract_observation_id, source_url, contract_reference FROM session59_contract_observation"
    ):
        if reference and "datos.madrid.es/dataset/216876-0-contratos-actividad/" in url:
            index["registry", "Madrid", reference].add(
                ("session59_contract_observation", source_id)
            )
    return index


def action_matches(index, row, source, source_id, address):
    """Return overlaps in documentary references, never physical project matches."""
    output = set()
    document = doc_url(source)
    case = first(row, "expediente", "expediente_o_id", "expediente_actuacion")
    for reference in (source_id, case):
        if reference:
            output.update(
                (*match, "same_document_and_reference")
                for match in index.get(("reference", document, normalized(reference)), ())
            )
    if address and re.search(r"\d", address):
        output.update(
            (*match, "same_document_and_published_address")
            for match in index.get(("address", document, normalized(address)), ())
        )
    if "datos.madrid.es/dataset/216876-0-contratos-actividad/" in source:
        locator = first(row, "localizador_fuente")
        if reference := re.match(r"registro (\d+);", locator):
            output.update(
                (*match, "same_madrid_contract_registry_id")
                for match in index.get(("registry", "Madrid", reference[1]), ())
            )
    return sorted(output)


def relationship(
    db: sqlite3.Connection,
    oid: str,
    kind: str,
    subject: str,
    target: str,
    status: str,
    evidence: str,
) -> None:
    if subject and target:
        db.execute(
            "INSERT OR IGNORE INTO s65_documentary_relationship VALUES (?, ?, ?, ?, ?, ?, ?)",
            (
                key("relation", oid, kind, subject, target),
                oid,
                kind,
                subject,
                target,
                status,
                evidence,
            ),
        )


def published_community_name(row: dict, kind: str) -> str:
    candidate = first(row, "beneficiario_literal_bdns", "beneficiario_literal")
    if candidate:
        return candidate
    literal = first(row, "entidad", "entidad_o_programa")
    if kind == "comunidad" or COMMUNITY_MARKER.match(normalized(literal)):
        return literal
    return ""


def reference_community(
    db,
    oid,
    nif,
    published_id,
    name,
    address,
    municipality,
    is_official,
    is_baseline=False,
):
    ref_key = community_ref_key(name, municipality, address) if not published_id else None
    if not (published_id or name):
        return None, None
    if nif and (is_baseline or is_official):
        # The source supplies the legal identifier. Where no name was published, use
        # the identifier as the display fallback required by the existing schema.
        db.execute("INSERT OR IGNORE INTO community VALUES (?, ?)", (nif, name or nif))
        status = "valid_h_sourced"
        evidence = "A" if is_official else "C"
    elif published_id:
        status = (
            "valid_h_document_unverified"
            if nif
            else "other_corporate_type"
            if normalize_nif(published_id)
            else "invalid_published_nif"
        )
        evidence = "D"
    else:
        status = "named_community_no_nif_reference" if ref_key else "indeterminate_no_nif"
        evidence = "B" if ref_key and is_official else "D"
    db.execute(
        "INSERT OR IGNORE INTO s65_community_reference VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            oid,
            published_id or None,
            name or None,
            nif if status == "valid_h_sourced" else None,
            ref_key,
            address or None,
            municipality or None,
            status,
            evidence,
        ),
    )
    return status, ref_key


def import_administrative(db: sqlite3.Connection, reports: Path) -> dict:
    """Load private evidence into typed tables and reconcile exact S64 identifiers."""
    for statement in SCHEMA.split(";"):
        if statement.strip():
            db.execute(statement)
    # S65-owned canonical H rows are marked through their references on replay.
    db.execute(
        """CREATE TABLE IF NOT EXISTS s65_new_community (
               nif TEXT PRIMARY KEY REFERENCES community(nif),
               first_observation_id TEXT NOT NULL REFERENCES s65_observation(observation_id)
           )"""
    )
    old_nifs = {
        nif
        for (nif,) in db.execute(
            "SELECT nif FROM community EXCEPT SELECT nif FROM s65_new_community"
        )
    }
    old_refs = baseline_no_nif(db)
    grant_index = baseline_grants(db)
    action_index = baseline_actions(db)
    duplicate_references: Counter = Counter()
    control_issues: Counter = Counter()
    for oid, _locator, row, source, source_id, lot, path in select_rows(db):
        kind = normalized(first(row, "tipo")).replace(" ", "_")
        if (
            lot == "ACQUISITION"
            and first(row, "familia_fuente") == "Ayuntamiento Madrid contratación"
        ):
            kind = "registro_municipal_contrato"
        raw_status = first(row, "estado", "hito", "estado_fuente")
        status = normalized(raw_status).replace(" ", "_")
        admin_kind = classify(kind, status, path)
        source = (
            first(row, "fuente_url", "url", "fuente_actuacion", "url_prueba", "fuente") or source
        )
        if not source.startswith(("https://", "http://")):
            continue
        name = published_community_name(row, kind)
        municipality = first(row, "municipio")
        municipality_code = first(row, "codigo_ine", "municipio_ine", "ine")
        published_id = first(row, *IDENTIFIER_FIELDS)
        address = first(row, *ADDRESS_FIELDS, "direccion_actuacion")
        valid_id = normalize_nif(published_id) if published_id else None
        nif = valid_id if valid_id and valid_id.startswith("H") else None
        is_official = official(source)
        known_before = nif and db.execute("SELECT 1 FROM community WHERE nif=?", (nif,)).fetchone()
        community_status, ref_key = reference_community(
            db, oid, nif, published_id, name, address, municipality, is_official, nif in old_nifs
        )
        if community_status == "valid_h_sourced" and not known_before:
            db.execute("INSERT OR IGNORE INTO s65_new_community VALUES (?, ?)", (nif, oid))

        if ref_key and ref_key in old_refs:
            duplicate_references["exact_named_no_nif_s64_source_refs"] += 1
        if community_status == "valid_h_sourced" and nif in old_nifs:
            duplicate_references["valid_h_s64_observations"] += 1

        if admin_kind:
            insert_administrative(
                db,
                oid,
                row,
                source,
                municipality,
                municipality_code,
                address,
                admin_kind,
                kind,
                status,
                raw_status,
                nif,
                ref_key,
                grant_index,
                control_issues,
            )
        if admin_kind in {
            "work_or_administrative_action",
            "contract_observation",
            "license_or_demanial_act",
            "historical_case_milestone",
        } or first(row, "direccion_actuacion"):
            db.executemany(
                "INSERT OR IGNORE INTO s65_action_s64_comparison VALUES (?, ?, ?, ?)",
                (
                    (oid, *match)
                    for match in action_matches(action_index, row, source, source_id, address)
                ),
            )
        professional_case_link(db, oid, row, path, source)

    return administration_reports(
        db, reports, old_nifs, old_refs, duplicate_references, control_issues
    )


def insert_administrative(
    db,
    oid,
    row,
    source,
    municipality,
    municipality_code,
    address,
    admin_kind,
    kind,
    status,
    raw_status,
    nif,
    ref_key,
    grant_index,
    control_issues,
):
    case = first(row, "expediente", "expediente_o_id", "expediente_o_registro")
    program = first(row, "programa", "entidad_o_programa", "entidad")
    published_id = first(row, "id_concesion_bdns")
    raw_date = first(
        row,
        "fecha_acto",
        "fecha_acto_o_evidencia",
        "fecha",
        "fecha_evidencia",
        "fecha_fuente",
        "fecha_hito",
    )
    day = checked_date(raw_date) if raw_date else None
    if raw_date and day is None:
        control_issues["non_iso_or_non_exact_dates_preserved_in_raw"] += 1
    raw_amount = first(
        row,
        "importe_concedido_eur",
        "importe_ayuda_eur",
        "subvencion_eur",
        "importe_eur",
        "ayuda_eur",
        "credito_presupuestario_programa_eur",
    )
    approved_state = status.startswith(("concesion_", "concesiones_", "concedida"))
    amount = checked_amount(raw_amount) if raw_amount else None
    if raw_amount and amount is None:
        control_issues["invalid_or_non_exact_amounts_preserved_in_raw"] += 1
    amount_kind = None
    if amount is not None:
        if admin_kind == "aid_observation" and first(row, "tipo_importe") == "importe_previo_anulado":
            amount_kind = "annulled_prior_grant_amount_as_reported"
        elif admin_kind == "aid_observation" and (
            approved_state
            or first(row, "importe_concedido_eur", "importe_ayuda_eur", "subvencion_eur")
        ):
            amount_kind = "grant_amount_as_reported"
        elif admin_kind == "budget_proposal_or_phase":
            amount_kind = first(row, "tipo_importe") or "budget_amount_as_reported"
        elif admin_kind == "planning_or_programme" and first(
            row, "credito_presupuestario_programa_eur"
        ):
            amount_kind = "programme_budget_as_reported"
        else:
            amount_kind = "source_reported_amount_unclassified"

    grant_id, match_status = None, "outside_award_comparison"
    if admin_kind == "aid_observation" and approved_state:
        grant_id, match_status = award_match(
            grant_index, published_id, source, case, nif, amount, day
        )
    host = urlsplit(source).hostname or ""
    if published_id and admin_kind == "aid_observation":
        identity = key(
            "published-concession-act", host, normalized(published_id), status, day or ""
        )
    elif case and admin_kind != "inspection_or_obligation":
        identity = key(
            "document-case-act",
            admin_kind,
            normalized(municipality),
            doc_url(source),
            normalized(case),
            kind,
            status,
            day or "",
            normalized(address),
            nif or "",
            first(row, "id_prioritario"),
        )
    else:
        identity = key(
            "document-fact",
            admin_kind,
            kind,
            doc_url(source),
            normalized(municipality),
            normalized(address),
            normalized(program),
            first(row, "localizador"),
            status,
            day or "",
            nif or "",
        )
    evidence = "B" if official(source) else "C"
    db.execute(
        """INSERT OR IGNORE INTO s65_administrative_observation
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            oid,
            admin_kind,
            identity,
            municipality or None,
            municipality_code or None,
            raw_status or None,
            program or None,
            address or None,
            case or None,
            published_id or None,
            day,
            amount,
            amount_kind,
            grant_id,
            match_status,
            evidence,
        ),
    )
    if admin_kind == "aid_observation" and (nif or ref_key):
        has_community = (
            nif
            and db.execute(
                "SELECT 1 FROM s65_community_reference WHERE observation_id=? AND community_nif=?",
                (oid, nif),
            ).fetchone()
        )
        relationship(
            db,
            oid,
            "published_community_on_aid_or_application",
            nif if has_community else ref_key,
            identity,
            "documented_source_assertion"
            if has_community and official(source)
            else "reference_only",
            evidence,
        )
    target = f"{municipality} / {address}" if municipality and address else ""
    if (
        admin_kind
        in {"work_or_administrative_action", "contract_observation", "license_or_demanial_act"}
        and target
        and (case or official(source))
    ):
        relationship(
            db,
            oid,
            "act_to_published_address",
            identity,
            target,
            "documented_source_assertion" if official(source) else "reference_only",
            evidence,
        )
    if admin_kind == "territorial_scope" and target and official(source):
        relationship(
            db,
            oid,
            "programme_to_published_scope_address",
            identity,
            target,
            "historical_scope_only",
            evidence,
        )
    if kind == "registro_municipal_contrato" and case and official(source):
        relationship(
            db,
            oid,
            "published_contractor_to_contract",
            first(row, "nif_corporativo", "entidad"),
            case,
            "documented_source_assertion",
            evidence,
        )


def professional_case_link(db, oid, row, path, source) -> None:
    if Path(path).name == "03_Referencias_en_casos_prioritarios.csv":
        name = first(row, "entidad")
        project_ref = first(row, "direccion")
        published_link = first(row, "tipo_vinculo")
        relationship(
            db,
            oid,
            "professional_to_claimed_project_address",
            name,
            project_ref,
            "declared_first_party",
            "C",
        )
        if "no_mismo_expediente" in published_link:
            relationship(
                db,
                oid,
                "professional_case_address_overlap",
                name,
                first(row, "expediente_cartera"),
                "candidate_same_address_only",
                "D",
            )
    elif first(row, "objeto_actuacion", "direccion_actuacion"):
        name = first(row, "entidad")
        project_ref = first(
            row, "expediente_o_registro", "expediente_actuacion", "direccion_actuacion"
        )
        descriptor = normalized(first(row, "vinculo", "carril"))
        if project_ref and any(term in descriptor for term in ("actuacion", "obra", "contrato")):
            is_official = official(source)
            declared = bool(
                first(row, "web", "web_empresa")
                and urlsplit(first(row, "web", "web_empresa")).hostname == urlsplit(source).hostname
            )
            relationship(
                db,
                oid,
                "professional_to_published_project_reference",
                name,
                project_ref,
                "documented_source_assertion"
                if is_official
                else "declared_first_party"
                if declared
                else "documentary_indirect",
                "B" if is_official else "C",
            )


CATEGORY_ROWS = (
    (
        "Hitos y contraste de expedientes de la cartera histórica",
        "historical_case_milestone",
        "Evidencias_e_hitos_442.csv",
        "ID prioritario, expediente, fase, importe, prueba",
        "Expediente, documento y fecha; conservar el identificador de cartera",
        "session64_award_observation",
        "Actas y resoluciones originales para corroborar fase o pago",
    ),
    (
        "Obligación ITE/IEE; resultados solo si se publican",
        "inspection_or_obligation",
        "Listados ITE cierre, ampliación y padrones Sur/Capital Sur/Este",
        "portal, año/plazo, fuente, acto, ordinal, tipo de obligación",
        "Documento y localizador; dirección y año",
        "observation / property",
        "Padrones y anexos oficiales; versionar obligaciones y resultados por separado",
    ),
    (
        "Ámbitos, delimitaciones y perímetros históricos",
        "territorial_scope",
        "Ambitos; Programas_y_delimitaciones; APIRU; ERRP",
        "programa, acto, perímetro, portal publicado, vigencia histórica",
        "Identificador/norma y publicación; portal cuando figura",
        "session53_area / session57_territorial_indicator",
        "Capas oficiales APIRU y acuerdos ERRP; no trasladar elegibilidad a concesión",
    ),
    (
        "Hitos de programa y adendas",
        "programme_milestone",
        "Programas_y_delimitaciones Este; Tercer barrido",
        "fase, fecha, referencia, plazo, ámbito",
        "Programa, instrumento y fecha",
        "session64_award_observation para observaciones individualizadas",
        "Convenios y adendas originales; no repartir hitos institucionales entre beneficiarios",
    ),
    (
        "Planeamiento, instrumentos y programas",
        "planning_or_programme",
        "Barridos históricos, Contexto_supramunicipal y lotes territoriales",
        "instrumento, estado, publicación, ámbito",
        "Ámbito, documento y acto",
        "observation / session53_area",
        "Sedes municipales, BOCM y documentación de planeamiento",
    ),
    (
        "Propuestas presupuestarias y fases 2027",
        "budget_proposal_or_phase",
        "Planificacion_Madrid_2027.csv",
        "programa, ejercicio, tipo de importe, estado, solicitud, fuente",
        "ID de fila BOTDOT y documento de anuncio",
        "Nuevo tipo de observación S65",
        "BOAM, presupuesto definitivo y convocatoria posterior; distinguir anualidades",
    ),
    (
        "Actuaciones, órdenes y obras con fase literal",
        "work_or_administrative_action",
        "Actuaciones_documentadas; Ordenes_previas_enriquecidas; barridos",
        "expediente, acto, dirección, fecha, fase",
        "Expediente con autoridad y ámbito, o documento y localizador",
        "project / commercial_entity_project_observation",
        "Resoluciones, actas, órdenes y certificados de recepción cuando públicos",
    ),
    (
        "Licencias, declaraciones y ocupación demanial",
        "license_or_demanial_act",
        "Tercer barrido; Licencias_de_accesibilidad; Ayudas Sur",
        "tipo de licencia, estado, expediente, NIF comunitario si figura, dirección, fecha",
        "Expediente con autoridad y ámbito",
        "observation / property",
        "Geoportal, actos municipales; licencia no acredita ejecución",
    ),
    (
        "Contratos y encargos de emergencia",
        "contract_observation",
        "Barridos y cierre zonal",
        "expediente, adjudicación/fase, objeto, fecha, alcance",
        "Expediente y órgano",
        "session59_contract_observation",
        "PCSP y Contratos Públicos CAM; diferenciar contrato, liquidación y terminación",
    ),
    (
        "Ayudas y solicitudes en distintas fases",
        "aid_observation",
        "Ayudas Sur, Capital Sur, Este; barridos y enriquecimientos",
        "programa, expediente, identificador publicado, acto, beneficiario, importe, fecha",
        "Concesión oficial o expediente documental; estados separados",
        "grant_event / session64_award_observation",
        "SNPSAP y anexos; ordenar revisiones sin sumarlas",
    ),
    (
        "Concesiones y dotaciones agregadas",
        "aid_aggregate",
        "Cierre zonal y segundo barrido",
        "programa, ámbito, importe, estado",
        "Publicación y ámbito",
        "session57_territorial_indicator",
        "Informes de programa originales; no deducir importes individuales",
    ),
)

RESOURCE_CATEGORIES = (
    (
        "Parque BU multivivienda y portales AD",
        (
            "Parque_catastral_BU_multivivienda.csv",
            "Portales_AD_de_parque_multivivienda.csv",
            "Portales_AD_multivivienda.csv",
        ),
        "INE, RC14, fecha, indicador BU, ID INSPIRE y dirección",
        "Tipo + identificador INSPIRE y versión; RC14 no es identificador físico BU",
        "property / productos catastrales",
        "Catastro INSPIRE y cotejo con las descargas originales",
    ),
    (
        "Portales, secciones censales y barrios",
        (
            "Portales_secciones_y_barrios.csv",
            "Enlaces_portal_seccion_este.csv",
            "Portales_CADMA_cuatro_distritos.csv",
        ),
        "portal AD/NDP, sección, barrio, geometría-fuente, estado del cruce",
        "ID portal + versión de fuente; sección y barrio mantienen su ámbito",
        "property / session57_territorial_indicator",
        "INE, CADMA y cartografía municipal",
    ),
    (
        "Histórico CEEE y cruces etiquetados con Catastro",
        (
            "CEE_historicos_incrementales.csv",
            "Enlaces_CEE_previos_con_Catastro.csv",
            "Enlaces_CADMA_RC14_BU_CEE.csv",
        ),
        "id CEEE, fecha, RC14, NDP, método y fuente",
        "ID certificado + versión; puente independiente; conservar ámbito",
        "observation / productos CEEE y catastrales previos",
        "Registro CEEE autonómico y correspondencias documentales",
    ),
    (
        "Indicadores agregados del parque",
        (
            "Parque_por_barrio_IECM_2023.csv",
            "Parque_por_municipio_IECM_2023.csv",
            "Resumen_barrios_Getafe.csv",
            "Resumen_secciones_censales.csv",
            "Resumen_secciones_este.csv",
            "Senales_por_seccion_y_barrio.csv",
        ),
        "territorio, año, antigüedad y tamaño",
        "territorio + año + indicador",
        "session57_territorial_indicator",
        "IECM y ficheros geométricos oficiales; no descender a edificio",
    ),
    (
        "Referencias profesionales en casos priorizados",
        ("03_Referencias_en_casos_prioritarios.csv",),
        "rol, dirección, expediente de cartera, fuente profesional, tipo de vínculo",
        "fuente profesional y objeto; coincidencia de dirección queda como candidata",
        "session64_relationship_observation",
        "Carteras de primera parte contrastadas con resoluciones",
    ),
    (
        "Enriquecimiento de observaciones priorizadas",
        (
            "Madrid_Rehab_442_enriquecidos.csv",
            "Evidencias_e_hitos_442.csv",
            "Coste_protegible_y_ayudas.csv",
        ),
        "ID prioritario, fecha/hito, pruebas, coste, importe, nivel geográfico",
        "ID prioritario documental, tipo de hito y URL; las vistas se solapan",
        "session64_award_observation / observation",
        "Anexos individualizados y cronología municipal",
    ),
    (
        "Registros de roles auxiliares y directorio multirrol",
        ("Directorio_por_rol.csv",),
        "ID BOTDOT, rol, NIF si consta, fuente, sede, actividad, contacto profesional",
        "rol + ID local; comparar identidad corporativa en el conjunto",
        "commercial_entity / commercial_entity_specialty",
        "Registros de ascensores, sujetos CAE y sitios profesionales",
    ),
)


def category_report(db: sqlite3.Connection, reports: Path) -> int:
    result = []
    for label, kind, files, fields, ids, mapping, opportunity in CATEGORY_ROWS:
        count = db.execute(
            "SELECT count(*) FROM s65_administrative_observation WHERE administrative_kind=?",
            (kind,),
        ).fetchone()[0]
        if count:
            result.append((label, count, files, fields, ids, mapping, opportunity))
    for label, names, fields, ids, mapping, opportunity in RESOURCE_CATEGORIES:
        count = db.execute(
            "SELECT count(*) FROM s65_observation JOIN s65_resource USING(resource_id) WHERE "
            + " OR ".join("path LIKE ?" for _ in names),
            tuple(f"%{name}" for name in names),
        ).fetchone()[0]
        if count:
            result.append((label, count, " | ".join(names), fields, ids, mapping, opportunity))
    write_report(
        reports / "new_data_categories.csv",
        (
            "category",
            "representative_source_rows",
            "resources",
            "fields",
            "identity",
            "mapping_to_existing_model",
            "source_opportunity",
        ),
        result,
    )
    return len(result)


def administration_reports(db, reports, old_nifs, old_refs, duplicate_references, control_issues):
    write_report(
        reports / "action_reconciliation.csv",
        ("lot", "file", "record", "source_url", "baseline_table", "baseline_id", "basis"),
        db.execute(
            """SELECT r.lot,r.path,o.locator,o.source_url,c.baseline_table,c.baseline_record_id,
                      c.comparison_basis
               FROM s65_action_s64_comparison c JOIN s65_observation o USING(observation_id)
               JOIN s65_resource r USING(resource_id) ORDER BY 1,2,3,5,6,7"""
        ),
    )
    write_report(
        reports / "new_communities.csv",
        (
            "lot",
            "file",
            "locator",
            "source_url",
            "identity_class",
            "published_identifier",
            "community_nif",
            "published_name",
            "municipality",
            "published_address",
            "evidence_level",
            "community_key",
            "reconciliation",
        ),
        db.execute(
            """SELECT r.lot, r.path, o.locator, o.source_url, c.identity_status,
                      c.published_identifier, c.community_nif, c.published_name,
                      c.municipality, c.published_address, c.evidence_level, c.community_key,
                      CASE WHEN n.first_observation_id=c.observation_id THEN 'new_H_identity'
                           WHEN n.nif IS NOT NULL THEN 'same_new_H_identity'
                           WHEN c.community_nif IS NOT NULL THEN 'existing_H_identity'
                           ELSE 'reference_only' END
               FROM s65_community_reference c
               JOIN s65_observation o USING(observation_id) JOIN s65_resource r USING(resource_id)
               LEFT JOIN s65_new_community n ON n.nif=c.community_nif
               ORDER BY r.lot, r.path, o.locator"""
        ),
    )
    write_report(
        reports / "new_grants.csv",
        (
            "lot",
            "file",
            "locator",
            "source_url",
            "observation_id",
            "fact_key",
            "kind",
            "published_state",
            "program",
            "case_id",
            "published_concession_id",
            "event_date",
            "amount_cents",
            "amount_kind",
            "existing_grant_id",
            "match_status",
        ),
        db.execute(
            """SELECT r.lot, r.path, o.locator, o.source_url, a.observation_id, a.fact_key,
                      a.administrative_kind, a.published_state, a.program_or_label, a.case_id,
                      a.published_concession_id, a.event_date, a.amount_cents,
                      a.amount_kind, a.existing_grant_id, a.match_status
               FROM s65_administrative_observation a
               JOIN s65_observation o USING(observation_id) JOIN s65_resource r USING(resource_id)
               WHERE a.administrative_kind IN ('aid_observation','aid_aggregate')
               ORDER BY r.lot, r.path, o.locator"""
        ),
    )
    write_report(
        reports / "new_relationships.csv",
        (
            "lot",
            "file",
            "locator",
            "source_url",
            "relationship_id",
            "relation_type",
            "subject_key",
            "object_label",
            "relation_status",
            "evidence_level",
        ),
        db.execute(
            """SELECT r.lot, r.path, o.locator, o.source_url, d.relationship_id,
                      d.relation_type, d.subject_key, d.object_label, d.relation_status, d.evidence_level
               FROM s65_documentary_relationship d JOIN s65_observation o USING(observation_id)
               JOIN s65_resource r USING(resource_id) ORDER BY r.lot, r.path, o.locator, d.relation_type"""
        ),
    )

    def count(query):
        return db.execute(query).fetchone()[0]

    def origin_counts(table, condition, measure="count(*)"):
        counts = dict.fromkeys(("ZIP", "acquisition"), 0)
        counts.update(
            db.execute(
                f"""SELECT CASE WHEN r.lot='ACQUISITION' THEN 'acquisition' ELSE 'ZIP' END,
                       {measure}
                FROM {table} t JOIN s65_observation o USING(observation_id)
                JOIN s65_resource r USING(resource_id) WHERE {condition} GROUP BY 1"""
            )
        )
        return counts

    h_rows = origin_counts("s65_community_reference", "upper(published_identifier) LIKE 'H%'")
    no_nif_rows = origin_counts("s65_community_reference", "published_identifier IS NULL")
    award_rows = origin_counts(
        "s65_administrative_observation", "administrative_kind='aid_observation'"
    )
    award_keys = origin_counts(
        "s65_administrative_observation",
        "administrative_kind='aid_observation'",
        "count(DISTINCT fact_key)",
    )
    action_rows = origin_counts(
        "s65_administrative_observation", "administrative_kind='work_or_administrative_action'"
    )
    action_keys = origin_counts(
        "s65_administrative_observation",
        "administrative_kind='work_or_administrative_action'",
        "count(DISTINCT fact_key)",
    )
    new_refs = {
        ref
        for (ref,) in db.execute(
            "SELECT DISTINCT community_key FROM s65_community_reference WHERE community_key IS NOT NULL"
        )
    }
    write_report(
        reports / "administrative_results_by_batch.csv",
        (
            "lot",
            "kind",
            "observations",
            "distinct_documentary_facts",
            "existing_grant_candidates",
            "documentary_overlap_with_s64",
        ),
        db.execute(
            """SELECT r.lot,a.administrative_kind,count(*),count(DISTINCT a.fact_key),
                      count(a.existing_grant_id),sum(EXISTS(
                          SELECT 1 FROM s65_action_s64_comparison c
                          WHERE c.observation_id=a.observation_id))
               FROM s65_administrative_observation a JOIN s65_observation o USING(observation_id)
               JOIN s65_resource r USING(resource_id) GROUP BY 1,2 ORDER BY 1,2"""
        ),
    )
    categories = category_report(db, reports)
    return {
        "communities_h": {
            "S64": len(old_nifs),
            "ZIP_bruto": h_rows["ZIP"],
            "acquisition_rows": h_rows["acquisition"],
            "identities_distinguishable": count(
                "SELECT count(DISTINCT community_nif) FROM s65_community_reference"
            ),
            "existing_distinct": count(
                "SELECT count(DISTINCT community_nif) FROM s65_community_reference "
                "WHERE community_nif NOT IN (SELECT nif FROM s65_new_community)"
            ),
            "new_net": count("SELECT count(*) FROM s65_new_community"),
            "S65": count("SELECT count(*) FROM community"),
        },
        "communities_without_nif_named_documentary_references": {
            "S64": len(old_refs),
            "ZIP_bruto": no_nif_rows["ZIP"],
            "acquisition_rows": no_nif_rows["acquisition"],
            "identities_distinguishable": None,
            "ZIP_distinct_literal_reference_keys": len(new_refs),
            "new_net_canonical": 0,
            "new_net_literal_reference_keys": len(new_refs - old_refs),
            "S65_literal_reference_keys": len(new_refs | old_refs),
        },
        "grants": {
            "S64": count("SELECT count(*) FROM grant_event"),
            "ZIP_bruto": award_rows["ZIP"],
            "acquisition_rows": award_rows["acquisition"],
            "ZIP_distinct_fact_keys": award_keys["ZIP"],
            "acquisition_distinct_fact_keys": award_keys["acquisition"],
            "new_net_canonical": 0,
            "S65": count("SELECT count(*) FROM grant_event"),
        },
        "documented_acts_and_works": {
            "S64_project_table": count("SELECT count(*) FROM project"),
            "ZIP_bruto": action_rows["ZIP"],
            "acquisition_rows": action_rows["acquisition"],
            "ZIP_distinct_fact_keys": action_keys["ZIP"],
            "acquisition_distinct_fact_keys": action_keys["acquisition"],
            "new_net_canonical_projects": 0,
            "S65_project_table": count("SELECT count(*) FROM project"),
            "S64_exact_documentary_overlap_rows": count(
                "SELECT count(DISTINCT observation_id) FROM s65_action_s64_comparison"
            ),
            "project_S64_notes": (
                "The project table stores opaque local IDs and labels. Exact overlaps refer "
                "to documentary observations, not cross-source or physical works identity."
            ),
        },
        "community_references_by_status": dict(
            db.execute("SELECT identity_status, count(*) FROM s65_community_reference GROUP BY 1")
        ),
        "exact_s64_community_overlap_source_rows": dict(duplicate_references),
        "observations_by_administrative_kind": dict(
            db.execute(
                "SELECT administrative_kind, count(*) FROM s65_administrative_observation GROUP BY 1"
            )
        ),
        "acquisition_observations_by_administrative_kind": dict(
            db.execute(
                """SELECT a.administrative_kind,count(*) FROM s65_administrative_observation a
               JOIN s65_observation o USING(observation_id)
               JOIN s65_resource r USING(resource_id) WHERE r.lot='ACQUISITION' GROUP BY 1"""
            )
        ),
        "awards_by_match_status": dict(
            db.execute(
                "SELECT match_status, count(*) FROM s65_administrative_observation "
                "WHERE administrative_kind='aid_observation' GROUP BY 1"
            )
        ),
        "documentary_relationships_by_evidence": dict(
            db.execute(
                "SELECT relation_status, count(*) FROM s65_documentary_relationship GROUP BY 1"
            )
        ),
        "new_or_extended_categories": categories,
        "controls": dict(control_issues),
    }
