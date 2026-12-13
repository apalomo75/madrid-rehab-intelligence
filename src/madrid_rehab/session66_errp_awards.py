"""Extract corporate award observations from the official ERRP/SNPSAP PDF exports."""

import argparse
import hashlib
import json
import re
import sqlite3
import subprocess
from collections import Counter
from datetime import datetime
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit

from madrid_rehab.bdns import normalize_nif
from madrid_rehab.session65_errp import INDEX
from madrid_rehab.session66_madrid_grants import _write

AREAS = {
    "736872": ("Alcalá de Henares", "28005"),
    "727323": ("Alcorcón", "28007"),
    "760376": ("Collado Villalba", "28047"),
    "734890": ("Fuenlabrada", "28058"),
    "785768": ("Getafe", "28065"),
    "704318": ("Getafe", "28065"),
    "691556": ("Madrid", "28079"),
    "788365": ("Pinto", "28113"),
    "877574": ("Pinto", "28113"),
    "743991": ("Torrejón de Ardoz", "28148"),
    "800637": ("Torrejón de Ardoz", "28148"),
    "801131": ("Torres de la Alameda", "28154"),
}
ROW_ID = re.compile(r"\bSB(\d{7,})\b")
ROW = re.compile(
    r"\bSB(?P<code>\d{7,})\s+(?P<date>\d\d/\d\d/\d{4})\s+"
    r"(?:(?P<registered>\d\d/\d\d/\d{4})\s+)?"
    r"(?P<nif>[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J])\s+"
    r"(?P<name>.*?)\s*(?P<amount>\d[\d.]*,\d{2})(?=\s*(?:EUR|SUBVENCIÓN|$))"
)
TERMS = (
    "Consulta oficial ERRP de la Comunidad de Madrid, datos SNPSAP/IGAE. "
    "Aviso https://www.infosubvenciones.es/bdnstrans/GE/es/avisolegal. "
    "Extracción y normalización de beneficiarios organizativos para análisis privado."
)


def award_rows(text):
    for page_number, page in enumerate(text.split("\f"), start=1):
        lines = page.splitlines()
        for index, line in enumerate(lines):
            if not (code := ROW_ID.search(line)):
                continue
            match = ROW.search(line)
            if not match:
                yield page_number, index + 1, code[1], None
                continue
            values = match.groupdict()
            parts = [values["name"].strip()]
            start, end = match.start("nif"), match.start("amount")
            for continuation in lines[index + 1 :]:
                if ROW_ID.search(continuation) or not continuation.strip():
                    break
                token = continuation[start:end].strip()
                if not token:
                    break
                parts.append(token)
            values["name"] = " ".join(filter(None, parts))
            yield page_number, index + 1, code[1], values


def normalize(raw_dir, baseline, checked_on):
    with sqlite3.connect(f"{baseline.resolve().as_uri()}?mode=ro", uri=True) as db:
        canon = {
            row_id.removeprefix("SB"): (grant, nif, amount, awarded, call)
            for row_id, grant, nif, amount, awarded, call in db.execute(
                """SELECT source_id,grant_id,nif,amount_cents,granted_on,call_id
                FROM grant_observation WHERE source LIKE 'bdns_%'"""
            )
        }
        published = {}
        for identifier, observation, url in db.execute(
            """SELECT a.published_concession_id, a.observation_id, o.source_url
            FROM s65_administrative_observation a JOIN s65_observation o USING(observation_id)
            WHERE a.published_concession_id IS NOT NULL"""
        ):
            published.setdefault(identifier.removeprefix("SB"), []).append((observation, url))
        known = {nif for (nif,) in db.execute("SELECT nif FROM community")}
    urls = json.loads((raw_dir / "errp_urls.json").read_text())
    sources = []
    records = []
    for filename, url in sorted(urls.items()):
        path = raw_dir / filename
        source = f"errp_snpsap:{path.stem}"
        text = subprocess.check_output(["pdftotext", "-layout", str(path), "-"], text=True)
        call = re.search(r"Código BDNS:\s*(\d{6})\b", text)[1]
        municipality, ine = AREAS[call]
        stats = Counter()
        for page, line, code, value in award_rows(text):
            stats["examined"] += 1
            if value is None:
                stats["omitted_without_corporate_beneficiary"] += 1
                continue
            nif = normalize_nif(value["nif"])
            if nif is None:
                stats["invalid_nif"] += 1
                continue
            name = value["name"]
            awarded = datetime.strptime(value["date"], "%d/%m/%Y").date().isoformat()
            cents = int(Decimal(value["amount"].replace(".", "").replace(",", ".")) * 100)
            previous = canon.get(code)
            historic = published.get(code, [])
            if historic and any(
                urlsplit(old_url or "").path == urlsplit(url).path for _, old_url in historic
            ):
                stats["same_document_and_sb_in_S65"] += 1
                continue
            if previous and previous[1:] != (nif, cents, awarded, call):
                stats["bdns_conflict"] += 1
                continue
            if previous:
                stats["existing_canonical_bdns"] += 1
            elif historic:
                stats["historical_documentary_sb"] += 1
            else:
                stats["new_sb_vs_S65"] += 1
            community = nif.startswith("H") or bool(re.match(r"^(?:C\.P\.|CDAD PROP)", name))
            records.append(
                {
                    "source": source,
                    "kind": "grant",
                    "key": f"bdns:{code}",
                    "locator": f"PDF p. {page}, línea {line} del texto tabulado, SB{code}",
                    "status": "concesion_publicada_snpsap",
                    "municipality": municipality,
                    "address": "",
                    "date": awarded,
                    "case_id": "",
                    "name": name,
                    "nif": nif,
                    "role": "comunidad_beneficiaria_publicada"
                    if community
                    else "organizacion_beneficiaria_publicada",
                    "payload": {
                        "source_namespace": "bdns",
                        "published_concession_id": code,
                        "published_concession_literal": f"SB{code}",
                        "canonical_grant_id": f"bdns:{code}",
                        "community_beneficiary": community,
                        "call_id": call,
                        "municipality_ine": ine,
                        "program": "ERRP · Programa 1 · RD 853/2021",
                        "amount_cents": cents,
                        "amount_kind": "grant_award",
                        "register_date_published": value["registered"] or "",
                        "payment_status": "no_acreditado",
                        "works_status": "no_acreditado",
                        "existing_bdns_grant_exact": previous[0] if previous else "",
                        "s65_same_bdns_observations": [item[0] for item in historic],
                        "new_nif_vs_S65": nif.startswith("H") and nif not in known,
                    },
                }
            )
        sources.append(
            {
                "id": source,
                "url": url,
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "path": str(path),
                "terms": TERMS,
                "municipality": municipality,
                "examined": stats["examined"],
                "retrieved_at": checked_on,
                "catalog": INDEX,
                "metrics": dict(stats),
            }
        )
    return sources, records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--raw-dir", type=Path, required=True)
    parser.add_argument("--baseline", type=Path, required=True)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--date", required=True)
    args = parser.parse_args()
    sources, records = normalize(args.raw_dir, args.baseline, args.date)
    _write(args.staging / "grants_errp_sources.jsonl", sources)
    _write(args.staging / "grants_errp_records.jsonl", records)
    metrics = Counter()
    for source in sources:
        metrics.update(source["metrics"])
    metrics["records"] = len(records)
    metrics["new_h"] = len({r["nif"] for r in records if r["payload"]["new_nif_vs_S65"]})
    print(json.dumps(metrics, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
