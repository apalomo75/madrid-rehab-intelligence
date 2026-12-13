"""Stage municipal records from the preserved S66 catalogue and official captures."""

import argparse
import csv
import hashlib
import io
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from madrid_rehab.administrative_io import xlsx
from madrid_rehab.bdns import normalize_nif
from madrid_rehab.session65_contract_sources import CORPORATE, fold
from madrid_rehab.session65_municipal_sources import DATASETS, act_key

TERMS = "Ayuntamiento de Madrid, CC BY 4.0, transformación S66"
PUBLIC_WORK = re.compile(
    r"REHABILITACION|IMPERMEABILIZACION|SATE\b|ACCESIBILIDAD|EFICIENCIA ENERGETICA|"
    r"REGENERACION URBANA|CONSERVACION|MANTENIMIENTO|REMODELACION|REFORMA"
)
BUILDING = re.compile(
    r"\b(?:EDIFICIOS?|EDIFICACION|VIVIENDAS?|INMUEBLES?|FACHADAS?|CUBIERTAS?|VECINOS)\b"
)
LIFTS = re.compile(r"\b(?:ASCENSOR(?:ES)?|APARATOS? ELEVADOR(?:ES)?)\b")
AUTH_TOPICS = {
    "accessible": r"ACCESIBILIDAD|RAMPA DE ACCESO|ASCENSOR(?:ES)?",
    "facade": r"FACHADAS?|SATE\b|REVESTIMIENTO EXTERIOR",
    "roof": r"CUBIERTAS?|IMPERMEABILIZACION",
    "energy": r"EFICIENCIA ENERGETICA|AISLAMIENTO TERMICO",
    "rehabilitation": r"REHABILITACION|RESTAURACION|CONSOLIDACION",
    "scaffolding": r"ANDAMIOS?",
    "residential_works": r"OBRAS? (?:EN|DE|PARA) (?:EDIFICIOS?|VIVIENDAS?)",
}


def stable(*parts):
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


def source(path, resource, examined, **details):
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return {
        "id": f"madrid:{resource['name']}:{digest}",
        "url": resource["url"],
        "sha256": digest,
        "path": str(path),
        "terms": TERMS,
        "municipality": "Madrid",
        "examined": examined,
        "retrieved_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
        "catalog_title": resource.get("description"),
        **details,
    }


def record(src, kind, key, locator, status, **fields):
    return {
        "source": src["id"],
        "kind": kind,
        "key": key,
        "locator": locator,
        "status": status,
        "municipality": "Madrid",
        **fields,
    }


def write_staging(out, batch, sources, records):
    for suffix, rows in (("sources", sources), ("records", records)):
        path = out / f"municipal_{batch}_{suffix}.jsonl"
        temp = path.with_suffix(".tmp")
        with temp.open("w", encoding="utf-8") as file:
            temp.chmod(0o600)
            for row in rows:
                file.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
        temp.replace(path)
    print(batch, len(sources), len(records))


def catalog_resources(directory, slug, format_):
    with (directory / f"{slug}.json").open(encoding="utf-8") as handle:
        payload = json.load(handle)
    catalog = payload["result"]
    if not payload["success"] or "CC BY 4.0" not in catalog["license_title"]:
        raise ValueError(f"Open licence missing for {slug}")
    for item in catalog["resources"]:
        if item["format"] == format_:
            yield item


def iso_date(value):
    for pattern in ("%d/%m/%Y", "%d/%m/%y", "%Y-%m-%d"):
        try:
            return datetime.strptime(value, pattern).date().isoformat()
        except ValueError:
            continue
    return ""


