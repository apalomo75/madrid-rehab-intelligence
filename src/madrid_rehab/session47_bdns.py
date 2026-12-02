"""Resumable read-only SNPSAP campaign for reviewed Ascensores communities."""

import argparse
import fcntl
import json
import os
import subprocess
from collections import Counter
from hashlib import sha256
from pathlib import Path

from . import bdns, session46_communities as s46, territorial_pilot as pilot

ROOT = Path("data/private/session_47/bdns")
MAX_CAMPAIGN = 100
ANOMALIES = {"fila_no_utilizable", "id_repetido", "ids_en_conflicto"}


def _hash(path):
    return sha256(path.read_bytes()).hexdigest()


def load_inputs(root):
    source_dir = s46.ROOT
    source_path = source_dir / "annex.json"
    baseline_path = source_dir / "checkpoint.json"
    annex = s46.read_json(source_path)
    baseline = s46.read_json(baseline_path)
    pdf = source_dir / "ascensores_2023_listado_oficial.pdf"
    if annex["sha256"] != _hash(pdf):
        raise ValueError("Huella del anexo oficial incorrecta")
    dates = {row["fecha_consulta"] for row in annex["records"]}
    if len(dates) != 1:
        raise ValueError("Fecha de captura del inventario incoherente")
    (checked_on,) = dates
    payload = subprocess.run(
        ["pdftotext", "-layout", str(pdf), "-"], check=True, capture_output=True
    ).stdout.decode()
    rows, issues = s46.parse_annex(payload, checked_on)
    if rows != annex["records"] or issues != annex["issues"]:
        raise ValueError("El inventario no reproduce el anexo oficial")
    if baseline["source_sha256"] != annex["sha256"]:
        raise ValueError("Checkpoint de origen incompatible")
    contract = {
        "annex_sha256": _hash(source_path),
        "baseline_sha256": _hash(baseline_path),
    }
    path = root / "checkpoint.json"
    progress = s46.read_json(path) if path.exists() else baseline
    if progress.get("session47_inputs", contract) != contract:
        raise ValueError("Las entradas de la campaña ya no coinciden")
    progress["session47_inputs"] = contract
    cohort = {row["nif"] for row in annex["records"]}
    attempted = set(progress["attempted_nifs"])
    completed = set(progress["completed"])
    if (
        not completed <= attempted <= cohort
        or progress["requests_total"] < baseline["requests_total"]
        or any(progress["completed"].get(key) != row for key, row in baseline["completed"].items())
    ):
        raise ValueError("Checkpoint incompatible con el inventario o la línea base")
    s46.write_json(path, progress)
    return annex, progress


def query(annex, progress, *, client, root, limit, excluded_nifs=()):
    """Stop when a response cannot support an intact query result."""
    if not 1 <= limit <= MAX_CAMPAIGN:
        raise ValueError("Límite de campaña inválido")
    if progress.get("session47_stop"):
        return
    initial_requests = progress.get("requests_total", 0)
    remaining = limit
    seen_grants = {
        row["id_concesion"] for result in progress["completed"].values() for row in result["grants"]
    }
    while remaining:
        old_attempts = set(progress.get("attempted_nifs", ()))
        old_completed = set(progress["completed"])
        eligible = {r["nif"] for r in annex["records"]}.difference(old_attempts, excluded_nifs)
        if not eligible:
            return
        before_batch = remaining
        for state in s46.capture(
            annex,
            progress,
            client=client,
            limit=min(remaining, s46.BATCH_LIMIT),
            eligible_nifs=eligible,
        ):
            remaining -= 1
            added = set(state["completed"]) - old_completed
            if len(added) == 1:
                (nif,) = added
                result = state["completed"][nif]
                grant_ids = {row["id_concesion"] for row in result["grants"]}
                if seen_grants & grant_ids or any(result["issues"].get(code) for code in ANOMALIES):
                    state["completed"].pop(nif)
                    state["failures"][nif] = {"respuesta_con_incidencias": 1}
                    added.clear()
                else:
                    seen_grants.update(grant_ids)
            state["requests_total"] = initial_requests + client.requests
            if not added:
                (nif,) = set(state["attempted_nifs"]) - old_attempts
                state["session47_stop"] = sorted(state["failures"][nif])
            s46.write_json(root / "checkpoint.json", state)
            if not added:
                return
            old_completed.update(added)
            old_attempts.update(added)
        if remaining == before_batch:
            return


def summarize(annex, progress, root):
    ledger = []
    previous = s46.read_json(s46.S40) if s46.S40.exists() else ()
    summary = s46.summarize(
        annex["records"],
        progress,
        ledger=ledger,
        previous=previous,
        known_links=s46.read_json(s46.S41) if s46.S41.exists() else (),
    )
    baseline = s46.read_json(s46.ROOT / "checkpoint.json")
    new_keys = set(progress["completed"]) - set(baseline["completed"])
    grants, _, _ = s46.unique_grants(progress)
    by_call = Counter(row["id_convocatoria"] for row in grants)
    new_grants = [row for row in grants if row["nif_beneficiario"] in new_keys]
    legacy_nifs = {row["nif_beneficiario"] for row in previous}
    legacy_grants = {row["id_concesion"] for row in previous}
    summary["session47"] = {
        "baseline_completed": len(baseline["completed"]),
        "new_completed": len(new_keys),
        "new_grants": len(new_grants),
        "new_grants_excluding_s40_overlap": sum(
            row["id_concesion"] not in legacy_grants for row in new_grants
        ),
        "historical_s40_nifs_requeried": len(legacy_nifs & new_keys),
        "new_nifs_with_other_calls": len(
            {row["nif_beneficiario"] for row in new_grants if row["id_convocatoria"] != s46.CALL}
        ),
        "new_queries_without_grants": sum(
            not progress["completed"][key]["grants"] for key in new_keys
        ),
        "requests": progress.get("requests_total", 0) - baseline.get("requests_total", 0),
        "new_retries": progress.get("retries", 0) - baseline.get("retries", 0),
        "pending": len(
            {row["nif"] for row in annex["records"]}.difference(
                progress["attempted_nifs"], legacy_nifs
            )
        ),
        "stop": progress.get("session47_stop", []),
        "by_call": dict(sorted(by_call.items())),
    }
    s46.write_json(root / "links.json", ledger)
    s46.write_json(root / "summary.json", summary)
    if (pilot.PLAN / "cases.parquet").exists() and (pilot.PRTR / "grants.parquet").exists():
        s46.write_json(
            root / "comparison.json", pilot.existing_audit([pilot.Grant(**r) for r in grants])
        )
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--query", type=int, choices=range(1, MAX_CAMPAIGN + 1), metavar="N")
    args = parser.parse_args()
    if os.environ.get("MADRID_REHAB_PUBLIC") == "1":
        parser.error("Se requiere modo privado")
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (ROOT / ".capture.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            parser.error("Ya hay un proceso en curso")
        annex, progress = load_inputs(ROOT)
        if args.query:
            previous = s46.read_json(s46.S40) if s46.S40.exists() else ()
            query(
                annex,
                progress,
                client=bdns.BDNSClient(),
                root=ROOT,
                limit=args.query,
                excluded_nifs={row["nif_beneficiario"] for row in previous},
            )
        result = summarize(annex, progress, ROOT)
        print(json.dumps({**result["metrics"], **result["session47"]}))
        return 2 if args.query and progress.get("session47_stop") else 0


if __name__ == "__main__":
    raise SystemExit(main())
