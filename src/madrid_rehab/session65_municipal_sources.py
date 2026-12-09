"""Acquire new municipal residential acts with an explicit community applicant category."""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
from datetime import date
from pathlib import Path
from urllib.parse import urlsplit

import pyarrow.parquet as pq

from madrid_rehab.session64_borme_acquisition import _fetch

DATASETS = {
    "640505-0-licencias-urbanisticas-otorgadas": (
        "640505-1-licencias-urbanisticas-otorgadas",
        "licencia_residencial",
        "otorgada",
        "FECHA_FIRMA_RESOLUCION - ",
    ),
    "133556-0-declaraciones-responsables": (
        "133556-0-declaraciones-responsables",
        "declaracion_responsable_residencial",
        "presentada_no_equivale_a_autorizacion",
        "FECHA_ALTA_EXPEDIENTE - ",
    ),
}
HOST = "https://datos.madrid.es"
MONTHS = dict(
    zip(
        (
            "enero",
            "febrero",
            "marzo",
            "abril",
            "mayo",
            "junio",
            "julio",
            "agosto",
            "septiembre",
            "octubre",
            "noviembre",
            "diciembre",
        ),
        range(1, 13),
        strict=True,
    )
)
FIELDNAMES = (
    "id_observacion",
    "codigo_ine",
    "municipio",
    "tipo",
    "estado",
    "expediente",
    "direccion_publicada",
    "fecha_acto",
    "ndp_fuente",
    "entidad_o_programa",
    "organo_competente",
    "tipo_publicado",
    "fuente_url",
    "localizador",
    "comparacion_local",
    "sha256_documento",
    "licencia_reutilizacion",
)
SOURCE_FIELDS = (
    "Nº_EXPEDIENTE",
    "TIPO",
    "ORGANO_COMPETENTE",
    "PERSONA_INTERESADA",
    "VIA",
    "DIRECCION",
    "Nº",
    "NDP",
)


def act_date(row: dict, prefix: str) -> str:
    try:
        return date(
            int(row[prefix + "Año"]),
            MONTHS[row[prefix + "Mes"].strip().casefold()],
            int(row[prefix + "Día"]),
        ).isoformat()
    except (AttributeError, KeyError, TypeError, ValueError):
        return ""


def act_key(row: dict, prefix: str) -> tuple[str, str, str]:
    return tuple(str(row.get(field) or "").strip() for field in ("Nº_EXPEDIENTE", "NDP")) + (
        act_date(row, prefix),
    )


def baseline(path: Path, prefix: str) -> set[tuple[str, str, str]]:
    columns = ["Nº_EXPEDIENTE", "NDP", *(prefix + part for part in ("Año", "Mes", "Día"))]
    return {
        act_key(row, prefix)
        for batch in pq.ParquetFile(path).iter_batches(columns=columns)
        for row in batch.to_pylist()
    }


def package_keys(staging: Path) -> dict[str, set[tuple[str, str, str]]]:
    path = staging / "Madrid_Rehab_entrega_para_fusion/01_barridos_previos_para_append"
    with (path / "Tercer_barrido_general.csv").open(encoding="utf-8-sig", newline="") as file:
        by_kind: dict[str, set[tuple[str, str, str]]] = {}
        for row in csv.DictReader(file, delimiter=";"):
            if row["expediente"]:
                by_kind.setdefault(row["tipo"], set()).add(
                    (
                        row["expediente"],
                        row["ndp_fuente"],
                        row["fecha"],
                    )
                )
    return by_kind


