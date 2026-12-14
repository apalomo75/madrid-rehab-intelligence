"""Offline publication gate. Private indexes never enter the deployment context."""

import argparse
from collections import defaultdict
from contextlib import closing
import csv
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3

import pyarrow.parquet as pq

MASTER = Path("data/private/session_74/master_session74.sqlite")
MASTER_PIN = "ef303251910d016a9d67eb5ddbee73448bbc821e8d3bd95bfbb7009a447276a5"
PUBLIC = Path("data/public/s75b/public.sqlite")
PUBLIC_PIN = "419801b02f7d40cc8b185198c4ab20dd0a5fe8bd6dde245fa3d0046618cce495"
POLICY = Path("config/session75c_families.csv")
SCOPES = {
    "A": "agregado o metadato tras licencia",
    "P": "privado sensible",
    "R": "conciliar antes de evaluar",
    "I": "control interno",
}
DELTA = {
    "s74_address": "territorial_link",
    "s74_program": "programme_schedule",
    "s74_professional": "professional_evidence",
    "s74_row": "source_control",
}
# Analogous concepts only. Never imply an S74 join from a shared label.
ANALOGUES = {
    "energy_certificate": ("/parcels/{ref}/energy", "recuento y letra de edificio"),
    "energy_aggregate": ("/stats", "cobertura CEEE municipal"),
    "municipality_reference": ("/municipalities", "selector de seis municipios"),
    "portal_index": ("/search", "buscador postal Madrid"),
    "portal_reference": ("/parcels/{ref}", "dirección vinculada a parcela"),
    "source_register": ("/health + /parcels/{ref}/evidence", "fuentes y licencias"),
}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n")


