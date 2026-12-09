"""Extract documented corporate roles from open Madrid procurement registers."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import time
import unicodedata
import urllib.error
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from madrid_rehab.session64_borme_acquisition import _fetch
from madrid_rehab.session65_sources import FIELDS

CATALOG = "https://datos.madrid.es/dataset/216876-0-contratos-actividad"
METADATA = "https://datos.madrid.es/api/3/action/package_show?id=216876-0-contratos-actividad"
LICENSE = "Ayuntamiento de Madrid, Actividad contractual, CC BY 4.0, transformación S65"
CORPORATE = re.compile(r"\(([ABCDEFGJNPQRSUVW]\d{7}[0-9A-J])\)\s*(.+?)(?:\s+PYME\s*:.*)?$")
REGISTER = re.compile(r"^Contratos (?:inscritos|formalizados inscritos|basados)", re.I)
BUILDING = re.compile(r"\b(?:edificios?|edificaci[oó]n|viviendas?|inmuebles?|fachadas?)\b", re.I)
REHABILITATION = re.compile(
    r"\b(?:rehabilitaci[oó]n|impermeabilizaci[oó]n|mejora energ[eé]tica|"
    r"eficiencia energ[eé]tica|accesibilidad|rehabilitar)\b",
    re.I,
)
LIFT = re.compile(r"\b(?:ascensores?|aparatos elevadores?)\b", re.I)
COMMUNITY = re.compile(
    r"(?:administraci[oó]n|gesti[oó]n) de (?:fincas|comunidades de propietarios)", re.I
)


def fold(value):
    return " ".join(
        unicodedata.normalize("NFKD", value).encode("ascii", "ignore").decode().upper().split()
    )


def records(raw, resource):
    legacy_oem = {"216876-24-contratos-actividad-csv", "216876-95-contratos-actividad-csv"}
    fallback = "cp850" if resource["name"] in legacy_oem else "cp1252"
    for encoding in ("utf-8-sig", fallback, "latin-1"):
        try:
            content = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise ValueError(f"Unknown text encoding for {resource['name']}")
    stream = io.StringIO(content)
    preamble = csv.reader(stream, delimiter=";")
    awards = None
    for header in preamble:
        fields = [fold(field) for field in header]
        awards = next((name for name in fields if name.startswith("ADJUDICATARIO")), None)
        if awards is not None and "OBJETO DEL CONTRATO" in fields:
            break
        if {"DESCRIPCION CONTRATO", "NIF/CIF ADJUDICATARIO", "NOMBRE/RAZON SOCIAL"} <= set(fields):
            break
    else:
        raise ValueError(f"Unrecognized contract layout: {resource['name']}")
    rows = csv.DictReader(stream, fieldnames=fields, delimiter=";")
    header_lines = preamble.line_num
    document_hash = hashlib.sha256(raw).hexdigest()
    stats = {
        "raw_rows": 0,
        "rows_without_corporate_id": 0,
        "reviewed_topic_rows": 0,
        "rows_without_contract_identifier": 0,
    }
    result = []
    for row in rows:
        if not any(row.values()):
            continue
        stats["raw_rows"] += 1
        subject = (
            row.get("OBJETO CB/CESDA")
            or row.get("OBJETO C.B.")
            or row.get("OBJETO DERIVADO")
            or row.get("OBJETO DEL CONTRATO")
            or row.get("DESCRIPCION CONTRATO")
            or ""
        )
        contract_kind = row.get("TIPO DE CONTRATO") or row.get("TIPO CONTRATO") or ""
        if COMMUNITY.search(subject):
            role = (
                "administrador_fincas"
                if re.search(r"administraci[oó]n de fincas", subject, re.I)
                else "tecnico_consultoria"
            )
        elif REHABILITATION.search(subject) and BUILDING.search(subject):
            role = (
                "rehabilitador_general" if fold(contract_kind) == "OBRAS" else "tecnico_consultoria"
            )
        elif LIFT.search(subject):
            role = (
                "especialista_obra"
                if fold(contract_kind) in {"OBRAS", "SERVICIOS"}
                else "proveedor_auxiliar"
            )
        else:
            continue
        stats["reviewed_topic_rows"] += 1
        if awards:
            legal_entity = (row[awards] or "").strip()
        else:
            legal_entity = f"({(row['NIF/CIF ADJUDICATARIO'] or '').strip()}) {row['NOMBRE/RAZON SOCIAL'] or ''}"
        company = CORPORATE.fullmatch(legal_entity.strip())
        if company is None:
            stats["rows_without_corporate_id"] += 1
            continue
        nif, entity = company.groups()
        accession = (
            row.get("N. DE CONTRATO DEL CB/CESDA")
            or row.get("N. DE CONTRATO DEL C.B.")
            or row.get("NUMERO DERIVADO")
            or row.get("NUMERO CONTRATO")
            or row.get("N. DE REGISTRO DE CONTRATO")
            or row.get("Nº DE REGISTRO DE CONTRATO")
            or row.get("N. DE EXPEDIENTE")
            or ""
        ).strip()
        if not accession:
            stats["rows_without_contract_identifier"] += 1
            continue
        published = (
            row.get("FECHA DE INSCRIPCION")
            or row.get("FECHA DE FORMALIZACION CB/CESDA")
            or row.get("FECHA DE FORMALIZACION C.B.")
            or row.get("FECHA FORMALIZACION DERIVADO")
            or row.get("FECHA FORMALIZACION")
            or ""
        )
        if published:
            for fmt in ("%d/%m/%y", "%d/%m/%Y", "%Y-%m-%d"):
                try:
                    published = datetime.strptime(published, fmt).date().isoformat()
                    break
                except ValueError:
                    pass
            else:
                published = ""
        result.append(
            {
                "id_evidencia": f"{resource['name']}:{accession}:{nif}:{role}",
                "entidad": entity,
                "clave_nombre": fold(entity),
                "nif_corporativo": nif,
                "rol": role,
                "nivel_evidencia": "B",
                "carril": "contratacion_publica_historica",
                "fecha_evidencia": published,
                "estado_fuente": "adjudicatario_registro_contratos",
                "especialidad": contract_kind,
                "expediente_o_registro": (
                    row.get("N. DE EXPEDIENTE CB/CESDA")
                    or row.get("N. DE EXPEDIENTE C.B.")
                    or row.get("N. DE EXPEDIENTE")
                    or row.get("NUMERO EXPEDIENTE")
                    or accession
                ),
                "localizador_fuente": f"registro {accession}; línea CSV {header_lines + rows.line_num}",
                "fuente_url": resource["url"],
                "detalle": subject,
                "archivo_origen": resource["name"],
                "familia_fuente": "Ayuntamiento Madrid contratación",
                "sha256_documento": document_hash,
                "licencia_reutilizacion": LICENSE,
            }
        )
    return result, stats


def harvest_contracts(output, delay):
    metadata = json.loads(_fetch(METADATA, "application/json"))
    if not metadata["success"] or "CC BY 4.0" not in metadata["result"]["license_title"]:
        raise ValueError("CC BY 4.0 was not confirmed in Madrid catalog metadata")
    raw_dir = output / "contracts_raw"
    raw_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    normalized = output / "normalized"
    normalized.mkdir(exist_ok=True, mode=0o700)
    logs = []
    merged = {}
    for resource in metadata["result"]["resources"]:
        if resource.get("format") != "CSV" or not REGISTER.match(resource.get("description") or ""):
            continue
        url = urlsplit(resource["url"])
        if (url.scheme, url.netloc) != ("https", "datos.madrid.es"):
            raise ValueError(f"Unexpected procurement download origin: {url.netloc}")
        path = raw_dir / f"{resource['name']}.csv"
        log = {
            "resource": resource["name"],
            "source_url": resource["url"],
            "catalog_title": resource["description"],
        }
        try:
            if not path.exists():
                raw = _fetch(resource["url"], "text/csv")
                path.write_bytes(raw)
                path.chmod(0o600)
            else:
                raw = path.read_bytes()
            items, stats = records(raw, resource)
            for item in items:
                merged.setdefault(item["id_evidencia"], item)
            log.update(stats, productive_records=len(items), status="processed")
        except (urllib.error.URLError, TimeoutError) as error:
            log.update(status="access_blocked", reason=str(error))
        except (ValueError, csv.Error) as error:
            log.update(status="layout_pending", reason=str(error))
        logs.append(log)
        if log["status"] == "access_blocked":
            break
        time.sleep(delay)
    audit = output / "contracts_productivity.json"
    audit.write_text(json.dumps(logs, indent=2, ensure_ascii=False), encoding="utf-8")
    audit.chmod(0o600)
    destination = normalized / "Madrid_Contratos_Evidencias_barrido_masivo.csv"
    temporary = output / "contract_observations.tmp"
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        temporary.chmod(0o600)
        writer = csv.DictWriter(handle, FIELDS, delimiter=";")
        writer.writeheader()
        writer.writerows(merged.values())
    temporary.replace(destination)
    print(json.dumps({"resources": len(logs), "observations": len(merged)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--delay", default=0.25, type=float)
    args = parser.parse_args()
    if args.delay < 0:
        parser.error("Choose a nonnegative delay")
    harvest_contracts(args.output, args.delay)


if __name__ == "__main__":
    main()
