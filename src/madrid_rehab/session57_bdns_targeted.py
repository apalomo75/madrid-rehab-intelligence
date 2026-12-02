"""Bounded, checkpointed BDNS queries for newly identified Torrejón communities."""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path
from typing import Any

from madrid_rehab import territorial_pilot as pilot
from madrid_rehab.bdns import BDNSClient

ROOT = Path(__file__).resolve().parents[2]
INPUT = (
    ROOT / "data/private/session_57/acquisition/communities_regional/official_community_awards.json"
)
CHECKPOINT = ROOT / "data/private/session_57/acquisition/bdns_targeted/checkpoint.json"
SOURCE_CHECKPOINTS = [ROOT / f"data/private/session_{n}/bdns/checkpoint.json" for n in (47, 49, 50)]


def _read(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def _known_nifs() -> set[str]:
    known: set[str] = set()
    for path in SOURCE_CHECKPOINTS:
        if path.exists():
            data = _read(path)
            known.update(data.get("completed", {}))
            known.update(data.get("attempted_nifs", []))
    return known


def _save(path: Path, value: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    os.chmod(path, 0o600)


def acquire(*, limit: int = 49) -> dict[str, Any]:
    if os.environ.get("MADRID_REHAB_PUBLIC") == "1":
        raise RuntimeError("Private BDNS acquisition is disabled in public mode")
    source = _read(INPUT)
    awards = source["records"]
    communities: dict[str, dict[str, Any]] = {}
    for row in awards:
        nif = str(row.get("identifier") or "").upper()
        if row.get("identifier_type") != "NIF_H" or not nif.startswith("H"):
            continue
        communities[nif] = {
            "nif": nif,
            "denominacion": str(row.get("beneficiary_name") or "").strip(),
            "tipo_entidad": "comunidad_propietarios",
            "fuente_identificacion": str(row.get("source_url") or ""),
            "fecha_consulta": date.today().isoformat(),
            "condiciones_reutilizacion": "Private internal analysis; source reuse terms not confirmed.",
            "municipio": str(row.get("municipality") or ""),
            "codigo_postal": "",
            "direccion_documentada": str(row.get("address_text") or ""),
        }
    known = _known_nifs()
    seeds = pilot.communities(list(communities.values()))
    pending = [
        row
        for row in seeds
        if row["calidad_identificacion"] == "comunidad_identificada" and row["nif"] not in known
    ]
    progress = (
        _read(CHECKPOINT)
        if CHECKPOINT.exists()
        else {
            "checked_on": date.today().isoformat(),
            "source": "Torrejón de Ardoz JGL concession certificates",
            "source_url": "https://www.ayto-torrejon.es/sites/default/files/Certificado%20JGL%2010.06.2024%20punto%205%20URBANISMO.%20CONVOCATORIA%201.2024%20SUBVENCION%20O%20MEJORA%20EDIFICIOS-CERTIFICADO.pdf",
            "previously_attempted_excluded": sorted(known.intersection(communities)),
            "eligible_nifs": [row["nif"] for row in pending],
            "completed": {},
            "failures": {},
            "stopped": None,
            "requests": 0,
        }
    )
    if progress.get("eligible_nifs") != [row["nif"] for row in pending]:
        raise ValueError("The source cohort changed; refusing to reuse this checkpoint")
    if progress.get("stopped"):
        return progress
    _save(CHECKPOINT, progress)
    client = BDNSClient()
    processed = 0
    for seed in pending:
        nif = seed["nif"]
        if nif in progress["completed"] or nif in progress["failures"]:
            continue
        grants, query_stats, issues = pilot.capture(client, [seed], pilot.utc_now())
        progress["requests"] += client.requests
        client.requests = 0
        if query_stats.get("completadas") != 1 or any(issues.values()):
            progress["failures"][nif] = {"query_stats": query_stats, "issues": issues}
            progress["stopped"] = "response_not_complete_or_integrity_issue"
            _save(CHECKPOINT, progress)
            break
        progress["completed"][nif] = {
            "grants": [pilot.asdict(grant) for grant in grants],
            "issues": issues,
        }
        progress["last_completed_nif"] = nif
        _save(CHECKPOINT, progress)
        processed += 1
        if processed >= limit:
            break
    progress["pending_after_run"] = len(
        [
            r
            for r in pending
            if r["nif"] not in progress["completed"] and r["nif"] not in progress["failures"]
        ]
    )
    _save(CHECKPOINT, progress)
    return progress


def main() -> None:
    result = acquire()
    print(
        json.dumps(
            {
                "eligible": len(result["eligible_nifs"]),
                "completed": len(result["completed"]),
                "failures": len(result["failures"]),
                "pending_after_run": result.get("pending_after_run"),
                "requests": result["requests"],
                "stopped": result.get("stopped"),
                "unique_grants": len(
                    {
                        g["id_concesion"]
                        for batch in result["completed"].values()
                        for g in batch["grants"]
                    }
                ),
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