def stage_acts(raw, previous, out):
    sources = []
    records = []
    for slug, (name, source_kind, _, prefix) in DATASETS.items():
        resource = next(r for r in catalog_resources(raw, slug, "CSV") if r["name"] == name)
        path = raw / f"{name}.csv"
        old_path = previous / "municipal_raw" / path.name
        if not path.exists():
            continue
        kind = "license" if slug.startswith("640505") else "declaration"
        with old_path.open(encoding="utf-8-sig", newline="") as handle:
            old_keys = {
                (*act_key(row, prefix), row["TIPO"])
                for row in csv.DictReader(handle, delimiter=";")
            }
        with path.open(encoding="utf-8-sig", newline="") as handle:
            reader = csv.DictReader(handle, delimiter=";")
            rows = [(reader.line_num, row) for row in reader]
        src = source(path, resource, len(rows), family=kind)
        src["identical_to_s65"] = src["sha256"] == hashlib.sha256(old_path.read_bytes()).hexdigest()
        sources.append(src)
        for line_num, row in rows:
            case, ndp, day = act_key(row, prefix)
            lookup = (case, ndp, day, row["TIPO"])
            if lookup in old_keys or not case or not day or "RESIDENCIAL" not in fold(row["TIPO"]):
                continue
            old_keys.add(lookup)
            records.append(
                record(
                    src,
                    kind,
                    stable("Madrid", source_kind, *lookup),
                    f"línea CSV {line_num}",
                    "licencia_otorgada" if kind == "license" else "declaracion_presentada",
                    date=day,
                    case_id=case,
                    address=" ".join(row[k].strip() for k in ("VIA", "DIRECCION", "Nº")).strip(),
                    payload={
                        "ndp": ndp if re.fullmatch(r"[1-9]\d{6,7}", ndp) else "",
                        "published_type": row["TIPO"],
                        "competent_authority": row["ORGANO_COMPETENTE"],
                        "applicant_category": row["PERSONA_INTERESADA"],
                        "published_resolution": row.get("RESOLUCION", ""),
                    },
                )
            )
    write_staging(out, "acts", sources, records)


def stage_authorizations(raw, out):
    records = []
    sources = []
    seen = set()
    for resource in catalog_resources(raw, "300195-0-autorizaciones-actuaciones", "XLSX"):
        path = raw / f"{resource['name']}.xlsx"
        if not path.exists():
            continue
        sheets = xlsx(path)
        src = source(path, resource, sum(len(v) for v in sheets.values()), family="authorization")
        sources.append(src)
        for sheet, table in sheets.items():
            for idx, row in enumerate(table.to_dict("records"), 2):
                detail = row.get("Otra Información", row.get("OTRA_INFORMACION", "")).strip()
                labels = [
                    tag for tag, pattern in AUTH_TOPICS.items() if re.search(pattern, fold(detail))
                ]
                if not labels:
                    continue
                ndp = row["NDP_EDIFICIO"].strip()
                ndp = ndp if re.fullmatch(r"[1-9][0-9]{6,7}", ndp) else ""
                day = iso_date(row["Fecha concesión"])
                if not ndp or not day:
                    continue
                register_type = row["Tipo de expediente"]
                authority = row.get("Unidad responsable", row.get("Unidad Responsable", ""))
                request_day = iso_date(row["Fecha de alta"])
                address = " ".join(
                    row[k].lstrip("0 ").strip()
                    for k in ("Tipo Via", "Nombre Via", "Número", "Calificador")
                    if row[k].strip()
                )
                key = stable(
                    "Madrid", ndp, day, request_day, register_type, authority, fold(detail)
                )
                if key in seen:
                    continue
                seen.add(key)
                records.append(
                    record(
                        src,
                        "authorization",
                        key,
                        f"{sheet}, fila {idx}",
                        "autorizacion_demanial_concedida",
                        date=day,
                        address=address,
                        payload={
                            "ndp": ndp,
                            "competent_authority": authority,
                            "published_type": register_type,
                            "published_description": detail,
                            "topics": labels,
                            "request_date": request_day,
                            "district": row.get("Descripción Distrito", ""),
                            "identity_scope": "published territorial observation; case number unavailable",
                        },
                    )
                )
    write_staging(out, "authorizations", sources, records)


