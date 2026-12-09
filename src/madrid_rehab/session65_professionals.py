"""Reconcile professional evidence without overwriting S64 values."""

from __future__ import annotations

import json
import re
import sqlite3
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from madrid_rehab.session62_catalog import CatalogBuilder, _norm
from madrid_rehab.session65_raw import write_report

SCHEMA = """
CREATE TABLE IF NOT EXISTS s65_professional_decision (
    observation_id TEXT PRIMARY KEY REFERENCES s65_observation,
    entity_id TEXT REFERENCES commercial_entity,
    role TEXT NOT NULL, role_literal TEXT NOT NULL, evidence_level TEXT NOT NULL,
    disposition TEXT NOT NULL, basis TEXT NOT NULL, alternatives_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS s65_prof_entity ON s65_professional_decision(entity_id);
"""

LEGAL_SUFFIX = re.compile(
    r"\b(?:s\s*l\s*u|s\s*l\s*p|s\s*l|s\s*a\s*u|s\s*a|slu|slp|sl|sau|sa|srl|sc|cb)\s*$"
)
EMAIL = re.compile(r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}", re.I)
PHONE = re.compile(r"(?<!\d)(?:(?:\+34|0034)[ .-]*)?([6789](?:[ .-]*\d){8})(?!\d)")
FUNCTIONAL = {
    "administracion",
    "administradores",
    "atencion",
    "comercial",
    "contact",
    "contacto",
    "despacho",
    "general",
    "hola",
    "info",
    "informacion",
    "oficina",
    "presupuestos",
    "recepcion",
    "secretaria",
}
SHARED_DOMAINS = {
    "linkedin.com",
    "facebook.com",
    "instagram.com",
    "gmail.com",
    "outlook.com",
    "hotmail.com",
    "paginasamarillas.es",
    "boe.es",
    "bocm.es",
    "madrid.es",
    "comunidad.madrid",
    "contrataciondelestado.es",
    "cafmadrid.es",
    "wordpress.com",
    "google.com",
    "axesor.es",
    "einforma.com",
    "empresite.eleconomista.es",
    "habitissimo.es",
    "milanuncios.com",
}
GENERIC_NAMES = {
    "administracion de fincas",
    "administradores de fincas",
    "administrador de fincas",
    "rehabilitacion de edificios",
    "reformas",
    "reformas madrid",
    "administrador",
    "comunidad de propietarios",
    "empresa rehabilitadora",
    "oficina de rehabilitacion",
}


def first(row: dict, *keys: str) -> str:
    return next((str(row[key]).strip() for key in keys if str(row.get(key) or "").strip()), "")


def name_key(name: str) -> str:
    return re.sub(
        r"[^a-z0-9]", "", LEGAL_SUFFIX.sub("", re.sub(r"[^a-z0-9 ]", " ", _norm(name))).strip()
    )


def legal_key(name: str) -> str:
    simplified = re.sub(r"[^a-z0-9 ]", " ", _norm(name))
    return re.sub(r"[^a-z0-9]", "", simplified) if LEGAL_SUFFIX.search(simplified) else ""


