"""Reviewed, normalized documentary inputs backed by the S66 evidence model."""

from __future__ import annotations

import json
import re
from urllib.parse import urlsplit
from dataclasses import dataclass, field

from madrid_rehab.bdns import normalize_nif
from madrid_rehab.session65_administrative import checked_date, normalized, official
from madrid_rehab.session65_raw import stable_id
from madrid_rehab.session66_master import (
    ROOT,
    SCHEMA,
    compact,
    historical_ndps,
    import_record,
    relation,
)

FAMILIES = {
    "communities_v1": {"community"},
    "grants_v1": {"grant", "grant_programme"},
    "inspections_v1": {"inspection"},
    "territory_v1": {"ceee", "inspire_ad", "rc14", "parcel", "portal", "address", "building"},
    "administrative_v1": {
        "license",
        "declaration",
        "contract",
        "authorization",
        "order",
        "work",
        "borme",
        "cae",
        "territorial_scope",
    },
}
GRANT = {
    "solicitud",
    "propuesta",
    "concesion",
    "concesion_publicada_snpsap",
    "pago",
    "exclusion",
    "renuncia",
    "anulacion",
    "obra_realizada",
    "concesion_publicada_en_conjunto_municipal",
    "convocatoria",
    "modificacion",
}
INSPECTION = {
    "obligacion_ite_publicada",
    "obligacion_iee_publicada",
    "obligacion_padron_ite_o_iee",
    "obligacion_primer_iee_publicada",
    "calendario_publicado",
    "inspeccion_realizada",
    "resultado_favorable_publicado",
    "resultado_desfavorable_publicado",
}
TERRITORY = {
    "ceee": r"[0-9]{2}/[0-9]{6}\.[0-9]/[0-9]{2}",
    "inspire_ad": r"(?:ES\.SDGC\.AD\.)?[0-9]{2}\.[0-9]{3}\.[A-Z0-9.\-]+",
    "rc14": r"[A-Z0-9]{14}",
    "parcel": r"[A-Z0-9]{14}",
}


def normalize(data, approval):
    if not isinstance(data, dict) or data.get("kind") not in FAMILIES[approval["adapter"]]:
        return None, "schema_review"
    text = ("key", "status", "name", "nif", "municipality", "address", "case_id", "date")
    if any(data.get(k) is not None and not isinstance(data[k], str) for k in text):
        return None, "schema_review"
    row = {k: (data.get(k) or "").strip() for k in text}
    kind = row["kind"] = data["kind"]
    payload = data.get("payload", {})
    if not isinstance(payload, dict) or not row["key"] or not row["status"]:
        return None, "schema_review"
    if row["date"] and not checked_date(row["date"]):
        return None, "date_review"
    if kind in {"grant", "grant_programme"} and row["status"] not in GRANT:
        return None, "administrative_state_review"
    if kind == "inspection" and row["status"] not in INSPECTION:
        return None, "inspection_state_review"
    if kind in TERRITORY and not re.fullmatch(TERRITORY[kind], row["key"]):
        return None, "identifier_review"
    if kind in {"parcel", "rc14"} and not re.fullmatch(r"28[0-9]{3}", str(payload.get("ine", ""))):
        return None, "municipal_scope_review"
    if kind == "inspire_ad":
        row["key"] = row["key"].removeprefix("ES.SDGC.AD.")
    for field_name in ("rc14_published", "ine", "municipality_ine", "ndp"):
        if payload.get(field_name) is not None and not isinstance(payload[field_name], str):
            return None, "schema_review"
    row["payload"] = dict(payload)
    # Candidates from separate masters are recomputed by the destination when possible.
    row["payload"].pop("existing_grant_candidates", None)
    if kind not in {"community", "grant"}:
        row["payload"].pop("community_beneficiary", None)

    if kind in {"parcel", "rc14"}:
        row["payload"]["rc14_published"] = row["key"]
        row["key"] = f"{payload['ine']}:{row['key']}"
    if kind == "ceee" or kind == "inspire_ad":
        row["payload"].pop("s65_key_ids", None)
        row["payload"].pop("s65_key_id", None)
    if kind in {"grant", "grant_programme", "inspection", "community"} and not official(
        approval["url"]
    ):
        # Private publications can be staged, but may not establish official acts or NIF identities.
        return None, "official_source_review"
    if row["status"] == "concesion_publicada_snpsap":
        code = str(payload.get("published_concession_id", ""))
        valid = normalize_nif(row["nif"])
        row["payload"].pop("canonical_grant_id", None)
        if (
            row["key"] == f"bdns:{code}"
            and code.isdecimal()
            and valid
            and valid.startswith("H")
            and payload.get("community_beneficiary") is True
        ):
            row["payload"]["canonical_grant_id"] = row["key"]
    return row, "documentary_integrated"