ECU_MAILBOXES = re.compile(
    r"(?:info|contacto|ecu|amasecu|eclu|eciti|ecium|licmad|lurban|licencias\.madrid|"
    r"es\.eclu|buzoninfo)@[a-z0-9.-]+\.[a-z]{2,}",
    re.I,
)


def ecu_mailbox(literal):
    return next(
        (
            candidate
            for token in literal.split("/")
            if ECU_MAILBOXES.fullmatch(candidate := token.strip())
        ),
        "",
    )


def stage_ecu(raw, out):
    slug = "300216-0-entidades-colaboradoras-licencia"
    resource = next(catalog_resources(raw, slug, "CSV"))
    path = raw / f"{resource['name']}.csv"
    with path.open(encoding="cp1252", newline="") as handle:
        rows = list(csv.DictReader(handle, delimiter=";"))
    src = source(path, resource, len(rows), family="professional")
    records = []
    for i, row in enumerate(rows, 1):
        addr = " ".join(row[k].strip() for k in ("CLASE-VIAL", "NOMBRE-VIA", "NUM"))
        records.append(
            record(
                src,
                "professional",
                f"Madrid:ecu:{row['PK']}",
                f"registro lógico CSV {i}",
                "habilitacion_ECU_en_directorio_municipal",
                name=row["NOMBRE"].strip(),
                role="auxiliary",
                address=addr.strip(),
                payload={
                    "municipal_directory_id": row["PK"],
                    "source_page": row["CONTENT-URL"],
                    "specialty": "Entidad Colaboradora Urbanística (ECU)",
                    "party_role": "verificación, inspección y control urbanístico",
                    "address_scope": "published_office",
                    "office_type": "published_office",
                    "email": ecu_mailbox(row["EMAIL"]),
                    "postal_code": row["CODIGO-POSTAL"],
                },
            )
        )
    write_staging(out, "ecu", [src], records)


def value(row, *aliases):
    return next((row[key].strip() for key in aliases if row.get(key, "").strip()), "")


SUBJECT_FIELDS = (
    "OBJETO CB/CESDA",
    "OBJETO C.B.",
    "OBJETO DERIVADO",
    "OBJETO_DERIVADO",
    "TITULO DEL EXPEDIENTE",
    "OBJETO DEL CONTRATO",
    "DESCRIPCION CONTRATO",
    "OBJETO",
    "-OBJETO CTO.-",
    "OBJETO_CONTRATO",
)
CASE_FIELDS = (
    "N. DE EXPEDIENTE CB/CESDA",
    "N. DE EXPEDIENTE C.B.",
    "N. DE EXPEDIENTE",
    "NUMERO EXPEDIENTE",
    "NUM.EXPEDIENTE",
    "NO EXPEDIENTE",
    "NO EXPED. ADM.",
    "EXPEDIENTE",
)
REGISTER_FIELDS = (
    "N. DE CONTRATO DEL CB/CESDA",
    "N. DE CONTRATO DEL C.B.",
    "NUMERO DERIVADO",
    "NUMERO CONTRATO",
    "N. DE REGISTRO DE CONTRATO",
    "NO DE REGISTRO DE CONTRATO",
    "N. DE REGISTRO",
    "NUM.CONTRATO",
    "NO CONTRATO",
    "NORECON",
    "CONTRATO",
    "DOCUMENTO 2015",
    "DOCUMENTO 2016",
)
DATE_FIELDS = (
    "FECHA DE INSCRIPCION",
    "FECHA INSCRIPCION",
    "F_INSCRIPCION",
    "FCH.COMUNIC.REG",
    "FECHA DE FORMALIZACION CB/CESDA",
    "FECHA DE FORMALIZACION C.B.",
    "FECHA FORMALIZACION DERIVADO",
    "FECHA FORMALIZACION",
    "FECHA DE FORMALIZACION",
)
INCIDENT_DATE_FIELDS = (
    "FECHA DE FORMALIZACION INC.",
    "FECHA FORMALIZACION INCIDENCIA",
    "FECJA FORMALIZACION INCIDENCIA",
    "FCH. FORMALIZ/APROBAC.INCID.",
    "F_FORM / F_APROB",
    "FECHA ACUERDO PENALIDAD",
    "FECHA ACUERDO DE RESOLUCION",
    "FECHA AUTORIZACION CESION",
)
CONTRACT_FAMILIES = (
    ("MODIFICADOS", "modificacion_contractual_inscrita"),
    ("PRORROGADOS", "prorroga_contractual_inscrita"),
    ("PENALIDADES", "penalidad_contractual_inscrita"),
    ("RESOLUCIONES", "resolucion_contractual_inscrita"),
    ("CESIONES", "cesion_contractual_inscrita"),
    ("HOMOLOGACION", "contrato_derivado_de_homologacion_inscrito"),
    ("CONTRATOS BASADOS", "contrato_basado_inscrito"),
    ("FORMALIZADOS", "contrato_formalizado_inscrito"),
)


