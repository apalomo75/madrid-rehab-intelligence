"""Reproduce the reviewed ERRP programme acts from the private BOCM capture."""

import argparse
import csv
import hashlib
import json
import re
import subprocess
from datetime import datetime
from pathlib import Path

INDEX = "https://www.comunidad.madrid/vivienda/entornos-residenciales-rehabilitacion-programada-errp-programa-1"
LIMIT = "2028-06-30"
EXECUTION = "modificacion_plazo_ejecucion"
REVIEW = (
    (
        "20241123-2",
        "Pozuelo de Alarcón",
        "28115",
        "Distrito I y Húmera (Distrito II). Fase I",
        "",
        "convenio_institucional_publicado",
        "",
        "",
        "",
    ),
    (
        "20241126-21",
        "Getafe",
        "28065",
        "Barrio Juan de la Cierva. Fase I",
        "785768",
        "ampliacion_plazo_solicitudes_historica",
        "2025-03-27",
        "",
        "",
    ),
    (
        "20241205-34",
        "Fuenlabrada",
        "28058",
        "Distrito Centro y San Esteban. Fase I",
        "734890|734755|734753",
        "ampliacion_credito_presupuestario",
        "",
        "",
        "4604550.00",
    ),
    (
        "20241209-16",
        "Nuevo Baztán",
        "28100",
        "Residencial. Fase I",
        "793303",
        "ampliacion_plazo_solicitudes_historica",
        "2025-05-05",
        "",
        "",
    ),
    (
        "20241212-76",
        "Torrejón de Ardoz",
        "28148",
        "Barrio Torrepista. Fase I",
        "800637|800646",
        "convocatoria_y_bases_publicadas_historicas",
        "",
        "2024/2024/1/640832/000 | 2024/2024/1/640833/000",
        "3398450.00",
    ),
    (
        "20241212-78",
        "Torrejón de Ardoz",
        "28148",
        "Verdefronteras, Inta-Cobos y San José-Rosario",
        "743991",
        "modificacion_dotacion_municipal",
        "",
        "2024/2024/1/640814/000",
        "20762650.00",
    ),
    (
        "20260629-58",
        "Aranjuez",
        "28013",
        "Casco Antiguo y Barraca de Federico García Lorca y Glorieta del Clavel. Fase I",
        "728890",
        "modificacion_plazo_ejecucion_condicionada",
        LIMIT,
        "Decreto 3403",
        "",
    ),
    (
        "20260629-82",
        "",
        "",
        "Mancomunidad Intermunicipal Sierra del Rincón",
        "",
        EXECUTION,
        LIMIT,
        "Convocatoria 01/2024",
        "",
    ),
    (
        "20260630-77",
        "Pinto",
        "28113",
        "Pinto. Fase I",
        "817423|819894|819911",
        EXECUTION,
        LIMIT,
        "7/99-1/2026",
        "",
    ),
    (
        "20260630-78",
        "Pinto",
        "28113",
        "Pinto. Fase I",
        "852428|852446|852440",
        EXECUTION,
        LIMIT,
        "7/99-2/2026",
        "",
    ),
    (
        "20260630-86",
        "Torres de la Alameda",
        "28154",
        "Casco Urbano. Fase I",
        "801131",
        EXECUTION,
        LIMIT,
        "2026-1541",
        "",
    ),
    (
        "20260701-42",
        "Alcorcón",
        "28007",
        "Hogar 68, Virgen de Icíar, Universidad Popular, Torres Bellas y San José de Valderas",
        "727323|726657|726658",
        EXECUTION,
        LIMIT,
        "",
        "",
    ),
    (
        "20260701-43",
        "Collado Villalba",
        "28047",
        "El Gorronal. Fase I",
        "760376|759718|759719",
        EXECUTION,
        LIMIT,
        "",
        "",
    ),
    (
        "20260701-44",
        "Fuenlabrada",
        "28058",
        "Distrito Centro y San Esteban. Fase I",
        "734890|734755|734753",
        EXECUTION,
        LIMIT,
        "",
        "",
    ),
    (
        "20260701-45",
        "Getafe",
        "28065",
        "Barrio Juan de la Cierva. Fase I",
        "785768",
        EXECUTION,
        LIMIT,
        "",
        "",
    ),
    (
        "20260701-46",
        "Pozuelo de Alarcón",
        "28115",
        "Distrito I y Húmera (Distrito II). Fase I",
        "810930",
        EXECUTION,
        LIMIT,
        "",
        "",
    ),
    (
        "20260701-47",
        "Nuevo Baztán",
        "28100",
        "Residencial. Fase I",
        "793303|793132|793133",
        EXECUTION,
        LIMIT,
        "",
        "",
    ),
    (
        "20260701-48",
        "Madrid",
        "28079",
        "Puerto Chico, Colonia de la Prensa-Eugenia de Montijo-Colonias Tercio y Terol, Orcasitas y Fuencarral",
        "691556|690987|690988",
        EXECUTION,
        LIMIT,
        "",
        "",
    ),
    (
        "20260701-49",
        "Getafe",
        "28065",
        "Las Margaritas y Fátima-La Alhóndiga. Fase I",
        "704318|703968|703969",
        EXECUTION,
        LIMIT,
        "",
        "",
    ),
    (
        "20260701-92",
        "",
        "",
        "Mancomunidad de Servicios Valle Norte del Lozoya",
        "813400",
        "modificacion_inicial_informacion_publica",
        LIMIT,
        "Convocatoria 01/2025",
        "",
    ),
    (
        "20260703-58",
        "Las Rozas de Madrid",
        "28127",
        "Colonia Las Vírgenes",
        "764514",
        "modificacion_plazo_ejecucion_y_justificacion",
        LIMIT,
        "",
        "",
    ),
)
MONTHS = {"03": "marzo", "05": "mayo", "06": "junio"}
FIELDS = (
    "id_observacion",
    "codigo_ine",
    "municipio",
    "tipo",
    "estado",
    "programa",
    "ambito",
    "expediente",
    "fecha_evidencia",
    "fecha_hito_o_limite",
    "bdns_convocatoria",
    "credito_presupuestario_programa_eur",
    "tipo_importe",
    "localizador",
    "fuente_url",
    "fuente_catalogo",
    "documento_sha256",
    "limitacion",
)


