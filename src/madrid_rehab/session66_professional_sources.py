"""Stage evidence from the Madrid energy inspection register and BORME checkpoints."""

from __future__ import annotations

import argparse
from collections import Counter
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

from madrid_rehab.session64_borme_acquisition import LICENSE, _fetch
from madrid_rehab.session65_professionals import legal_key, name_key

RITE_URL = (
    "https://www.comunidad.madrid/docs/2026-10/"
    "ultimo-listado-agentes-cualificados-inspeccion-periodica.pdf"
    "?VersionId=LIEEVDJzoxB.wIFQfHFHZnGRYSOgSsUH"
)
RITE_CATALOGUE = (
    "https://www.comunidad.madrid/energia/"
    "agentes-pueden-realizar-inspecciones-eficiencia-energetica-calefaccion-o-climatizacion"
)
RITE_TERMS = "Comunidad de Madrid, autoría y fecha de extracción. https://www.comunidad.madrid/atencion-ciudadano/aviso-legal-privacidad"
CLM_URL = (
    "https://vivienda.castillalamancha.es/sites/default/files/2026-03/AR3_PUBLICACION%20WEB.pdf"
)
CLM_TERMS = "Junta de Comunidades de Castilla-La Mancha, atribución, fecha y preservación del sentido. https://datosabiertos.castillalamancha.es/aviso-legal"
BORME_TERMS = LICENSE + " https://www.boe.es/datosabiertos/faq/borme.php?lang=es"
NS = {"pdf": "http://www.w3.org/1999/xhtml"}
MARKERS = {
    "empresa mantenedora": "Empresa mantenedora",
    "técnico titulado": "Técnico titulado",
    "organismo de control": "Organismo de Control",
}
ROLES = {
    "administrador_fincas": "administrator",
    "rehabilitador_general": "rehabilitator",
    "especialista_obra": "auxiliary",
}


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def write_jsonl(path: Path, records: list[dict]) -> None:
    temporary = path.with_suffix(".tmp")
    with temporary.open("w", encoding="utf-8") as handle:
        temporary.chmod(0o600)
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")
    temporary.replace(path)


def source(source_id, url, path, terms, examined, municipality=""):
    return {
        "id": source_id,
        "url": url,
        "path": str(path),
        "sha256": sha256(path.read_bytes()),
        "terms": terms,
        "municipality": municipality,
        "examined": examined,
        "retrieved_at": datetime.fromtimestamp(path.stat().st_mtime).astimezone().isoformat(),
    }


def positioned_words(page):
    return [
        (float(word.get("yMin")), float(word.get("xMin")), word.text)
        for word in page.findall(".//pdf:word", NS)
        if word.text
    ]


def columns(words):
    values = [[], [], [], []]
    for _, x, item in sorted(words):
        if 185 <= x < 334:
            values[0].append(item)
        elif 334 <= x < 495:
            values[1].append(item)
        elif 495 <= x < 646:
            values[2].append(item)
        elif 646 <= x < 780:
            values[3].append(item)
    return [" ".join(column) for column in values]


def rite_rows(pdf: Path):
    result = subprocess.run(
        ["pdftotext", "-bbox-layout", str(pdf), "-"],
        check=True,
        capture_output=True,
    )
    root = ET.fromstring(result.stdout)
    for page_number, page in enumerate(root.findall(".//pdf:page", NS), 1):
        words = positioned_words(page)
        labels = {}
        for y, x, word in sorted(words):
            if 73 <= x < 180:
                labels.setdefault(y, []).append(word)
        anchors = []
        for y, items in labels.items():
            literal = " ".join(items).removesuffix(" /").casefold()
            if literal in MARKERS:
                anchors.append((y, MARKERS[literal]))
        for index, (y, literal) in enumerate(anchors):
            lower = (anchors[index - 1][0] + y) / 2 if index else y - 25
            upper = (anchors[index + 1][0] + y) / 2 if index + 1 < len(anchors) else y + 22
            name, address, locality, phones = columns(
                (word for word in words if lower < word[0] <= upper)
            )
            yield page_number, index + 1, literal, name, address, locality, phones