def contract_rows(path):
    raw = path.read_bytes()
    legacy = {"216876-24-contratos-actividad-csv.csv", "216876-95-contratos-actividad-csv.csv"}
    encodings = ("utf-8-sig", "cp850" if path.name in legacy else "cp1252", "latin-1")
    for enc in encodings:
        try:
            content = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    reader = csv.reader(io.StringIO(content), delimiter=";")
    for raw_header in reader:
        header = [fold(name) for name in raw_header]
        if set(header).intersection(SUBJECT_FIELDS) and set(header).intersection(CASE_FIELDS):
            break
    else:
        raise ValueError(f"No se reconoce la cabecera contractual: {path.name}")
    for fields in reader:
        if any(fields):
            yield reader.line_num, {k: v for k, v in zip(header, fields) if k}


def contract_parties(row):
    labels = (
        ("ADJUDICATARIO CEDENTE", "adjudicatario_cedente"),
        ("ADJ. DEL CONTRATO CESIONARIO", "cesionario"),
        ("ADJUDICATARIO", "adjudicatario"),
        ("ADJUCICATARIO", "adjudicatario"),
        ("CONTRATISTA", "contratista"),
        ("TERCERO", "tercero_publicado"),
    )
    for field, role in labels:
        literal = value(row, field)
        if role in {"adjudicatario", "contratista", "tercero_publicado"}:
            published_nif = value(
                row, "C.I.F", "CIF", "NIF/CIF ADJUDICATARIO", "NIF ADJUDICATARIO", "N.I.F", "NIF"
            )
            if published_nif:
                published_name = value(
                    row, "NOMBRE/RAZON SOCIAL", "RAZON SOCIAL ADJUDICATARIO", "RAZON_SOCIAL"
                )
                literal = f"({published_nif}) {published_name or literal}"
        matched = CORPORATE.fullmatch(literal)
        if matched and (nif := normalize_nif(matched[1])):
            yield {"name": matched[2], "nif": nif, "party_role": role}


def old_contract_keys(database):
    with sqlite3.connect(f"{database.resolve().as_uri()}?mode=ro", uri=True) as db:
        rows = db.execute(
            """SELECT a.case_id, o.source_record_id, o.payload_json
               FROM s65_administrative_observation a JOIN s65_observation o USING(observation_id)
               WHERE a.administrative_kind='contract_observation'"""
        ).fetchall()
    register_keys = set()
    subject_keys = set()
    for case, identifier, payload in rows:
        details = json.loads(payload)
        if identifier and identifier.startswith("216876-") and identifier.count(":") >= 3:
            _, register, _, _ = identifier.split(":", 3)
            register_keys.add((case or "", register))
        subject_keys.add((case or "", fold(details.get("detalle") or "")))
    return register_keys, subject_keys


