"""Cross-session category metrics with explicit units and trusted historical definitions."""

from __future__ import annotations

import argparse
import csv
import json
import sqlite3
from contextlib import closing

from madrid_rehab.session65_administrative import CATEGORY_ROWS, RESOURCE_CATEGORIES
from madrid_rehab.session65_master import ROLE_GROUPS, attach_readonly, save_json, scalar
from madrid_rehab.session65_raw import write_report

from .audit_botdot import BASES, ROOT


def report(out):
    matrix = []
    extended = []
    with closing(sqlite3.connect(BASES[65].resolve().as_uri() + "?mode=ro", uri=True)) as db:
        attach_readonly(db, BASES[64], "prior")
        attach_readonly(db, BASES[66], "latest")
        for label, kind, *_ in CATEGORY_ROWS:
            q = "SELECT count(*) FROM {}.s65_administrative_observation WHERE administrative_kind=?"
            a, b = (scalar(db, q.format(schema), (kind,)) for schema in ("main", "latest"))
            if a:
                extended.append((label, a, b, "observaciones_administrativas"))
        for label, names, *_ in RESOURCE_CATEGORIES:
            q = "SELECT count(*) FROM {s}.s65_observation JOIN {s}.s65_resource USING(resource_id) WHERE "
            q += " OR ".join("path LIKE ?" for _ in names)
            a, b = (
                scalar(db, q.format(s=schema), tuple(f"%{name}" for name in names))
                for schema in ("main", "latest")
            )
            if a:
                extended.append((label, a, b, "ocurrencias_en_recursos_representativos"))
        for label, roles in ROLE_GROUPS.items():
            qs = ",".join("?" for _ in roles)
            q = f"SELECT count(*) FROM {{schema}}.commercial_entity WHERE entity_type IN ({qs})"
            s64, s65, s66 = (
                scalar(db, q.format(schema=schema), roles) for schema in ("prior", "main", "latest")
            )
            raw = f"""SELECT count(*) FROM s65_professional_decision JOIN s65_observation USING(observation_id)
                     JOIN s65_resource USING(resource_id) WHERE lot!='ACQUISITION' AND role IN ({qs})"""
            matrix.append(
                (
                    label,
                    "identidades",
                    scalar(db, raw, roles),
                    s64,
                    s65,
                    s65 - s64,
                    s66,
                    scalar(db, raw + " AND disposition='identity_review'", roles),
                )
            )
        rows = (
            (
                "communities_h",
                "comunidades",
                "SELECT count(*) FROM {schema}.community WHERE nif LIKE 'H%'",
                """SELECT count(*) FROM s65_community_reference c JOIN s65_observation USING(observation_id)
                  JOIN s65_resource USING(resource_id) WHERE lot!='ACQUISITION' AND upper(trim(c.published_identifier)) GLOB 'H*'""",
            ),
            (
                "grants",
                "eventos_canonicos",
                "SELECT count(*) FROM {schema}.grant_event",
                """SELECT count(*) FROM s65_administrative_observation a JOIN s65_observation USING(observation_id)
                  JOIN s65_resource USING(resource_id) WHERE lot!='ACQUISITION' AND administrative_kind='aid_observation'""",
            ),
        )
        for label, unit, q, raw in rows:
            a, b, c = (
                scalar(db, q.format(schema=schema)) for schema in ("prior", "main", "latest")
            )
            matrix.append((label, unit, scalar(db, raw), a, b, b - a, c, ""))
        q = """SELECT count(*) FROM {schema}.s65_administrative_observation a
             JOIN {schema}.s65_observation o USING(observation_id)
             JOIN {schema}.s65_resource r USING(resource_id)
             WHERE administrative_kind=?"""
        raw = q + " AND lot!='ACQUISITION'"
        for title, kind, s66_kind in (
            ("ite_iee", "inspection_or_obligation", "inspection"),
            ("licenses_and_occupation", "license_or_demanial_act", "authorization"),
            ("documentary_works", "work_or_administrative_action", "work"),
            ("contract", "contract_observation", "contract"),
        ):
            s65 = scalar(db, q.format(schema="main"), (kind,))
            latest_own = scalar(
                db, "SELECT count(*) FROM latest.s66_record WHERE kind=?", (s66_kind,)
            )
            matrix.append(
                (
                    title,
                    "observaciones_s65; nuevas_observaciones_s66_aparte",
                    scalar(db, raw.format(schema="main"), (kind,)),
                    "",
                    s65,
                    "",
                    f"{s65} + {latest_own}",
                    "",
                )
            )
        for namespace, b, c in db.execute("""SELECT namespace,count(*),
                   sum(EXISTS(SELECT 1 FROM latest.s65_territorial_key m WHERE m.key_id=k.key_id))
                   FROM s65_territorial_key k GROUP BY 1"""):
            matrix.append((namespace, "claves_territoriales_S65", "", "", b, "", c, ""))
        q = """SELECT count(*),count(DISTINCT community_key) FROM {schema}.s65_community_reference
             WHERE identity_status='named_community_no_nif_reference'"""
        raw, key_s65 = db.execute(q.format(schema="main")).fetchone()
        _, key_s66 = db.execute(q.format(schema="latest")).fetchone()
        extra = scalar(
            db,
            "SELECT count(*) FROM latest.s66_community_reference WHERE disposition='new_literal'",
        )
        matrix.append(
            (
                "communities_without_nif",
                "claves_documentales S65; nuevas S66 aparte",
                raw,
                "",
                key_s65,
                "",
                f"{key_s66} + {extra}",
                key_s65,
            )
        )
        total_documents = scalar(
            db,
            "SELECT count(*) FROM s65_observation o JOIN s65_resource r USING(resource_id) WHERE r.lot!='ACQUISITION' AND category='inert_documentation'",
        )
    write_report(
        out / "zip_category_transition.csv",
        ["category", "unit", "zip_observations", "s64", "s65", "net_s65", "s66", "review"],
        matrix,
    )
    write_report(out / "zip_extended_categories.csv", ["category", "s65", "s66", "unit"], extended)
    with (out / "zip_row_ledger.csv.gz").open("rb") as file:
        import gzip

        with gzip.open(file, "rt", encoding="utf-8", newline="") as decoded:
            normalized = sum(
                r["reason"] == "importe_decimal_equivalente_con_formato_distinto"
                for r in csv.DictReader(decoded)
            )
    for filename in ("zip_audit_summary.json", "source_preservation_summary.json"):
        path = out / filename
        doc = json.loads(path.read_bytes())
        doc.update(
            extended_categories=len(extended),
            extended_categories_preserved=sum(a == b for _, a, b, _ in extended),
            sqlite_decimal_format_equivalences=normalized,
            inert_documents_in_s65=total_documents,
        )
        save_json(path, doc)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reports", type=type(ROOT), default=ROOT / "reports/session_67")
    report(parser.parse_args().reports)