def stage_rite(staging: Path):
    path = staging / "professional_regional" / "rite.pdf"
    source_id = "cam:rite:inspection:2026-10"
    records = []
    review = []
    counts = Counter()
    seen = set()
    for page, ordinal, literal, name, address, locality, phones in rite_rows(path):
        counts["examined"] += 1
        locator = f"página {page}, fila {ordinal}"
        if literal == "Técnico titulado":
            counts["technical_person_excluded"] += 1
            continue
        corporate_key = legal_key(name)
        if not corporate_key and re.search(r"\bS\.?\s*(?:L\.?\s*L|A\.?\s*E)\.?$", name, re.I):
            corporate_key = name_key(name)
        if not corporate_key:
            review.append((locator, "denominación jurídica sin resolver"))
            counts["legal_identity_pending"] += 1
            continue
        match = re.fullmatch(r"(\d{5})\s+(.+)", locality)
        if not match:
            review.append((locator, "formato territorial no conciliado"))
            counts["territory_pending"] += 1
            postal, municipality = "", ""
        else:
            postal, municipality = match.groups()
            municipality = municipality.strip(" .-–")
            if postal[:2] != "28":
                counts["listed_address_other_province"] += 1
                municipality = ""
            elif municipality in {"Mataelpino", "Villafranca del Castillo"}:
                counts["listed_locality_not_municipality"] += 1
                municipality = ""
            elif re.search(r"\d", municipality):
                review.append((locator, "más de un código postal en la fila"))
                counts["territory_pending"] += 1
                municipality = ""
        key = sha256("|".join((corporate_key, literal, address, locality)).encode("utf-8"))
        if key in seen:
            counts["document_duplicates"] += 1
            continue
        seen.add(key)
        phone = next(iter(re.findall(r"(?<!\d)9\d{8}(?!\d)", phones)), "")
        records.append(
            {
                "source": source_id,
                "kind": "professional",
                "key": f"{source_id}:{key}",
                "locator": locator,
                "status": "agente_cualificado_inspeccion_periodica_termica",
                "municipality": municipality,
                "address": address,
                "name": name,
                "role": "auxiliary",
                "payload": {
                    "evidence_level": "A",
                    "legal_name": name,
                    "office_type": "dirección publicada en listado, sin confirmar domicilio social",
                    "postal_code": postal,
                    "locality_literal": locality,
                    "phone": phone,
                    "role_literal": literal,
                    "scope": "Comunidad de Madrid; instalaciones térmicas de potencia útil superior a 70 kW",
                    "publication_month": "2026-10",
                    "catalogue": RITE_CATALOGUE,
                },
            }
        )
    counts["staged"] = len(records)
    write_jsonl(
        staging / "professional_rite_sources.jsonl",
        [source(source_id, RITE_URL, path, RITE_TERMS, counts["examined"])],
    )
    write_jsonl(staging / "professional_rite_records.jsonl", records)
    log = staging / "professional_regional" / "rite_review.csv"
    with log.open("w", encoding="utf-8", newline="") as handle:
        log.chmod(0o600)
        writer = csv.writer(handle)
        writer.writerow(("locator", "review"))
        writer.writerows(review)
    print(json.dumps(counts, ensure_ascii=False))


def stage_borme(staging: Path, year: str, suffix: str, months: set[str], excluded: set[str]):
    folder = staging / f"professional_borme_{year}"
    raw_path = folder / "raw_productive_documents"
    raw_path.mkdir(exist_ok=True, mode=0o700)
    sources, records = [], []
    days = document_count = historical_acts = 0
    for checkpoint in sorted((folder / "checkpoints").glob("*.json")):
        if checkpoint.stem[4:6] not in months:
            continue
        result = json.loads(checkpoint.read_text(encoding="utf-8"))
        days += 1
        document_count += len(result["documents"])
        for document in result["documents"]:
            selected = [
                row for row in result["records"] if row["archivo_origen"] == document["identifier"]
            ]
            historical_acts += sum(row["id_evidencia"] in excluded for row in selected)
            selected = [row for row in selected if row["id_evidencia"] not in excluded]
            if not selected:
                continue
            doc_id = document["identifier"]
            path = raw_path / f"{doc_id}.xml"
            if not path.exists():
                raw = _fetch(document["url"], "application/xml")
                if sha256(raw) != document["sha256"]:
                    raise ValueError(f"BORME document changed: {doc_id}")
                with path.open("xb") as handle:
                    path.chmod(0o600)
                    handle.write(raw)
            metadata = source(doc_id, document["url"], path, BORME_TERMS, len(selected))
            if metadata["sha256"] != document["sha256"]:
                raise ValueError(f"BORME document changed: {doc_id}")
            sources.append(metadata)
            for row in selected:
                name = row["entidad"]
                records.append(
                    {
                        "source": doc_id,
                        "kind": "professional",
                        "key": row["id_evidencia"],
                        "locator": row["localizador_fuente"],
                        "status": row["estado_fuente"],
                        "date": row["fecha_evidencia"],
                        "name": name,
                        "case_id": row["expediente_o_registro"],
                        "role": ROLES[row["rol"]],
                        "payload": {
                            "evidence_level": "C",
                            "legal_name": name,
                            "name_key": name_key(name),
                            "registry_sheet": row["expediente_o_registro"],
                            "role_literal": row["rol"],
                            "specialty": row["especialidad"],
                            "scope": "Registro Mercantil de Madrid; municipio no acreditado",
                        },
                    }
                )
    write_jsonl(staging / f"professional_borme_{suffix}_sources.jsonl", sources)
    write_jsonl(staging / f"professional_borme_{suffix}_records.jsonl", records)
    stats = {
        "dates_consulted": days,
        "documents_examined": document_count,
        "productive_documents": len(sources),
        "historical_acts_excluded": historical_acts,
        "records": len(records),
        "roles": dict(Counter(record["role"] for record in records)),
    }
    print(json.dumps(stats, ensure_ascii=False))