@dataclass
class Documentary:
    db: object
    literals: set = field(default_factory=set)
    ndps: dict = field(default_factory=dict)
    postal: dict = field(default_factory=dict)

    def start(self):
        self.db.executescript(SCHEMA)
        for t, col in (
            ("s65_community_reference", "community_key"),
            ("s66_community_reference", "literal_key"),
        ):
            if self.db.execute("SELECT 1 FROM sqlite_schema WHERE name=?", (t,)).fetchone():
                self.literals.update(
                    r[0]
                    for r in self.db.execute(
                        f"SELECT DISTINCT {col} FROM {t} WHERE {col} IS NOT NULL"
                    )
                )
        self.ndps, self.postal = historical_ndps(ROOT)

    def add(self, row, review, resource, dataset, locator):
        db = self.db
        if row["kind"] == "contract":
            row["kind"] = "contract_document"
        rid = stable_id("s66", row["kind"], row["key"])
        previous = db.execute(
            """SELECT r.status,r.published_nif,r.payload,s.url FROM s66_record r
                JOIN s66_source s ON s.source_id=r.first_source_id WHERE r.record_id=?""",
            (rid,),
        ).fetchone()
        resolved_reference = None
        if previous:
            earlier = json.loads(previous["payload"])
            shared = ("amount_cents", "call_id", "published_concession_id")
            if (
                previous["status"] != row["status"]
                or bool(
                    previous["published_nif"]
                    and row["nif"]
                    and previous["published_nif"] != row["nif"]
                )
                or any(
                    earlier.get("payload", {}).get(k) is not None
                    and row["payload"].get(k) is not None
                    and earlier["payload"][k] != row["payload"][k]
                    for k in shared
                )
            ):
                return "documentary_conflict", rid
            if row["kind"] == "community" and not previous["published_nif"] and row["nif"]:
                validated = normalize_nif(row["nif"]) or ""
                same_reference = all(
                    normalized(row[key])
                    and normalized(row[key]) == normalized(earlier.get(key) or "")
                    for key in ("name", "municipality", "address", "case_id")
                )
                if (
                    same_reference
                    and validated.startswith("H")
                    and urlsplit(previous["url"]).hostname == urlsplit(review["url"]).hostname
                ):
                    different = db.execute(
                        """
                        SELECT 1 FROM s66_relationship l JOIN s66_record r USING(record_id)
                        WHERE l.predicate='community_reference_resolution' AND l.target=?
                        AND r.published_nif<>?
                    """,
                        (rid, validated),
                    ).fetchone()
                    if different:
                        return "documentary_conflict", rid
                    resolved_reference = rid
                    row["nif"] = validated
                    row["key"] += ":identity:" + validated
                    rid = stable_id("s66", row["kind"], row["key"])
                else:
                    return "documentary_review", rid
        if row["kind"] in {"ceee", "inspire_ad"}:
            namespace = "CEEE" if row["kind"] == "ceee" else "INSPIRE_AD"
            keys = [
                r[0]
                for r in db.execute(
                    "SELECT key_id FROM s65_territorial_key WHERE namespace=? AND source_key=?",
                    (namespace, row["key"]),
                )
            ]
            if namespace == "CEEE":
                row["payload"]["s65_key_ids"] = keys
            elif len(keys) == 1:
                row["payload"]["s65_key_id"] = keys[0]
        sid = stable_id("acquisition-document", review["url"], resource["sha256"])
        row.update(source=sid, locator=compact([dataset, locator]))
        source = {
            "source_id": sid,
            "url": review["url"],
            "terms": review["terms"],
            "retrieved_at": review.get("published_or_retrieved_at", ""),
            "batch": "acquisition_documentary",
        }
        db.execute(
            """INSERT OR IGNORE INTO s66_source VALUES(?,?,?,?,?,?,?,?,?,?)""",
            (
                sid,
                source["url"],
                resource["sha256"],
                f"acquisition:sha256:{resource['sha256']}",
                source["terms"],
                source["retrieved_at"],
                None,
                0,
                source["batch"],
                compact(review),
            ),
        )
        import_record(db, row, {sid: source}, None, None, self.literals, self.ndps, self.postal)
        if resolved_reference:
            relation(
                db,
                rid,
                "community_reference_resolution",
                resolved_reference,
                "verified",
                "same_publisher_case_scoped_document_name_address_and_published_h",
            )
        candidate = db.execute(
            "SELECT 1 FROM s66_relationship WHERE record_id=? AND predicate='historical_grant_candidate'",
            (rid,),
        ).fetchone()
        invalid = db.execute(
            """SELECT 1 FROM s66_community_reference
             WHERE record_id=? AND disposition IN ('identifier_review','incomplete_literal')""",
            (rid,),
        ).fetchone()
        if candidate or invalid:
            return "documentary_review", rid
        return ("documentary_enriched" if previous else "documentary_integrated"), rid
