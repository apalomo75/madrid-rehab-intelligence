"""Command line entry points for the private ZIP acquisition engine."""

from __future__ import annotations

import argparse
import json
import sqlite3
from contextlib import closing
from pathlib import Path

from madrid_rehab.session66_master import ROOT

from .archive import Limits, inspect_zip
from .engine import approvals, estimate, inspect_profiles, integrate, report_run, verify
from .remote import SOURCE, remote


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--store", type=Path, default=ROOT / "data/private/acquisition")
    parser.add_argument(
        "--limits", type=Path, help="JSON file overriding ZIP byte and depth limits"
    )
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "plan", "import"):
        cmd = sub.add_parser(name)
        cmd.add_argument("zip", type=Path)
        if name != "inspect":
            cmd.add_argument("--base", type=Path, required=True)
            cmd.add_argument(
                "--sources", type=Path, help="External reviewed approvals keyed by resource SHA-256"
            )
        if name == "import":
            cmd.add_argument("--output", type=Path, required=True)
            cmd.add_argument(
                "--gaps-output", type=Path, help="Update the private S68 gap queue after import"
            )
    for name in ("report", "verify"):
        sub.add_parser(name).add_argument("output", type=Path)
    for name in ("check", "download"):
        sub.add_parser(name).add_argument("source", choices=[SOURCE])
    args = parser.parse_args()
    if args.command in {"check", "download"}:
        result = remote(args.source, args.store, args.command == "download")
    elif args.command in {"report", "verify"}:
        with closing(sqlite3.connect(args.output.resolve().as_uri() + "?mode=ro", uri=True)) as db:
            db.row_factory = sqlite3.Row
            if args.command == "verify":
                result = verify(db)
            else:
                result = [
                    report_run(db, row[0])
                    for row in db.execute("SELECT run_id FROM acq_run ORDER BY received_at")
                ]
    else:
        limits = Limits(**json.loads(args.limits.read_bytes())) if args.limits else Limits()
        manifest = inspect_zip(args.zip, args.store, limits)
        if args.command == "inspect":
            result = inspect_profiles(manifest, args.store)
        elif args.command == "plan":
            result = estimate(manifest, args.store, args.base, approvals(args.sources))
        else:
            result = integrate(
                manifest, args.store, args.base, args.output, approvals(args.sources)
            )
    if args.command == "import" and args.gaps_output:
        from datetime import date

        from madrid_rehab.gap_analysis.workflow import import_update

        result["gap_update"] = import_update(
            args.base, args.output, args.gaps_output, result, date.today()
        )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