def extract(
    raw: bytes, kind: str, state: str, prefix: str, source_url: str, old: set, zipped: set
) -> tuple[list[dict], dict]:
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";")
    if not set(SOURCE_FIELDS) <= set(reader.fieldnames or ()):
        raise ValueError(f"Unexpected columns in the official resource {source_url}")
    stats = dict.fromkeys(
        (
            "rows",
            "community_residential",
            "invalid_identity_or_date",
            "already_in_local_s10",
            "already_in_botdot",
            "repeated_in_source",
        ),
        0,
    )
    digest = hashlib.sha256(raw).hexdigest()
    outputs = []
    observed = set()
    for row in reader:
        stats["rows"] += 1
        if (
            "residencial" not in row["TIPO"].casefold()
            or row["PERSONA_INTERESADA"].casefold() != "comunidad de propietarios"
        ):
            continue
        stats["community_residential"] += 1
        case, ndp, day = act_key(row, prefix)
        if not case or not ndp or not day:
            stats["invalid_identity_or_date"] += 1
            continue
        if (case, ndp, day) in observed:
            stats["repeated_in_source"] += 1
            continue
        observed.add((case, ndp, day))
        matched_old = (case, ndp, day) in old
        matched_zip = (case, ndp, day) in zipped
        stats["already_in_local_s10"] += matched_old
        stats["already_in_botdot"] += matched_zip
        if matched_old or matched_zip:
            continue
        outputs.append(
            {
                "id_observacion": f"MADRID:{kind}:{case}:{ndp}:{day}",
                "codigo_ine": "28079",
                "municipio": "Madrid",
                "tipo": kind,
                "estado": state,
                "expediente": case,
                "direccion_publicada": " ".join(
                    row[field] for field in ("VIA", "DIRECCION", "Nº")
                ).strip(),
                "fecha_acto": day,
                "ndp_fuente": ndp,
                "entidad_o_programa": "Categoría del trámite: comunidad de propietarios",
                "organo_competente": row["ORGANO_COMPETENTE"],
                "tipo_publicado": row["TIPO"],
                "fuente_url": source_url,
                "localizador": f"línea CSV {reader.line_num}",
                "comparacion_local": "acto_no_en_cortes_comparados_por_expediente_ndp_y_fecha",
                "sha256_documento": digest,
                "licencia_reutilizacion": "Ayuntamiento de Madrid, CC BY 4.0, transformación S65",
            }
        )
    return outputs, {
        **stats,
        "source_url": source_url,
        "sha256": digest,
        "productive_records": len(outputs),
    }


def acquire(output: Path, staging: Path, administrative: Path) -> None:
    packaged = package_keys(staging)
    normalized = output / "normalized"
    normalized.mkdir(parents=True, mode=0o700, exist_ok=True)
    raw_dir = output / "municipal_raw"
    raw_dir.mkdir(exist_ok=True, mode=0o700)
    stats = {}
    for slug, (resource, kind, state, prefix) in DATASETS.items():
        metadata = json.loads(
            _fetch(f"{HOST}/api/3/action/package_show?id={slug}", "application/json")
        )
        catalog = metadata["result"]
        if not metadata["success"] or "CC BY 4.0" not in catalog["license_title"]:
            raise ValueError(f"Expected open license in the official catalog entry {slug}")
        source = next(item for item in catalog["resources"] if item["name"] == resource)
        url = urlsplit(source["url"])
        if (url.scheme, url.netloc) != ("https", "datos.madrid.es"):
            raise ValueError(f"Unexpected download origin {url.netloc}")
        raw = _fetch(source["url"], "text/csv")
        with (raw_dir / f"{resource}.csv").open("xb") as file:
            Path(file.name).chmod(0o600)
            file.write(raw)
        records, stats[kind] = extract(
            raw,
            kind,
            state,
            prefix,
            source["url"],
            baseline(administrative / f"{resource}.csv.parquet", prefix),
            packaged.get(kind, set()),
        )
        with (normalized / f"Madrid_{kind}.csv").open("x", encoding="utf-8", newline="") as file:
            Path(file.name).chmod(0o600)
            writer = csv.DictWriter(file, FIELDNAMES, delimiter=";")
            writer.writeheader()
            writer.writerows(records)
    log = output / "municipal_acts_productivity.json"
    with log.open("x", encoding="utf-8") as file:
        log.chmod(0o600)
        json.dump(stats, file, ensure_ascii=False, indent=2)
    print(json.dumps(stats, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("output", "staging", "administrative"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    acquire(args.output, args.staging, args.administrative)


if __name__ == "__main__":
    main()
