"""Read-only diagnosis and campaign generation."""

import argparse
import json
from datetime import date
from pathlib import Path

from . import model, workflow


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name in ("summary", "analyze", "rank", "campaign", "compare"):
        cmd = commands.add_parser(name)
        cmd.add_argument("--as-of", type=date.fromisoformat, default=date.today())
        if name == "compare":
            cmd.add_argument("--before", type=Path, required=True)
            cmd.add_argument("--after", type=Path, required=True)
            continue
        cmd.add_argument("--base", type=Path, default=model.BASE)
        cmd.add_argument("--weights", type=Path)
        cmd.add_argument(
            "--research",
            type=Path,
            default=model.ROOT / "config/gap_municipal_research_session68.csv",
            help="CSV de revisiones explícitas por municipio/programa/ejercicio",
        )
        if name in {"analyze", "campaign"}:
            cmd.add_argument("--output", type=Path, required=True)
        if name == "rank":
            cmd.add_argument("--top", type=int, default=30)
            cmd.add_argument("--sort", choices=["score", *model.WEIGHTS], default="score")
        if name == "campaign":
            cmd.add_argument("--type", choices=workflow.CAMPAIGNS, required=True)
            cmd.add_argument(
                "--ledger", type=Path, default=model.REPORTS / "session_68/task_ledger.sqlite"
            )
    args = parser.parse_args()
    if args.command == "compare":
        result = workflow.compare_professionals(args.before, args.after, args.as_of)
        result["documentary_deltas"] = workflow.documentary_comparison(args.before, args.after)
    else:
        config = workflow.attachment_config(args.weights)
        research = model.csv_rows(args.research) if args.research else ()
        if args.command == "analyze":
            result = workflow.report(args.base, args.output, args.as_of, config, research)
        else:
            with model.connect(args.base) as db:
                if args.command == "campaign":
                    family = workflow.CAMPAIGNS[args.type][0]
                    if family in {"grants", "ite"}:
                        coverage, _ = model.administrative(db, model.municipalities(), research)
                        data = {"coverage": coverage}
                    elif family == "community":
                        data = {}
                    else:
                        data = {
                            "professional": workflow.tasks_for_professionals(
                                model.professionals(db, args.as_of)
                            )
                        }
                    result = workflow.campaign(
                        db, data, args.type, args.output, args.as_of, args.ledger
                    )
                else:
                    data = workflow.snapshot(db, args.as_of, research)
                    result = (
                        data["summary"]
                        if args.command == "summary"
                        else workflow.rankings(data, config, args.sort)[: max(0, args.top)]
                    )
    print(json.dumps(result, ensure_ascii=False, indent=2, default=sorted))


if __name__ == "__main__":
    main()
