"""Stage municipal conservation orders against the historical S10 and S65 cohorts."""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pyarrow.parquet as pq

from madrid_rehab.administrative import order_events
from madrid_rehab.administrative_io import xlsx
from madrid_rehab.session65_administrative import normalized
from madrid_rehab.session66_master import BASELINE, ROOT, SESSION
from madrid_rehab.session66_territory import emit, output, resource


def order_signature(day, ordinal, address):
    return day, str(ordinal).strip(), normalized(address or "")


def previous_orders(db):
    parquet = ROOT / "data/processed/administrative_events/session_10_final_01/events.parquet"
    columns = ["event_type", "date", "original_id", "address_raw"]
    signatures = {
        order_signature(r["date"], r["original_id"], r["address_raw"])
        for batch in pq.ParquetFile(parquet).iter_batches(columns=columns)
        for r in batch.to_pylist()
        if r["event_type"] == "order"
    }
    query = """
        SELECT a.published_address,o.payload_json FROM s65_administrative_observation a
        JOIN s65_observation o USING(observation_id)
        WHERE a.administrative_kind='work_or_administrative_action' AND a.municipality='Madrid'
            AND o.payload_json LIKE '%300377-%'
    """
    for address, payload in db.execute(query):
        record = json.loads(payload)
        ordinal = re.search(r"n[º°]\s+de orden\s+(\d+)", record.get("detalle", ""), re.I)
        day = record.get("fecha_acto_o_evidencia")
        if ordinal and day:
            signatures.add(order_signature(day, ordinal[1], address))
    return signatures


def stage_orders(capture: Path, staging: Path):
    with sqlite3.connect(BASELINE.resolve().as_uri() + "?mode=ro", uri=True) as db:
        history = previous_orders(db)
    catalogue = json.loads((capture / "madrid_orders.json").read_bytes())["result"]
    with output(staging, "inspection_orders") as (sources, records):
        for item in catalogue["resources"]:
            if item["format"] != "XLSX":
                continue
            path = capture / item["url"].rsplit("/", 1)[1]
            source_id = "madrid-orders:" + item["id"]
            examined = repeats = included = mentions = 0
            seen = set()
            for sheet, frame in xlsx(path).items():
                for row in order_events(frame, path.name):
                    examined += 1
                    address = row["address_raw"].strip()
                    signature = order_signature(row["date"], row["original_id"], address)
                    if signature in history or signature in seen:
                        repeats += 1
                        continue
                    if not (address and row["original_id"]):
                        continue
                    seen.add(signature)
                    description = row["description"]
                    mention = bool(re.search(r"\b(?:ite|iee)\b", normalized(description)))
                    mentions += mention
                    included += 1
                    emit(
                        records,
                        {
                            "source": source_id,
                            "kind": "order_ite_mention" if mention else "order",
                            "key": "madrid:300377:" + ":".join(signature),
                            "locator": f"{sheet}:fila {row['source_row']}",
                            "status": "orden_ejecucion_dictada_con_mencion_ite_iee"
                            if mention
                            else "orden_ejecucion_dictada",
                            "municipality": "Madrid",
                            "address": address,
                            "payload": {
                                "published_order_ordinal": row["original_id"],
                                "published_resolution_month": row["date"],
                                "district": row["district_declared"],
                                "published_reason": description,
                                "category": row["category"],
                                "inspection_result": None,
                                "raw": json.loads(row["raw_json"]),
                            },
                        },
                    )
            emit(
                sources,
                resource(
                    path,
                    item["url"],
                    examined,
                    {
                        "historic_or_same_sheet_repeat": repeats,
                        "new_documentary_orders": included,
                        "indirect_ite_iee_mentions": mentions,
                    },
                    source_id,
                    "CC BY 4.0, Ayuntamiento de Madrid, normalización S66.",
                    "Madrid",
                ),
            )


if __name__ == "__main__":
    stage_orders(SESSION / "inspection", SESSION / "staging")