def stage_clm(staging: Path):
    source_id = "jccm:ar3:2026-03"
    path = staging / "professional_clm" / "ar3.pdf"
    result = subprocess.run(
        ["pdftotext", "-layout", str(path), "-"],
        check=True,
        capture_output=True,
        text=True,
    )
    records = []
    examined = 0
    for page, page_text in enumerate(result.stdout.split("\f"), 1):
        for line_num, line in enumerate(page_text.splitlines(), 1):
            fields = re.split(r"\s{2,}", line.strip())
            if len(fields) < 3 or fields[0] != "MADRID":
                continue
            examined += 1
            _, locality, name, *contacts = fields
            corporate = legal_key(name) or name.endswith(" SLNE")
            if not corporate and name != "PROVIVIENDA":
                continue
            municipality = {
                "ROZAS DE MADRID, LAS": "Las Rozas de Madrid",
                "RIVAS-VACIAMADRID": "Rivas-Vaciamadrid",
            }.get(locality, locality.title().replace(" De ", " de ").replace(" Los ", " los "))
            phone = next((value for value in contacts if re.fullmatch(r"9\d{8}", value)), "")
            email = next(
                (
                    value.lower()
                    for value in contacts
                    if re.fullmatch(
                        r"(?:info|administracion|gerencia|gestion|comunicacion|notificaciones\.esco|financiero|juridico|nextgen)@[^\s]+",
                        value,
                        re.I,
                    )
                ),
                "",
            )
            records.append(
                {
                    "source": source_id,
                    "kind": "professional",
                    "key": f"{source_id}:{name_key(name)}:{name_key(locality)}",
                    "locator": f"página {page}, línea {line_num}",
                    "status": "agente_rehabilitacion_inscrito_programa_3_castilla_la_mancha",
                    "municipality": municipality,
                    "name": name,
                    "role": "rehabilitator",
                    "payload": {
                        "evidence_level": "A",
                        "legal_name": name if corporate else "",
                        "phone": phone,
                        "email": email,
                        "role_literal": "agente de rehabilitación inscrito",
                        "locality_literal": locality,
                        "scope": "Programa 3 de Castilla-La Mancha; localidad madrileña según listado",
                        "limitation": "La inscripción declara una función en ese programa; no acredita obra, contacto con comunidad ni elegibilidad en Madrid.",
                    },
                }
            )
    if not records:
        raise ValueError("No organizations identified in the Madrid section of CLM AR3")
    write_jsonl(
        staging / "professional_clm_sources.jsonl",
        [source(source_id, CLM_URL, path, CLM_TERMS, examined)],
    )
    write_jsonl(staging / "professional_clm_records.jsonl", records)
    print(json.dumps({"madrid_rows_examined": examined, "staged_organizations": len(records)}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("family", choices=("rite", "borme", "clm"))
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--year", default="2023")
    parser.add_argument("--batch")
    parser.add_argument("--exclude-acts", type=Path)
    parser.add_argument("--months", default="01,02,03,04,05,06,07,08,09,10,11,12")
    args = parser.parse_args()
    if args.family == "rite":
        stage_rite(args.staging)
    elif args.family == "clm":
        stage_clm(args.staging)
    else:
        stage_borme(
            args.staging,
            args.year,
            args.batch or args.year,
            set(args.months.split(",")),
            set(args.exclude_acts.read_text(encoding="utf-8").split())
            if args.exclude_acts
            else set(),
        )


if __name__ == "__main__":
    main()
