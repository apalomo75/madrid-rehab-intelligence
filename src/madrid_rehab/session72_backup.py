"""Audit the S71 recovery set without re-importing the archive."""

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from madrid_rehab.acquisition.archive import blob_path
from madrid_rehab.session70 import WORK as S70
from madrid_rehab.session71 import MASTER, ROOT, STORE, WORK as S71, ZIP, digest, readonly, save

WORK = ROOT / "data/private/session_72"
REPORT = ROOT / "reports/session_72"
BACKUP = WORK / "master_session71_BACKUP.sqlite"


def entry(path, kind, expected=None):
    if not path.is_file():
        return {"path": str(path), "kind": kind, "status": "missing", "expected_sha256": expected}
    sha = digest(path)
    return {
        "path": str(path.relative_to(ROOT) if path.is_relative_to(ROOT) else path),
        "kind": kind,
        "status": "verified" if expected is None or expected == sha else "hash_mismatch",
        "sha256": sha,
        "bytes": path.stat().st_size,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory-only", action="store_true")
    args = parser.parse_args()
    files = []
    baseline_validation = json.loads(
        (ROOT / "reports/session_71/integration_validation.json").read_bytes()
    )
    with closing(readonly(MASTER)) as db:
        for table, workspace in (("s70_dataset", S70), ("s71_dataset", S71)):
            files.extend(
                entry(workspace / path, "analytical_parquet", sha)
                for path, sha in db.execute(f"SELECT file,file_hash FROM {table} ORDER BY file")
            )
        files.extend(
            entry(blob_path(STORE, sha), "original_content", sha)
            for (sha,) in db.execute("""
            SELECT DISTINCT sha256 FROM s69_archive_resource WHERE length(sha256)=64
            UNION SELECT DISTINCT sha256 FROM acq_resource WHERE length(sha256)=64
        """)
        )
    for rel in (
        "data/private/session_69/manifest.json",
        "data/private/session_69/active_manifest.json",
        "reports/session_69/row_reconciliation.csv",
        "reports/session_67/zip_row_reconciliation.csv",
        "reports/session_67/zip_row_ledger.csv.gz",
        "reports/session_70/resource_semantic_coverage.csv",
        "reports/session_70/remaining_semantic_gaps.csv",
        "reports/session_70/before_after_metrics.json",
        "reports/session_71/integration_validation.json",
        "reports/session_71/gap_summary.json",
        "reports/session_71/final_semantic_coverage.csv",
        "config/gap_municipal_research_session68.csv",
    ):
        files.append(entry(ROOT / rel, "replay_metadata"))
    files.extend(
        [
            entry(Path(ZIP), "archive_container", baseline_validation["zip_sha256"]),
            entry(
                ROOT / "data/private/fusion_externa/Madrid_Rehab_Fusion_Local.zip",
                "historical_archive",
            ),
        ]
    )
    base = {
        "sqlite_backup": {
            "path": str(BACKUP.relative_to(ROOT)),
            "status": "waiting_for_sqlite_check",
        },
        "s70_preserved_tables_in_s71": baseline_validation["preserved_tables"],
        "s70_original_validation_reused": baseline_validation["ok"],
        "dependencies": files,
        "dependency_issues": [item for item in files if item["status"] != "verified"],
        "restore": "Restore SQLite and the analytical directories with relative paths. Reattach the original hash store for provenance. Use replay metadata and the code to reproduce reports.",
    }
    if not args.inventory_only:
        check = json.loads((WORK / "backup_check.json").read_bytes())
        if check["integrity"] != [["ok"]] or check["foreign_keys"]:
            raise ValueError("Invalid SQLite backup")
        with closing(sqlite3.connect(BACKUP.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            if db.execute("SELECT count(*) FROM s71_resource").fetchone()[0] != 254:
                raise ValueError("Unexpected S71 baseline in backup")
        base["sqlite_backup"] = entry(BACKUP, "sqlite_backup") | check
    REPORT.mkdir(parents=True, exist_ok=True)
    save(REPORT / "backup_manifest.json", base)
    print(f"Dependencies: {len(files)}. Issues: {len(base['dependency_issues'])}.")


if __name__ == "__main__":
    main()