def export(path, rows):
    with path.open("x", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def connect(path):
    require(
        not any(Path(str(path) + suffix).exists() for suffix in ("-wal", "-journal")),
        "Snapshot abierto",
    )
    db = sqlite3.connect(path.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    db.row_factory = sqlite3.Row
    db.execute("pragma trusted_schema=off")
    return closing(db)


def checked(path, pin):
    require(not path.is_symlink() and sha(path) == pin, "Huella no aprobada")


def private_file(ds):
    base = Path("data/private") / ds["session"]
    path = base / ds["file"]
    require(path.resolve().is_relative_to((base / "datasets").resolve()), "Ruta no admitida")
    checked(path, ds["file_hash"])
    return path


def preview(index, family, part=0, limit=10):
    """Trusted offline analyst only. Return one batch, never concatenate unlike units."""
    if os.getenv("MADRID_REHAB_PUBLIC") == "1":
        raise PermissionError
    require(1 <= limit <= 100 and family.isidentifier() and part >= 0, "Selección inválida")
    ds = json.loads((index / (family + ".json")).read_text())["parts"][part]
    batch = next(pq.ParquetFile(private_file(ds)).iter_batches(batch_size=limit), None)
    return ds["unit"], batch.to_pylist() if batch else []


def profile(parts, target):
    """Materialize field completeness per source, never pool unrelated records."""
    import pyarrow.compute as pc

    rows = []
    for part in parts:
        counts = dict.fromkeys(part["columns"], 0)
        for batch in pq.ParquetFile(private_file(part)).iter_batches(batch_size=16384):
            for name, array in zip(batch.schema.names, batch.columns, strict=True):
                counts[name] += pc.count(array).as_py()
        rows.append(dict(file=part["file"], rows=part["rows"], unit=part["unit"], non_null=counts))
    dump(target, rows)


def private_catalog(db, index, previous):
    with POLICY.open() as stream:
        policies = list(csv.DictReader(stream))
    names = {r["family"] for r in policies}
    groups = defaultdict(list)
    paths = set()
    for n in (70, 71):
        for row in db.execute(f"select * from s{n}_dataset order by family,file"):
            d = dict(row, session=f"session_{n}", table=f"s{n}_dataset")
            path = private_file(d)
            require(path not in paths, "Partición duplicada")
            paths.add(path)
            parquet = pq.ParquetFile(path)
            require(parquet.metadata.num_rows == d["rows"], "Volumen incoherente")
            d["columns"] = parquet.schema_arrow.names
            groups[d["family"]].append(d)
    require(set(groups) == names and len(names) == len(policies) == 49, "Revisar taxonomía")
    sources = defaultdict(set)
    for h, route in db.execute(
        "select source_hash,route from s70_resource union select sha256,route from s71_resource"
    ):
        sources[h].add(json.loads(route)[-1])
    changes = {}
    for table, family in DELTA.items():
        digest = hashlib.sha256()
        rows = 0
        for row in db.execute(f"select * from {table} order by 1,2,3"):
            rows += 1
            digest.update(json.dumps(tuple(row)).encode())
        changes[family] = dict(
            table=table,
            rows=rows,
            sha256=digest.hexdigest(),
            fields=[r[1] for r in db.execute(f"pragma table_info({table})")],
        )
    matrix = []
    fingerprints = {}
    changed = []
    for rule in policies:
        family = rule["family"]
        require(rule["related"] in names, "Destino desconocido")
        parts = groups[family]
        for part in parts:
            part["resources"] = sorted(sources[part["source_hash"]])
            require(part["resources"], "Falta procedencia")
        data = dict(parts=parts, policy=rule, delta=changes.get(family), format=1)
        filename = family + ".json"
        target = index / filename
        content = json.dumps(data, ensure_ascii=False, sort_keys=True).encode()
        key = hashlib.sha256(content).hexdigest()
        fingerprints[family] = key
        summary = family + ".profile.json"
        if (
            previous
            and (previous / filename).is_file()
            and sha(previous / filename) == key
            and (previous / summary).is_file()
            and sha(previous / summary)
            == json.loads((previous.parent / "publication_manifest.json").read_text())["artifacts"][
                "private/" + summary
            ]
        ):
            shutil.copyfile(previous / summary, index / summary)
            shutil.copyfile(previous / filename, target)
        else:
            changed.append(family)
            profile(parts, index / summary)
            target.write_bytes(content)

        def values(field):
            return " | ".join(sorted({str(r[field]) for r in parts}))

        api, web = ANALOGUES.get(family, ("—", "—"))
        matrix.append(
            dict(
                **rule,
                records=sum(p["rows"] for p in parts),
                units=values("unit"),
                states=values("state"),
                partitions=len(parts),
                tables=values("table"),
                datasets=values("dataset"),
                fields=" | ".join(sorted({c for p in parts for c in p["columns"]})),
                keys=values("key_columns"),
                missing_keys=sum(p["missing_keys"] for p in parts),
                sources=" | ".join(sorted({s for p in parts for s in p["resources"]})),
                source_hashes=values("source_hash"),
                terms="Uso interno. Sin autorización conjunta de redistribución",
                private="Analista autorizado por finalidad",
                public="Excluida",
                destination=SCOPES[rule["scope"]],
                python="session71_reporting.query_families + session75c.preview",
                delta=json.dumps(changes.get(family, {})),
                direct_s74=False,
                api_s29=api,
                next_s29=web,
                projection_sha256=key,
            )
        )
    return matrix, dict(fingerprints=fingerprints, changed=changed, delta=changes)


def public_catalog():
    checked(PUBLIC, PUBLIC_PIN)
    with connect(PUBLIC) as db:
        require(
            db.execute("pragma integrity_check").fetchone()[0] == "ok"
            and not db.execute("pragma foreign_key_check").fetchone(),
            "Integridad pública",
        )
        info = json.loads(db.execute("select info from metadata").fetchone()[0])
        require(
            info["version"] == "75.2"
            and len(info["sources"]) == 3
            and all(s["license"] and s["url"].startswith("https://") for s in info["sources"]),
            "Revisar atribuciones",
        )
        tables = {
            t: dict(
                fields=[r[1] for r in db.execute(f"pragma table_info({t})")],
                records=db.execute(f"select count(*) from {t}").fetchone()[0],
            )
            for t in ("city", "parcel", "address", "geo", "metadata")
        }
        require(tables["parcel"]["records"] == tables["geo"]["records"], "Índice espacial")
        require(
            not db.execute(
                "select 1 from parcel where whole>total or (grade is not null and (whole<1 or grade not glob '[A-G]' or observed is null)) limit 1"
            ).fetchone(),
            "Ámbito energético",
        )
    return dict(
        **info,
        sha256=PUBLIC_PIN,
        tables=tables,
        origin="S29 → S75 → S75B",
        included=[
            "parcelas INSPIRE",
            "direcciones Madrid",
            "resumen CEEE",
            "cobertura municipal",
            "atribuciones",
        ],
        integrity="ok",
        foreign_key_violations=0,
    )


def package(out, public):
    # Explicit file allowlist. No source manifest, reports, secrets or repository context.
    for file in (
        "api/__init__.py",
        "api/catalog.py",
        "api/main.py",
        "api/spatial.py",
        "api/requirements.lock",
        "src/madrid_rehab/__init__.py",
        "src/madrid_rehab/postal_keys.py",
    ):
        target = out / file
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(file, target)
    (out / "catalogue").mkdir()
    dest = out / "catalogue/public.sqlite"
    shutil.copyfile(PUBLIC, dest)
    checked(dest, PUBLIC_PIN)
    dump(out / "catalogue/manifest.json", public)
    docker = Path("api/Dockerfile").read_text()
    require("USER 65534" in docker, "Revisar Dockerfile")
    (out / "Dockerfile").write_text(
        docker.replace("USER 65534", "COPY catalogue/ /catalogue/\nUSER 65534")
    )


def build(master, pin, root, previous=None):
    if os.getenv("MADRID_REHAB_PUBLIC") == "1":
        raise PermissionError
    checked(master, pin)
    require(not root.exists(), "Usar salida nueva")
    tmp = root.with_name(root.name + ".partial")
    index = tmp / "private"
    tmp.mkdir(mode=0o700, parents=True)
    index.mkdir()
    with connect(master) as db:
        require(
            db.execute("pragma integrity_check").fetchall()[0][0] == "ok"
            and not db.execute("pragma foreign_key_check").fetchone(),
            "Maestro inválido",
        )
        matrix, audit = private_catalog(db, index, previous)
    public = public_catalog()
    package(tmp / "beta", public)
    excluded = [
        dict(
            family=r["family"],
            records=r["records"],
            reason=r["terms"],
            gate=r["gate"],
            scope=r["scope"],
        )
        for r in matrix
    ]
    export(tmp / "family_web_coverage.csv", matrix)
    export(tmp / "excluded_data.csv", excluded)
    export(
        tmp / "query_readiness.csv",
        [
            {
                k: r[k]
                for k in (
                    "family",
                    "feature",
                    "python",
                    "related",
                    "keys",
                    "missing_keys",
                    "direct_s74",
                    "api_s29",
                    "next_s29",
                    "gate",
                    "destination",
                )
            }
            for r in matrix
        ],
    )
    manifest = dict(
        updated=datetime.now(timezone.utc).isoformat(),
        master=master.stem,
        master_sha256=pin,
        master_integrity="ok",
        master_fk_errors=0,
        public=public,
        included_from_master=[],
        excluded=excluded,
        private=audit,
        policy_sha256=sha(POLICY),
        artifacts={str(p.relative_to(tmp)): sha(p) for p in tmp.rglob("*") if p.is_file()},
    )
    dump(tmp / "publication_manifest.json", manifest)
    tmp.rename(root)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--master", type=Path, default=MASTER)
    parser.add_argument("--pin", default=MASTER_PIN)
    parser.add_argument("--previous", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    build(args.master, args.pin, args.output, args.previous)
