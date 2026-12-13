"""Incremental corporate-only BOTDOT projections from the S71 gap inventory."""

import csv
import sqlite3
import zipfile
from collections import defaultdict
from contextlib import closing
from datetime import date

from madrid_rehab import session72_campaigns as prior
from madrid_rehab.gap_analysis.model import professionals
from madrid_rehab.gap_analysis.workflow import json_file, professional_export
from madrid_rehab.session65_raw import stable_id
from madrid_rehab.session71 import MASTER, ROOT, readonly

OUT = ROOT / "data/private/botdot_campaigns/session_73"
REPORT = ROOT / "reports/session_73"
GROUPS = {
    "administrators": ("administradores", ["phone", "email", "website"]),
    "rehabilitators": ("rehabilitadores", ["phone", "email", "website"]),
    "auxiliaries": ("auxiliares", ["phone", "email", "website"]),
    "location": (
        "sedes_corporativas",
        ["office_municipality", "office_address", "source_url", "locator"],
    ),
}


def previous_entities():
    entities = set()
    for path in OUT.parent.glob("session_*/*.zip"):
        if path.parent == OUT:
            continue
        with zipfile.ZipFile(path) as archive:
            if "targets.csv" in archive.namelist():
                entities.update(
                    row["entity_id"]
                    for row in csv.DictReader(
                        archive.read("targets.csv").decode("utf-8-sig").splitlines()
                    )
                    if row.get("entity_id")
                )
    return entities


def project(row, public, reserved):
    if (
        row["entity_id"] in reserved
        or row["entity_type"] == "administrator_individual"
        or row["possible_duplicate"]
        or row["tax_values"] > 1
        or row["legal_names"] > 1
    ):
        return None
    if not public or not (url := prior.public_pointer(public["url"])):
        return None
    missing = [field for field in ("phone", "email", "website") if not row[field]]
    if not row["address_known"] or not row["municipality"]:
        group = "location"
        missing = [
            field
            for field, known in (
                ("office_address", row["address_known"]),
                ("office_municipality", row["municipality"]),
            )
            if not known
        ]
        action = (
            "Localizar una sede corporativa publicada y registrar fuente, fecha y localizador. "
            "Una zona de actividad o una obra no acredita sede. No incluir domicilios particulares."
        )
    elif missing:
        group = row["family"]
        action = (
            "Verificar razón social y completar exclusivamente los canales corporativos indicados."
        )
    else:
        return None
    return group, {
        "task_id": stable_id("gap-v1", "corporate-s73", group, row["entity_id"]),
        "entity_id": row["entity_id"],
        "name": public["published_name"],
        "entity_type": row["entity_type"],
        "municipality": public["municipality"],
        "source_hint": url,
        "reuse_terms": public["terms"],
        "missing_fields": missing,
        "next_action": action,
    }


def main():
    OUT.mkdir(parents=True, mode=0o700, exist_ok=True)
    REPORT.mkdir(parents=True, exist_ok=True)
    reserved = previous_entities()
    grouped = defaultdict(list)
    with closing(readonly(MASTER)) as db:
        db.row_factory = sqlite3.Row
        rows = professionals(db, date(2026, 12, 12))
        public = professional_export(db)
        for row in rows:
            if item := project(row, public.get(row["entity_id"]), reserved):
                group, target = item
                grouped[group].append(target)
    prior.OUT = OUT
    results = []
    for group, (name, fields) in GROUPS.items():
        targets = sorted(
            grouped[group], key=lambda row: (row["municipality"] or "", row["task_id"])
        )
        results.append(
            prior.write_package(name, targets, len(targets), "professionals_v1", fields, 0)
        )
    json_file(
        REPORT / "corporate_campaigns.json",
        {
            "packages": results,
            "prior_entity_reservations": len(reserved),
            "allowlisted_corporations": len(public),
            "universe": len(rows),
            "export_rule": "S66 municipal CC BY evidence, corporate tax validation and safe source pointer",
            "personal_contacts_addresses_and_cases_exported": False,
        },
    )
    print(results)


if __name__ == "__main__":
    main()