def extract_contracts(path, resource, previous_registers, previous_subjects, seen, minor=False):
    rows = list(contract_rows(path))
    src = source(path, resource, len(rows), family="contract")
    title = fold(resource.get("description", ""))
    status = next(
        (state for part, state in CONTRACT_FAMILIES if part in title), "contrato_inscrito"
    )
    if minor:
        year = re.search(r"20\d{2}", title)
        status = (
            "contrato_menor_comunicado"
            if year and int(year[0]) <= 2020
            else "contrato_menor_inscrito"
        )
    if title.startswith("CONTRATOS DERIVADOS"):
        status = "contrato_derivado_de_homologacion_inscrito"
    incidence = title.startswith(
        (
            "CONTRATOS MODIFICADOS",
            "CONTRATOS PRORROGADOS",
            "PENALIDADES",
            "RESOLUCIONES",
            "CESIONES",
        )
    )
    result = []
    historic_duplicates = 0
    for line, row in rows:
        subject = value(row, *SUBJECT_FIELDS)
        subject_key = fold(subject)
        lifts = bool(LIFTS.search(subject_key))
        if not lifts and not (PUBLIC_WORK.search(subject_key) and BUILDING.search(subject_key)):
            continue
        case = value(row, *CASE_FIELDS)
        register = value(row, *REGISTER_FIELDS)
        if not (case or register):
            continue
        incidence_id = value(row, "N. REGISTRO INCIDENCIA")
        event_date = iso_date(value(row, *INCIDENT_DATE_FIELDS)) if incidence else ""
        registered = iso_date(value(row, *DATE_FIELDS))
        approval_date = iso_date(
            value(row, "FECHA APROBACION", "F_APROBACION", "FECH/ APRO", "FECH. APRO")
        )
        award_date = iso_date(value(row, "FECHA DE ADJUDICACION", "FECHA ADJUDICACION"))
        day = event_date or registered or award_date or approval_date
        if minor and not (register or (case and day)):
            continue
        if not incidence and (
            (case, register) in previous_registers or (case, subject_key) in previous_subjects
        ):
            historic_duplicates += 1
            continue
        if incidence and not incidence_id and not day:
            continue
        key = stable(
            "Madrid contratos",
            status,
            incidence_id or register or case,
            day if incidence and not incidence_id else "",
            subject_key if not register and not incidence_id else "",
        )
        if key in seen:
            continue
        seen.add(key)
        parties = list(contract_parties(row))
        main_party = parties[0] if parties else {}
        contract_type = value(row, "TIPO DE CONTRATO", "TIPO CONTRATO", "TIPO_CONTRATO")
        role = (
            "auxiliary"
            if (
                lifts
                and main_party
                and fold(contract_type) in {"OBRAS", "SERVICIOS", "SUMINISTROS"}
            )
            else ""
        )
        result.append(
            record(
                src,
                "contract",
                key,
                f"línea CSV {line}",
                status,
                name=main_party.get("name", ""),
                nif=main_party.get("nif", ""),
                role=role,
                date=day,
                case_id=case,
                payload={
                    "contract_register": register,
                    "incidence_register": incidence_id,
                    "published_detail": subject,
                    "published_type": contract_type,
                    "published_incidence_type": value(
                        row, "TIPO DE INCIDENCIA", "INCIDENCIA", "TIPO INCID."
                    ),
                    "registration_date": registered,
                    "approval_date": approval_date,
                    "incidence_date": event_date,
                    "award_date": award_date,
                    "formalization_date": iso_date(
                        value(row, "FECHA DE FORMALIZACION", "FECHA FORMALIZACION")
                    ),
                    "contracting_organization": value(
                        row,
                        "ORGANISMO_CONTRATANTE",
                        "ORGANISMO",
                        "ORGANO DE CONTRATACION",
                        "ORG.CONTRATACION",
                        "ORG_CONTRATACION",
                    ),
                    "party_role": main_party.get("party_role", ""),
                    "corporate_parties": parties,
                    "scope": "public_procurement",
                },
            )
        )
    src["overlap_s65"] = historic_duplicates
    return src, result


