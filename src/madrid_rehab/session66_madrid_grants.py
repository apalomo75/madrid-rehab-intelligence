"""Stage published municipal awards and reconcile identifiers against S65."""

import argparse
import csv
import hashlib
import json
import sqlite3
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
from pathlib import Path

from madrid_rehab.bdns import normalize_nif
from madrid_rehab.session47_official import CITY_CALLS

CATALOG = "https://datos.madrid.es/dataset/300349-0-subvenciones"
URL = CATALOG + "/resource/300349-0-subvenciones-csv/download/300349-0-subvenciones-csv.csv"
SOURCE = "madrid_open_grants"
TERMS = "CC BY 4.0 · Ayuntamiento de Madrid · extracción y normalización S66"
CALLS = CITY_CALLS | {
    "834758",  # Plan Rehabilita 2025
    "647156",
    "647160",
    "647163",
    "719207",
    "719213",
    "793355",
    "793362",
    "793369",
    "620184",
    "681113",
    "753046",
    "792084",
    "823822",  # Instalaciones térmicas
    "753117",
    "823622",  # Plan Adapta: únicamente filas publicables
}


def signatures(db):
    known = defaultdict(set)
    for grant, call, nif, amount, awarded in db.execute(
        """SELECT grant_id,call_id,nif,amount_cents,granted_on FROM grant_observation
        WHERE nif IS NOT NULL AND source != ?""",
        (SOURCE,),
    ):
        known[(call, nif, amount, awarded)].add(grant)
    return known


def normalize(path, baseline):
    with sqlite3.connect(f"{baseline.resolve().as_uri()}?mode=ro", uri=True) as db:
        previous = {
            row_id: (grant, local_id, call, amount, awarded, nif)
            for row_id, grant, local_id, call, amount, awarded, nif in db.execute(
                """SELECT g.source_id, g.grant_id, json_extract(o.payload_json,'$.local_subsidy_id'),
                    g.call_id, g.amount_cents, g.granted_on, g.nif
                FROM grant_observation g JOIN observation o USING(source,source_id,record_type)
                WHERE g.source=?""",
                (SOURCE,),
            )
        }
        local_ids = {row[1] for row in previous.values() if row[1]}
        known = signatures(db)
        known_nifs = {nif for (nif,) in db.execute("SELECT nif FROM community")}
        botdot_calls = {
            call
            for (call,) in db.execute(
                """SELECT DISTINCT json_extract(o.payload_json,'$.CodigoBDNS')
                FROM s65_administrative_observation a JOIN s65_observation o USING(observation_id)
                WHERE a.administrative_kind='aid_observation'"""
            )
            if call
        }
    seen = set()
    seen_local = set()
    eligible = []
    metrics = Counter()
    with path.open(encoding="utf-8-sig", newline="") as stream:
        for index, row in enumerate(csv.DictReader(stream, delimiter=";"), start=2):
            metrics["examined"] += 1
            call = row["id_convocatoria"]
            if (
                call not in CALLS
                or "COMUNIDADES PROPIETARIOS" not in row["naturaleza_juridica_title"]
            ):
                continue
            if row["publicable"] != "SI":
                metrics["not_publicable"] += 1
                continue
            source_id = row["id"]
            local_id = row["id_subvencion"]
            if not (source_id.isdecimal() and local_id.isdecimal()) or source_id in seen:
                raise ValueError(f"Identificador municipal inválido o repetido en línea {index}")
            seen.add(source_id)
            seen_local.add((local_id, call))
            amount = Decimal(row["importe"])
            if (
                not amount.is_finite()
                or amount < 0
                or amount * 100 != amount.quantize(Decimal(".01")) * 100
            ):
                metrics["invalid_amount"] += 1
                continue
            cents = int(amount * 100)
            awarded = date.fromisoformat(row["fecha_adjudicacion"]).isoformat()
            published_nif = row["adjudicatario_id"].strip()
            nif = normalize_nif(published_nif) if published_nif.startswith("H") else None
            if source_id in previous:
                old = previous[source_id]
                if old[1:] == (local_id, call, cents, awarded, nif):
                    metrics["duplicates_same_municipal_id"] += 1
                    continue
                metrics["revised_municipal_row"] += 1
            elif local_id in local_ids:
                metrics["possible_local_id_overlap"] += 1
            candidates = sorted(known.get((call, nif, cents, awarded), []))
            data = {
                k: row[k]
                for k in (
                    "title",
                    "area_title",
                    "naturaleza_juridica_title",
                    "entidad_financiadora_title",
                    "linea_financiacion_title",
                    "proyecto_subvencionado",
                    "tipo_procedimiento",
                    "publicable",
                )
            }
            eligible.append(
                {
                    "source": SOURCE,
                    "kind": "grant",
                    "key": f"{SOURCE}:{source_id}",
                    "locator": f"línea CSV {index}; id={source_id}; id_subvencion={local_id}",
                    "status": "concesion_publicada_en_conjunto_municipal",
                    "municipality": row["municipio_title"],
                    "address": "",
                    "date": awarded,
                    "case_id": "",
                    "name": row["adjudicatario_title"].strip(),
                    "nif": nif or "",
                    "role": "comunidad_beneficiaria_publicada",
                    "payload": {
                        "source_namespace": SOURCE,
                        "published_row_id": source_id,
                        "published_concession_id": local_id,
                        "call_id": call,
                        "amount_cents": cents,
                        "amount_kind": "grant_award",
                        "program": row["title"],
                        "published_nif": published_nif,
                        "existing_grant_candidates": candidates,
                        "existing_municipal_grant": previous[source_id][0]
                        if source_id in previous
                        else "",
                        "local_id_already_present": local_id in local_ids,
                        "S65_candidate_call": call in botdot_calls,
                        "coverage_scope": "Municipio publicado; el texto de beneficiario no se trata como dirección de obra",
                        "works_status": "no_acreditado",
                        "payment_status": "no_acreditado",
                        "new_nif_vs_S65": bool(nif and nif not in known_nifs),
                        "source_fields": data,
                    },
                }
            )
    metrics["documentary_awards"] = len(eligible)
    metrics["distinct_local_awards"] = len(seen_local)
    metrics["h_nif_not_in_S65"] = len(
        {r["nif"] for r in eligible if r["payload"]["new_nif_vs_S65"]}
    )
    metrics["without_valid_h_nif"] = sum(not r["nif"] for r in eligible)
    metrics["existing_grant_signature_candidates"] = sum(
        bool(r["payload"]["existing_grant_candidates"]) for r in eligible
    )
    return eligible, dict(metrics)


def _write(path, rows):
    temporary = path.with_suffix(".tmp")
    with temporary.open("x", encoding="utf-8") as file:
        temporary.chmod(0o600)
        for row in rows:
            file.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    records, metrics = normalize(args.csv, args.baseline)
    with args.csv.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    sources = [
        {
            "id": SOURCE,
            "url": URL,
            "sha256": digest,
            "path": str(args.csv),
            "terms": TERMS,
            "municipality": "Madrid",
            "examined": metrics["examined"],
            "retrieved_at": args.date,
            "catalog": CATALOG,
            "metrics": metrics,
        }
    ]
    _write(args.staging / "grants_municipal_sources.jsonl", sources)
    _write(args.staging / "grants_municipal_records.jsonl", records)
    print(json.dumps(metrics, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
