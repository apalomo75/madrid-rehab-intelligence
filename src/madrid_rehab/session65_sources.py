"""Private acquisition of corporate activity observations from the official BORME."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
import unicodedata
import urllib.error
import xml.etree.ElementTree as ET
from datetime import date, timedelta
from pathlib import Path
from urllib.parse import urlsplit

from madrid_rehab.session64_borme_acquisition import BASE_API, LICENSE, _fetch, _items

ROLE_PATTERNS = {
    "administrador_fincas": (
        r"administraci[oó]n\s+(?:de\s+)?fincas",
        r"(?:gesti[oó]n|administraci[oó]n)\s+de\s+comunidades\s+de\s+propietarios",
    ),
    "rehabilitador_general": (
        r"rehabilitaci[oó]n\s+(?:integral\s+|energ[eé]tica\s+)?de\s+"
        r"(?:todo\s+tipo\s+de\s+)?(?:edificios|viviendas|inmuebles|fachadas)",
        r"rehabilitaci[oó]n\s+edificatoria",
    ),
    "especialista_obra": (
        r"(?:reparaci[oó]n|rehabilitaci[oó]n|impermeabilizaci[oó]n|aislamiento)\s+de\s+"
        r"(?:fachadas|cubiertas|tejados)",
        r"(?:instalaci[oó]n|mantenimiento|reparaci[oó]n|conservaci[oó]n)\s+de\s+ascensores",
    ),
}
OBJECT = re.compile(
    r"(?:Objeto social|(?:Ampliaci[oó]n|Cambio|Modificaci[oó]n)(?: del?)? objeto social)\s*[:.]\s*"
    r"(.+?)(?=\s+(?:Domicilio|Capital|Nombramientos|Datos registrales|Ceses/Dimisiones|"
    r"Revocaciones|Declaraci[oó]n de unipersonalidad|Otros conceptos)\s*[.:]|$)",
    re.IGNORECASE,
)
HEADING = re.compile(r"(\d+)\s*-\s*(.+)")
SHEET = re.compile(r"\bH\s+M\s*(\d+)\b")
FIELDS = (
    "id_evidencia",
    "entidad",
    "clave_nombre",
    "nif_corporativo",
    "rol",
    "nivel_evidencia",
    "carril",
    "fecha_evidencia",
    "estado_fuente",
    "especialidad",
    "expediente_o_registro",
    "localizador_fuente",
    "fuente_url",
    "detalle",
    "archivo_origen",
    "familia_fuente",
    "sha256_documento",
    "licencia_reutilizacion",
)


def _madrid_items(payload):
    for daily in _items(payload["data"]["sumario"].get("diario")):
        for section in _items(daily.get("seccion")):
            if section.get("codigo") != "A":
                continue
            for item in _items(section.get("item")):
                if item.get("titulo", "").strip().casefold() not in {"madrid", "madrid capital"}:
                    continue
                url = item["url_xml"]
                if isinstance(url, dict):
                    url = url["texto"]
                parts = urlsplit(url)
                if (parts.scheme, parts.netloc, parts.path) != (
                    "https",
                    "www.boe.es",
                    "/diario_borme/xml.php",
                ):
                    raise ValueError(f"Unexpected BORME document location: {url}")
                yield item["identificador"], url


def _object_records(raw, document, url, published):
    document_hash = hashlib.sha256(raw).hexdigest()
    root = ET.fromstring(raw)
    nodes = root.find("texto")
    if nodes is None:
        raise ValueError(f"No texto element in {document}")
    heading = None
    for node in nodes:
        kind = node.get("class")
        line = " ".join("".join(node.itertext()).split())
        if kind == "articulo":
            heading = HEADING.fullmatch(line)
            continue
        if kind != "parrafo" or heading is None:
            continue
        match = OBJECT.search(line)
        if not match:
            continue
        ordinal, entity = heading.groups()
        entity = entity.rstrip(".")
        sheet = SHEET.search(line)
        for role, expressions in ROLE_PATTERNS.items():
            terms = sorted(
                {
                    found.group(0).lower()
                    for expression in expressions
                    for found in re.finditer(expression, match.group(1), re.IGNORECASE)
                }
            )
            if not terms:
                continue
            key = " ".join(
                re.findall(
                    r"[A-Z0-9]+",
                    unicodedata.normalize("NFKD", entity)
                    .encode("ascii", "ignore")
                    .decode()
                    .upper(),
                )
            )
            yield {
                "id_evidencia": f"{document}:{ordinal}:{role}",
                "entidad": entity,
                "clave_nombre": key,
                "rol": role,
                "nivel_evidencia": "C",
                "carril": "objeto_social_registral",
                "fecha_evidencia": published.isoformat(),
                "estado_fuente": "objeto_inscrito_no_verifica_actividad_actual",
                "especialidad": " | ".join(terms),
                "expediente_o_registro": f"M {sheet.group(1)}" if sheet else "",
                "localizador_fuente": ordinal,
                "fuente_url": url,
                "detalle": "Mención expresa en objeto social publicado; sin verificación de servicios actuales",
                "archivo_origen": document,
                "familia_fuente": "BORME BOE",
                "sha256_documento": document_hash,
                "licencia_reutilizacion": LICENSE,
            }


def harvest(start, end, output, delay, excluded):
    checkpoint = output / "checkpoints"
    checkpoint.mkdir(parents=True, exist_ok=True, mode=0o700)
    current = start
    try:
        while current <= end:
            key = current.strftime("%Y%m%d")
            path = checkpoint / f"{key}.json"
            if path.exists() or key in excluded:
                current += timedelta(days=1)
                continue
            summary = BASE_API.format(key)
            status = {"date": key, "summary_url": summary, "documents": [], "records": []}
            try:
                raw = _fetch(summary, "application/json")
            except urllib.error.HTTPError as error:
                if error.code != 404:
                    raise
                status["status"] = "no_issue_404"
            else:
                payload = json.loads(raw)
                if str(payload["status"]["code"]) != "200":
                    raise ValueError(f"Unexpected BORME response for {summary}")
                status["summary_sha256"] = hashlib.sha256(raw).hexdigest()
                for document, url in _madrid_items(payload):
                    time.sleep(delay)
                    xml = _fetch(url, "application/xml")
                    status["documents"].append(
                        {
                            "identifier": document,
                            "url": url,
                            "sha256": hashlib.sha256(xml).hexdigest(),
                        }
                    )
                    status["records"].extend(_object_records(xml, document, url, current))
                status["status"] = "processed" if status["documents"] else "no_madrid_section_a"
            temporary = path.with_suffix(".tmp")
            temporary.write_text(json.dumps(status, ensure_ascii=False), encoding="utf-8")
            temporary.chmod(0o600)
            temporary.replace(path)
            current += timedelta(days=1)
            time.sleep(delay)
    finally:
        _compile(output, checkpoint)


def _compile(output, checkpoint):
    normal = output / "normalized"
    normal.mkdir(exist_ok=True, mode=0o700)
    records = normal / "BORME_Evidencias_barrido_masivo.csv"
    temporary = output / "borme_observations.tmp"
    count = 0
    days = 0
    documents = 0
    with temporary.open("w", encoding="utf-8", newline="") as handle:
        temporary.chmod(0o600)
        writer = csv.DictWriter(handle, FIELDS, delimiter=";")
        writer.writeheader()
        seen = set()
        for path in sorted(checkpoint.glob("*.json")):
            status = json.loads(path.read_text(encoding="utf-8"))
            days += 1
            documents += len(status["documents"])
            for row in status["records"]:
                identifier = row["id_evidencia"]
                if identifier not in seen:
                    writer.writerow(row)
                    seen.add(identifier)
                    count += 1
    temporary.replace(records)
    print(json.dumps({"days": days, "documents": documents, "records": count}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", required=True, type=date.fromisoformat)
    parser.add_argument("--end", required=True, type=date.fromisoformat)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--delay", default=0.25, type=float)
    parser.add_argument("--exclude", type=Path)
    parser.add_argument("--compile-only", action="store_true")
    args = parser.parse_args()
    if args.start > args.end or args.delay < 0:
        parser.error("Choose an ordered date range and a nonnegative delay")
    excluded = set()
    if args.exclude is not None:
        excluded = set(args.exclude.read_text(encoding="utf-8").split())
    if args.compile_only:
        _compile(args.output, args.output / "checkpoints")
    else:
        harvest(args.start, args.end, args.output, args.delay, excluded)


if __name__ == "__main__":
    main()
