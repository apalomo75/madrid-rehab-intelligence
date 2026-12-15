"""Build the public certificate-detail candidate from the pinned S29 and S75B snapshots."""

import argparse
from contextlib import closing
import json
from pathlib import Path
import shutil
import sqlite3

import pandas as pd

from .energy_scope import memberships
from .session75 import NAMES, PIN, ROOT, sha

VERSION = "75.3"
PARENT = "419801b02f7d40cc8b185198c4ab20dd0a5fe8bd6dde245fa3d0046618cce495"
SCHEMA = """
create table energy_certificate(
  parcel_id text not null references parcel(id),
  position integer not null check(position > 0),
  scope text not null check(scope in ('whole_building','individual_unit','commercial_unit','unknown')),
  grade text check(grade in ('A','B','C','D','E','F','G')),
  observed text,
  primary key(parcel_id,position)
) without rowid
"""


def allowed_rows(cert, links, refs):
    cert = cert.loc[cert.schema_suspect.eq(False)]
    pairs = memberships(cert, links)
    pairs = pairs.loc[pairs.parcel_ref14.isin(refs)].merge(
        cert[["certificate_id", "consumption_rating", "observation_date"]].drop_duplicates(
            "certificate_id"
        ),
        on="certificate_id",
        validate="many_to_one",
    )
    pairs["grade"] = pairs.consumption_rating.where(
        pairs.consumption_rating.isin(list("ABCDEFG")), None
    )
    pairs = pairs.sort_values(
        ["parcel_ref14", "scope_group", "observation_date", "grade"],
        ascending=[True, True, False, True],
        na_position="last",
    )
    pairs["position"] = pairs.groupby("parcel_ref14").cumcount() + 1
    for row in pairs.itertuples(index=False):
        day = row.observation_date.date().isoformat() if pd.notna(row.observation_date) else None
        yield (
            row.parcel_ref14,
            row.position,
            row.scope_group,
            row.grade if pd.notna(row.grade) else None,
            day,
        )


def validate_counts(db):
    mismatch = db.execute(
        """
        select count(*) from parcel p left join (
          select parcel_id,count(*) as total,sum(scope='whole_building') as whole
          from energy_certificate group by parcel_id
        ) c on c.parcel_id=p.id
        where p.total != coalesce(c.total,0) or p.whole != coalesce(c.whole,0)
        """
    ).fetchone()[0]
    if mismatch:
        raise ValueError(f"El detalle no coincide con los recuentos en {mismatch} parcelas")


def build(base, root, out):
    src = base / "public.sqlite"
    if sha(src) != PARENT or sha(root / "manifest.json") != PIN:
        raise ValueError("Instantánea de origen inesperada")
    parents = json.loads((root / "manifest.json").read_text())["files"]

    def checked(key):
        path = root / key
        if sha(path) != parents[key]["sha256"]:
            raise ValueError(key)
        return path

    out.mkdir(parents=True, exist_ok=False)
    dest = out / "public.sqlite"
    shutil.copyfile(src, dest)
    with closing(sqlite3.connect(dest)) as db:
        db.execute("pragma foreign_keys=on")
        db.execute(SCHEMA)
        for code in NAMES:
            refs = {r[0] for r in db.execute("select id from parcel where code=?", (code,))}
            prefix = f"data/processed/energy/session_13_final_03/municipalities/{code}/"
            cert = pd.read_parquet(
                checked(prefix + "certificates.parquet"),
                columns=[
                    "certificate_id",
                    "edif_tipo",
                    "identity_status",
                    "date_after_capture",
                    "observation_date",
                    "consumption_rating",
                    "schema_suspect",
                ],
            )
            links = pd.read_parquet(
                checked(prefix + "links.parquet"),
                columns=["certificate_id", "link_level", "parcel_ref14"],
            )
            db.executemany(
                "insert into energy_certificate values (?,?,?,?,?)", allowed_rows(cert, links, refs)
            )
        validate_counts(db)
        info = json.loads(db.execute("select info from metadata").fetchone()[0])
        info["version"] = VERSION
        db.execute("update metadata set info=?", (json.dumps(info, ensure_ascii=False),))
        if (
            db.execute("pragma integrity_check").fetchall() != [("ok",)]
            or db.execute("pragma foreign_key_check").fetchone()
        ):
            raise ValueError("Error de integridad")
        count = db.execute("select count(*) from energy_certificate").fetchone()[0]
        db.commit()
    manifest = dict(version=VERSION, sha256=sha(dest), parent=PARENT, certificate_rows=count)
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", type=Path, default=Path("data/public/s75b"))
    parser.add_argument("--root", type=Path, default=ROOT)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.base, args.root, args.output)