def stage_contracts(raw, previous, database, out, *, minor=False):
    sources = []
    records = []
    seen = set()
    previous_registers, previous_subjects = old_contract_keys(database)
    slug = "300253-0-contratos-actividad-menores" if minor else "216876-0-contratos-actividad"
    for resource in catalog_resources(raw, slug, "CSV"):
        path = raw / f"{resource['name']}.csv"
        if not path.exists():
            path = previous / "contracts_raw" / path.name
        if not path.exists():
            print("Captura no disponible", resource["url"])
            continue
        try:
            src, items = extract_contracts(
                path, resource, previous_registers, previous_subjects, seen, minor
            )
        except (ValueError, csv.Error) as exc:
            print("Captura pendiente de normalización", resource["url"], exc)
            sources.append(source(path, resource, 0, family="contract", parser_pending=str(exc)))
            continue
        sources.append(src)
        records.extend(items)
    write_staging(out, "minor_contracts" if minor else "contracts", sources, records)


def stage_public_works(raw, out):
    slug = "300538-0-obras-planificadas-ejecucion"
    resource = next(catalog_resources(raw, slug, "CSV"))
    path = raw / f"{resource['name']}.csv"
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, delimiter=";")
        rows = [(reader.line_num, row) for row in reader]
    src = source(path, resource, len(rows), family="work")
    records = []
    statuses = {
        "EN EJECUCION": "obra_publica_en_ejecucion",
        "PROYECTO APROBADO": "proyecto_publico_aprobado",
    }
    for line, row in rows:
        subject = row["DENOMINACI"].strip()
        detail = row["DESCRIPCIO"].strip()
        if not re.search(
            r"ACCESIBILIDAD|BARRERAS ARQUITECTONICAS|ASCENSOR", fold(subject + " " + detail)
        ):
            continue
        case = row["N_EXPEDI"].strip()
        status = statuses.get(fold(row["ESTADO"]))
        if not case or not status:
            continue
        records.append(
            record(
                src,
                "work",
                stable("Madrid obra pública", case, status),
                f"línea CSV {line}",
                status,
                case_id=case,
                payload={
                    "published_detail": subject,
                    "published_description": detail,
                    "published_status": row["ESTADO"],
                    "published_streets": row["VIARIO_AFE"].strip(),
                    "date_start_published": iso_date(row["FECHA_INIC"].strip()),
                    "date_end_published": iso_date(row["FECHA_FINA"].strip()),
                    "published_contractor_label": row["EMPRESA"].strip(),
                    "district": row["DISTRITO_S"].strip(),
                    "scope": "public_space_accessibility",
                },
            )
        )
    write_staging(out, "public_works", [src], records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/private/session_66"))
    parser.add_argument("--baseline", type=Path, default=Path("data/private/session_65"))
    parser.add_argument(
        "--batch",
        choices=("all", "acts", "contracts", "auth", "ecu", "minor", "works"),
        default="all",
    )
    args = parser.parse_args()
    raw = args.root / "municipal_raw"
    out = args.root / "staging"
    if args.batch in {"all", "acts"}:
        stage_acts(raw, args.baseline / "acquisition", out)
    if args.batch in {"all", "auth"}:
        stage_authorizations(raw, out)
    if args.batch in {"all", "ecu"}:
        stage_ecu(raw, out)
    if args.batch in {"all", "contracts"}:
        stage_contracts(
            raw, args.baseline / "acquisition", args.baseline / "master_session65.sqlite", out
        )

    if args.batch in {"all", "works"}:
        stage_public_works(raw, out)
    if args.batch in {"all", "minor"}:
        stage_contracts(
            raw,
            args.baseline / "acquisition",
            args.baseline / "master_session65.sqlite",
            out,
            minor=True,
        )


if __name__ == "__main__":
    main()