def rows_from_capture(capture):
    urls = json.loads((capture / "index_urls.json").read_text())
    for item in REVIEW:
        doc, municipality, ini, area, calls, state, deadline, case, amount = item
        identifier = "BOCM-" + doc
        staged = urls[identifier]
        if staged["previous"]:
            raise ValueError(f"{identifier} already referenced in reconciliation")
        pdf = capture / (identifier + ".pdf")
        content = subprocess.check_output(["pdftotext", "-layout", str(pdf), "-"], text=True)
        text = " ".join(re.sub(r"-\s*\n\s*", "", content).split()).casefold()
        for call in filter(None, calls.split("|")):
            if not re.search(rf"\b{call}\b", text):
                raise ValueError(f"{identifier} missing published call {call}")
        if deadline:
            year, month, day = deadline.split("-")
            if f"{int(day)} de {MONTHS[month]} de {year}" not in text:
                raise ValueError(f"{identifier} missing published deadline {deadline}")
        with pdf.open("rb") as f:
            sha = hashlib.file_digest(f, "sha256").hexdigest()
        yield (
            identifier,
            ini,
            municipality,
            "programa_errp_convenio" if "convenio" in state else "convocatoria_errp",
            state,
            "ERRP Programa 1 · RD 853/2021 · " + area,
            area,
            case,
            datetime.strptime(doc[:8], "%Y%m%d").date().isoformat(),
            deadline,
            calls,
            amount,
            "credito_de_convocatoria" if amount else "",
            identifier,
            staged["url"],
            INDEX,
            sha,
            "Acto de programa. Ámbito y límite publicados en el documento. "
            "La fecha de evidencia corresponde a su publicación en BOCM.",
        )


def run(capture, output):
    rows = list(rows_from_capture(capture))
    with output.open("x", encoding="utf-8", newline="") as file:
        output.chmod(0o600)
        writer = csv.writer(file, delimiter=";")
        writer.writerow(FIELDS)
        writer.writerows(rows)
    return len(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(run(args.capture, args.output))


if __name__ == "__main__":
    main()