def organization_tax(value: str) -> str:
    value = re.sub(r"[ .-]", "", value.upper()).removeprefix("ES")
    if not re.fullmatch(r"[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]", value):
        return ""
    digits = [int(digit) for digit in value[1:8]]
    weighted = [digit * (2 if index % 2 == 0 else 1) for index, digit in enumerate(digits)]
    control = (-sum(digit // 10 + digit % 10 for digit in weighted)) % 10
    expected = str(control)
    letter = "JABCDEFGHI"[control]
    if value[0] in "ABEH":
        return value if value[-1] == expected else ""
    if value[0] in "NPQRSW":
        return value if value[-1] == letter else ""
    return value if value[-1] in (expected, letter) else ""


def host(value: str) -> str:
    if not value:
        return ""
    try:
        name = (
            (urlsplit(value if "://" in value else "https://" + value).hostname or "")
            .casefold()
            .removeprefix("www.")
        )
    except ValueError:
        return ""
    return name if "." in name else ""


def role_for(row: dict) -> tuple[str, str] | None:
    raw = first(row, "rol", "tipo", "rol_normalizado")
    literal = _norm(raw).replace(" ", "_")
    group = row.get("grupo")
    if literal in {
        "administrador",
        "administradores",
        "administrador_de_fincas",
        "administrador_fincas",
        "administracion",
        "administrador_individual",
    }:
        return (
            "administrator_individual" if literal.endswith("individual") else "administrator"
        ), raw
    if literal.startswith(("rehabilitador", "agente_rehabilitador")) or literal in {
        "reformista",
        "agente_gestor",
        "constructora_general_encaje_por_validar",
        "especialista_estructural",
        "tecnico_y_ejecucion_declarada",
    }:
        return "rehabilitator", raw
    if literal.startswith(
        (
            "tecnico",
            "especialista_",
            "proveedor",
            "sector_elevacion",
            "instalador",
            "fabricante",
            "intermediario",
            "arquitectura_",
            "direccion_facultativa",
            "sujeto_delegado_cae",
        )
    ):
        return "auxiliary", raw
    if literal == "obra_rehabilitacion" and row.get("bloque") == "red_profesional":
        return "rehabilitator", raw
    if literal == "proyecto_tecnico" and (
        group == "rehabilitadores" or row.get("bloque") == "red_profesional"
    ):
        return "auxiliary", raw
    return None


def normalize(row: dict, name: str, url: str, role: str) -> tuple[dict, str, str]:
    state = first(row, "estado_fuente", "vinculo", "estado")
    lane = first(row, "carril") or state
    evidence = first(row, "nivel_evidencia", "nivel")
    evidence_key = _norm(" ".join((evidence, state, lane)))
    if evidence.startswith("P_") or "registral" in evidence_key or "mercantil" in evidence_key:
        level = "C"
    elif evidence.upper() in {"A", "B", "C", "D", "X"}:
        level = evidence.upper()
    elif evidence.startswith(("A_", "B_", "C_", "D_", "X_")):
        level = evidence[0]
    elif "conflicto" in evidence_key or "pista" in evidence_key or not url:
        level = "D"
    else:
        level = "B" if host(url) else "D"

    locality = first(row, "municipio_ubicacion", "municipio")
    trace = _norm(lane)
    office = any(marker in trace for marker in ("sede", "oficina", "domicilio"))
    office = office and not any(
        marker in trace for marker in ("no_sede", "sin_sede", "pista", "conflicto")
    )
    address = first(row, "direccion_sede", "sede_publicada")
    if office and not address:
        address = first(row, "direccion_publicada", "direccion", "direccion_o_regla")
    coverage = any(marker in trace for marker in ("cobertura_declarada", "servicio_declarado"))
    contact = first(row, "canal", "contacto", "canal_profesional")
    kind = first(row, "rol", "tipo", "rol_normalizado")
    website = first(row, "web_empresa", "web_profesional", "web")
    website_host = host(website)
    if not website_host or website_host in SHARED_DOMAINS:
        website = ""
    if (
        not website
        and host(url) not in SHARED_DOMAINS
        and any(
            item in trace
            for item in (
                "web_propia",
                "sede_publicada",
                "cobertura_declarada",
                "servicio_declarado",
                "obra_portfolio",
                "portafolio_empresa",
            )
        )
        and not any(item in host(url) for item in (".gob.es", ".org", ".ayto-", "-online."))
    ):
        # Inference here is limited to identifying a possible corporate host.
        # Only a published website field is added as a contact.
        website_host = host(url)
    emails = sorted(
        {
            email.lower()
            for email in EMAIL.findall(
                first(row, "email_funcional_publicado", "email_profesional") + " " + contact
            )
            if email.split("@")[0].lower() in FUNCTIONAL
            or (role != "administrator_individual" and bool(row.get("email_funcional_publicado")))
        }
    )
    phones = sorted(
        {
            re.sub(r"\D", "", match)
            for match in PHONE.findall(
                first(row, "telefono_fijo_publicado", "telefono_profesional") + " " + contact
            )
            if match.startswith(("8", "9"))
        }
    )
    tax = organization_tax(first(row, "nif_corporativo", "tax_id"))
    manager_id = first(row, "expediente_o_registro")
    register = ""
    if host(url) == "boe.es" and re.fullmatch(r"M\s*\d{3,8}", manager_id, re.I):
        register = re.sub(r"\s", "", manager_id.upper())
    project = first(row, "objeto_actuacion", "direccion_actuacion")
    stage = first(row, "estado_fuente", "estado", "vinculo")
    record = {
        "display_name": name,
        "legal_name": name if legal_key(name) else None,
        "entity_type": role,
        "tax_id": tax or None,
        "website": website or None,
        "phone": "; ".join(phones) or None,
        "email": "; ".join(emails) or None,
        "office_municipality": locality if office and locality else None,
        "office_address": address if office and address else None,
        "territorial_type": lane if office else None,
        "specialties": first(row, "especialidad") or (kind if role == "auxiliary" else None),
        "service_areas": [locality] if coverage and locality else None,
        "works": [
            {
                "project": project,
                "municipality": first(row, "municipio_actuacion", "municipio") or None,
                "address": first(row, "direccion_actuacion") or None,
                "status": stage,
                "date": first(
                    row, "fecha_actuacion", "fecha_evidencia", "fecha_acto_o_evidencia", "fecha"
                )
                or None,
                "case_id": first(row, "expediente_o_registro", "expediente_actuacion", "expediente")
                or None,
            }
        ]
        if project
        and stage
        and any(x in trace for x in ("obra", "contrato", "adjudic", "expediente"))
        else None,
        "source_url": url or None,
        "source_name": first(row, "familia_fuente") or "BOTDOT",
        "checked_on": first(row, "fecha_revision", "fecha_barrido") or None,
        "reuse_scope": "private_source_review",
        "admission_status": "historical_registry_observation"
        if register
        else "documentary_professional_observation",
        "register_sheet": register or None,
        "reported_host": website_host or None,
    }
    return record, level, state


class Identities:
    def __init__(self) -> None:
        self.index: dict[tuple[str, str], set[str]] = defaultdict(set)
        self.taxes: dict[str, set[str]] = defaultdict(set)

    def keys(self, record: dict) -> list[tuple[str, str]]:
        name = name_key(first(record, "display_name"))
        domain = first(record, "reported_host") or host(first(record, "website"))
        legal = legal_key(first(record, "legal_name", "display_name"))
        address = re.sub(r"[^a-z0-9]", "", _norm(first(record, "office_address")))
        municipality = _norm(first(record, "office_municipality"))
        keys = [
            ("tax", organization_tax(first(record, "tax_id"))),
            ("register", first(record, "register_sheet")),
            ("legal_name", legal if len(name) >= 8 else ""),
            (
                "name_domain",
                f"{name}:{domain}" if name and domain and domain not in SHARED_DOMAINS else "",
            ),
            (
                "name_office",
                f"{name}:{address}:{municipality}" if name and address and municipality else "",
            ),
            ("name", name),
            (
                "website_alias",
                host(first(record, "website"))
                if host(first(record, "website")) not in SHARED_DOMAINS
                else "",
            ),
        ]
        for key in ("phone", "email"):
            for value in first(record, key).split(";"):
                value = value.strip().casefold()
                if key == "phone":
                    value = re.sub(r"\D", "", value).removeprefix("0034")
                    if len(value) == 11 and value.startswith("34"):
                        value = value[2:]
                if name and value:
                    keys.append((f"name_{key}", f"{name}:{value}"))
        return [(kind, value) for kind, value in keys if value]

    def add(self, entity_id: str, record: dict) -> None:
        for kind, value in self.keys(record):
            self.index[(kind, value)].add(entity_id)
            if kind == "tax":
                self.taxes[entity_id].add(value)

    def match(self, record: dict) -> tuple[str | None, str, set[str]]:
        strong: dict[str, set[str]] = {}
        weak: set[str] = set()
        aliases: set[str] = set()
        tax = organization_tax(first(record, "tax_id"))
        for kind, value in self.keys(record):
            matches = self.index.get((kind, value), set())
            if kind == "name":
                weak.update(matches)
            elif kind == "website_alias":
                aliases.update(matches)
            elif matches:
                strong.setdefault(kind, set()).update(matches)
        candidates = set().union(*strong.values()) if strong else set()
        strong_ids = strong.get("tax", set()) | strong.get("register", set())
        if len(strong_ids) == 1:
            candidate = next(iter(strong_ids))
            if not tax or not self.taxes[candidate] or tax in self.taxes[candidate]:
                return candidate, "tax_or_register_exact", candidates - {candidate}
        if len(candidates) == 1:
            candidate = next(iter(candidates))
            if not tax or not self.taxes[candidate] or tax in self.taxes[candidate]:
                return candidate, next(iter(strong)), set()
        if candidates:
            return None, "conflicting_keys", candidates | weak | aliases
        if aliases:
            return None, "website_alias_review", weak | aliases
        return None, "name_only_overlap" if weak else "new_documented_name", weak


def baseline_identities(db: sqlite3.Connection) -> tuple[Identities, set[str]]:
    matcher = Identities()
    source_ids = set()
    for row in db.execute("SELECT * FROM commercial_entity WHERE first_source_table!='s65'"):
        record = dict(row)
        entity_id = record["entity_id"]
        matcher.add(entity_id, record)
        source_ids.add(entity_id)
    for row in db.execute(
        """SELECT entity_id,raw_json,source_url FROM commercial_entity_source
           WHERE source_table!='s65'"""
    ):
        raw = json.loads(row["raw_json"])
        if not isinstance(raw, dict):
            continue
        name = first(raw, "display_name", "entity_name", "name", "legal_name")
        if not name:
            continue
        summary = first(raw, "evidence_summary", "detail", "details")
        register = re.search(r"(?<![A-Z0-9])M[ -]?(\d{4,8})(?!\d)", summary)
        matcher.add(
            row["entity_id"],
            {
                **raw,
                "display_name": name,
                "register_sheet": "M" + register[1]
                if register and host(row["source_url"] or "") == "boe.es"
                else None,
            },
        )
    for row in db.execute(
        """SELECT e.entity_id,e.display_name,c.contact_type,c.contact_value
           FROM commercial_entity_contact c JOIN commercial_entity e USING(entity_id)
           JOIN commercial_entity_source s USING(source_link_id) WHERE s.source_table!='s65'"""
    ):
        matcher.add(row[0], {"display_name": row[1], row[2]: row[3]})
    for row in db.execute(
        """SELECT e.entity_id,e.display_name,o.address,o.municipality
           FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id)
           JOIN commercial_entity_source s USING(source_link_id) WHERE s.source_table!='s65'"""
    ):
        matcher.add(
            row[0],
            {"display_name": row[1], "office_address": row[2], "office_municipality": row[3]},
        )
    return matcher, source_ids


class ReviewedBuilder(CatalogBuilder):
    """Reuse the catalog writer while using decisions from the multimap resolver."""

    def _identity(self, role: str, record: dict) -> tuple[str | None, str]:
        return None, "s65_reviewed"


def candidates(db: sqlite3.Connection):
    for obs in db.execute(
        """SELECT o.*,r.lot,r.path FROM s65_observation o JOIN s65_resource r USING(resource_id)
           WHERE category IN ('professional_source','documentary_observation')
           ORDER BY CASE WHEN r.lot='ACQUISITION' THEN 3
             WHEN r.path LIKE '%Evidencias_lotes_anteriores%' THEN 2
             WHEN r.path LIKE '%Evidencias_barrido_masivo%' THEN 1 ELSE 0 END,
             r.lot,r.path,CAST(locator AS INTEGER)"""
    ):
        if Path(obs["path"]).name in {
            "Directorio_por_rol.csv",
        }:
            continue
        row = json.loads(obs["payload_json"])
        role = role_for(row)
        name = first(row, "entidad", "entidad_o_programa", "display_name")
        if (
            role
            and name
            and not _norm(name).startswith(
                (
                    "ayuntamiento de ",
                    "comunidad de propietarios ",
                    "comunidad de madrid",
                )
            )
        ):
            yield obs, row, name, role


def import_professionals(db: sqlite3.Connection, reports: Path) -> dict:
    db.row_factory = sqlite3.Row
    db.executescript(SCHEMA)
    matcher, baseline = baseline_identities(db)
    builder = ReviewedBuilder(db)
    known: dict[tuple, str] = {}
    seen_rows: dict[tuple[str, str], tuple] = {}
    for obs, row, name, (role, literal) in candidates(db):
        observation_id = obs["observation_id"]
        existing = db.execute(
            "SELECT * FROM s65_professional_decision WHERE observation_id=?", (observation_id,)
        ).fetchone()
        url = obs["source_url"] or ""
        record, level, state = normalize(row, name, url, role)
        origin = obs["lot"], obs["source_record_id"]
        source_key = (
            role,
            name_key(name),
            url,
            first(row, "localizador_fuente", "localizador"),
            first(row, "direccion_actuacion", "objeto_actuacion"),
        )
        if existing:
            entity_id = existing["entity_id"]
            if entity_id:
                matcher.add(entity_id, record)
                if url:
                    known[source_key] = entity_id
            if origin[1]:
                seen_rows[origin] = (
                    entity_id,
                    existing["basis"],
                    json.loads(existing["alternatives_json"]),
                    name_key(name),
                    role,
                )
            continue
        entity_id, basis, alternatives = matcher.match(record)
        prior = seen_rows.get(origin) if origin[1] else None
        if prior and prior[3:] == (name_key(name), role):
            entity_id, basis, alternatives = prior[:3]
        elif not entity_id and url and source_key in known and basis != "conflicting_keys":
            entity_id, basis, alternatives = known[source_key], "same_document_and_name", set()

        distinct = bool(name_key(name) and _norm(name) not in GENERIC_NAMES)
        record["s65_observation_id"] = observation_id
        record["s65_lot"] = obs["lot"]
        record["s65_file"] = obs["path"]
        record["s65_record"] = obs["locator"]
        record["source_state_literal"] = state
        if (
            not distinct
            or level == "X"
            or not entity_id
            and (alternatives or level == "D" or not url)
        ):
            level = "X" if level == "X" else "D"
            builder.add(
                "s65", observation_id, record, forced_type=role, level=level, pending_only=True
            )
            entity_id = None
            disposition = "identity_review"
        elif entity_id:
            disposition = "S64_match" if entity_id in baseline else "S65_repeat"
            builder.add(
                "s65",
                observation_id,
                record,
                forced_type=role,
                level=level,
                forced_entity_id=entity_id,
            )
        else:
            entity_id = builder.add("s65", observation_id, record, forced_type=role, level=level)
            disposition = "new_identity"
        if entity_id:
            matcher.add(entity_id, record)
            if url:
                known[source_key] = entity_id
        if origin[1]:
            seen_rows[origin] = entity_id, basis, alternatives, name_key(name), role
        db.execute(
            "INSERT INTO s65_professional_decision VALUES(?,?,?,?,?,?,?,?)",
            (
                observation_id,
                entity_id,
                role,
                literal,
                level,
                disposition,
                basis,
                json.dumps(sorted(alternatives)),
            ),
        )
    db.commit()
    return professional_reports(db, reports)


def professional_reports(db: sqlite3.Connection, reports: Path) -> dict:
    for label, criteria in (
        ("administrators", "e.entity_type IN ('administrator','administrator_individual')"),
        ("rehabilitators", "e.entity_type='rehabilitator'"),
        ("auxiliary", "e.entity_type='auxiliary'"),
    ):
        write_report(
            reports / f"new_{label}.csv",
            [
                "entity_id",
                "name",
                "type",
                "evidence",
                "lot",
                "file",
                "record",
                "source",
                "professional_contact",
            ],
            db.execute(f"""SELECT e.entity_id,e.display_name,e.entity_type,e.evidence_level,
                r.lot,r.path,o.locator,o.source_url,
                EXISTS(SELECT 1 FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id)
                FROM commercial_entity e JOIN s65_observation o
                ON o.observation_id=e.first_source_id JOIN s65_resource r USING(resource_id)
                WHERE e.first_source_table='s65' AND {criteria} ORDER BY e.display_name,e.entity_id"""),
        )
    write_report(
        reports / "identity_conflicts.csv",
        [
            "lot",
            "file",
            "record",
            "source_url",
            "role",
            "evidence",
            "basis",
            "candidate_ids",
            "observation_id",
        ],
        db.execute("""SELECT r.lot,r.path,o.locator,o.source_url,d.role,d.evidence_level,d.basis,
            d.alternatives_json,d.observation_id
            FROM s65_professional_decision d JOIN s65_observation o USING(observation_id)
            JOIN s65_resource r USING(resource_id)
            WHERE d.disposition='identity_review' OR d.alternatives_json!='[]'
            ORDER BY r.lot,r.path,CAST(o.locator AS INTEGER)"""),
    )
    write_report(
        reports / "enriched_existing_entities.csv",
        [
            "entity_id",
            "name",
            "role",
            "observation_id",
            "lot",
            "file",
            "record",
            "source_url",
            "basis",
        ],
        db.execute("""SELECT d.entity_id,e.display_name,d.role,d.observation_id,r.lot,r.path,
            o.locator,o.source_url,d.basis
            FROM s65_professional_decision d JOIN commercial_entity e USING(entity_id)
            JOIN s65_observation o USING(observation_id) JOIN s65_resource r USING(resource_id)
            WHERE d.disposition='S64_match' ORDER BY e.entity_id,r.lot,r.path,o.locator"""),
    )
    return {
        "by_role_and_disposition": [
            dict(row)
            for row in db.execute(
                """SELECT role,disposition,count(*) AS records,count(DISTINCT entity_id) AS identities
               FROM s65_professional_decision GROUP BY 1,2 ORDER BY 1,2"""
            )
        ],
        "S64_entities_linked": db.execute(
            "SELECT count(DISTINCT entity_id) FROM s65_professional_decision "
            "WHERE disposition='S64_match'"
        ).fetchone()[0],
        "professional_identity_review_rows": db.execute(
            "SELECT count(*) FROM s65_professional_decision WHERE disposition='identity_review'"
        ).fetchone()[0],
    }
