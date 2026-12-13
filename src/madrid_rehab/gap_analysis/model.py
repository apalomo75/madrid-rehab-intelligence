"""Read-only measurements over the private commercial and documentary catalogue."""

from __future__ import annotations

import csv
import re
import sqlite3
from collections import Counter
from contextlib import closing, contextmanager
from datetime import date, timedelta

from madrid_rehab.session65_administrative import normalized
from madrid_rehab.session65_raw import stable_id
from madrid_rehab.session66_master import ROOT

BASE = ROOT / "data/private/session_66/master_session66.sqlite"
REPORTS = ROOT / "reports"
ROLES = {
    "administrator": "administrators",
    "administrator_individual": "administrators",
    "rehabilitator": "rehabilitators",
    "auxiliary": "auxiliaries",
}
CHANNELS = ("phone", "email", "website")
COVERAGE = (
    "investigada_integrada",
    "investigada_sin_resultados_pertinentes",
    "investigacion_parcial",
    "localizada_pendiente",
    "restringida",
    "no_investigada",
    "cobertura_no_determinada",
)
WEIGHTS = {"utility": 30, "volume": 25, "evidence": 20, "ease": 15, "automation": 10}


@contextmanager
def connect(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA query_only=ON")
        yield db


def table(db, name):
    return db.execute("SELECT 1 FROM sqlite_schema WHERE name=?", (name,)).fetchone() is not None


def query(db, sql, args=()):
    return [dict(row) for row in db.execute(sql, args)]


def csv_rows(file):
    if file.exists():
        with file.open(encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))
    return []


def professionals(db, as_of):
    data = query(
        db,
        """
    WITH contacts AS (
      SELECT c.entity_id, max(c.contact_type='phone') AS phone, max(c.contact_type='email') AS email,
             max(c.contact_type='website') AS website, max(date(s.checked_on)) AS reviewed,
             max(CASE WHEN c.contact_type='website' THEN c.contact_value END) AS published_web
      FROM commercial_entity_contact c JOIN commercial_entity_source s USING(source_link_id) GROUP BY c.entity_id
    ), office AS (
      SELECT entity_id, max(CASE WHEN address IS NOT NULL AND trim(address)!=''
        AND lower(territorial_type) NOT LIKE 'servicio%' AND lower(territorial_type) NOT LIKE 'service_declared%'
        THEN 1 ELSE 0 END) AS address_known,
        max(lower(territorial_type) LIKE '%histor%' OR lower(territorial_type) LIKE '%candidate%') AS historical,
        max(CASE WHEN lower(territorial_type) NOT LIKE '%histor%' AND lower(territorial_type) NOT LIKE '%candidate%'
          AND coalesce(nullif(trim(address),''),nullif(trim(municipality),'')) IS NOT NULL
          AND evidence_level IN ('A','B') THEN 1 ELSE 0 END) AS qualified
      FROM commercial_entity_office GROUP BY entity_id
    ), specs AS (
      SELECT entity_id,group_concat(DISTINCT specialty) AS specialties,
        max(evidence_level IN ('A','B') AND claim_type!='declared') AS supported
      FROM commercial_entity_specialty GROUP BY entity_id
    ), service AS (
      SELECT entity_id,count(*) AS areas FROM commercial_entity_service_area GROUP BY 1
    ), project AS (
      SELECT entity_id,max(evidence_level IN ('C','D','X')) AS project_review
      FROM commercial_entity_project_observation GROUP BY 1
    ), source AS (
      SELECT entity_id,min(source_url) AS source_url,
        count(DISTINCT source_link_id) AS source_observations,
        count(DISTINCT nullif(trim(json_extract(raw_json,'$.legal_name')),'')) AS legal_names,
        max(CASE WHEN lower(raw_json) LIKE '%históric%' OR lower(raw_json) LIKE '%borme%' THEN 1 ELSE 0 END) AS historical_activity,
        count(DISTINCT nullif(trim(json_extract(raw_json,'$.tax_id')),'')) AS tax_values
      FROM commercial_entity_source WHERE json_valid(raw_json) GROUP BY 1
    ), candidates AS (
      SELECT entity_id_left AS entity_id FROM commercial_identity_candidate WHERE status='pending_review'
      UNION SELECT entity_id_right FROM commercial_identity_candidate WHERE status='pending_review'
    )
    SELECT e.entity_id,e.entity_type,e.display_name,e.office_municipality AS municipality,e.tax_id,e.evidence_level,
           coalesce(c.phone,0) AS phone,coalesce(c.email,0) AS email,coalesce(c.website,0) AS website,
           c.published_web,c.reviewed,coalesce(o.address_known,0) AS address_known,
           coalesce(o.historical AND NOT o.qualified,0) AS historical_office,
           s.specialties,coalesce(s.supported,0) AS specialty_supported,coalesce(v.areas,0) AS declared_areas,
           coalesce(p.project_review,0) AS project_review,source.source_url,
           coalesce(source.legal_names,0) AS legal_names,coalesce(source.tax_values,0) AS tax_values,
           coalesce(source.historical_activity,0) AS historical_activity,
           coalesce(source.source_observations,0) AS source_observations,
           candidates.entity_id IS NOT NULL AS possible_duplicate
    FROM commercial_entity e LEFT JOIN contacts c USING(entity_id) LEFT JOIN office o USING(entity_id)
    LEFT JOIN specs s USING(entity_id) LEFT JOIN service v USING(entity_id) LEFT JOIN project p USING(entity_id)
    LEFT JOIN source USING(entity_id) LEFT JOIN candidates USING(entity_id)
    WHERE e.entity_type IN ('administrator','administrator_individual','rehabilitator','auxiliary')
    ORDER BY e.entity_id
    """,
    )
    threshold = (as_of - timedelta(days=365)).isoformat()
    for row in data:
        row["family"] = ROLES[row["entity_type"]]
        row["categorization"] = professional_category(row)
        row["any_contact"] = any(row[key] for key in CHANNELS)
        row["potentially_stale_contact"] = bool(row["reviewed"] and row["reviewed"] < threshold)
        row["undated_contact"] = row["any_contact"] and not row["reviewed"]
        row["missing"] = [
            key
            for key in (
                *CHANNELS,
                "municipality",
                "tax_id",
                "address_known",
                "specialties",
                "declared_areas",
            )
            if not row[key]
        ]
        if row["possible_duplicate"] or row["tax_values"] > 1 or row["legal_names"] > 1:
            row["missing"].append("identity_review")
        if row["potentially_stale_contact"]:
            row["missing"].append("contact_review")
    return data


def professional_category(row):
    text = normalized(row["specialties"] or "")
    for name, expression in (
        ("cae_agent", r"\bcae\b|sujeto delegado"),
        ("rehabilitation_agent", r"agente rehabilitador"),
        ("general_contractor", r"construccion general|contratista general"),
        ("technical", r"inspeccion|arquitectura|ingenieria|consultoria|verificacion"),
        ("specialized", r"ascensor|fachada|cubierta|impermeabil|instalacion|aislamiento"),
    ):
        if re.search(expression, text):
            return name
    return "role_only"


def municipalities():
    path = ROOT / "data/processed/territory/session_12_1_final_01/municipalities.parquet"
    if path.exists():
        import pyarrow.parquet as pq

        return pq.read_table(path, columns=["municipality_code", "name"]).to_pylist()
    return [
        {"municipality_code": r["municipality_code"], "name": r["municipality"]}
        for r in csv_rows(REPORTS / "session_64/municipality_coverage.csv")
    ]


def municipality_index(catalogue):
    index = {}
    for item in catalogue:
        name = item["name"]
        code = item["municipality_code"]
        index[code] = code
        index[normalized(name)] = code
        if "(" in name and name.endswith(")"):
            first, article = name[:-1].split("(", 1)
            index[normalized(article + " " + first)] = code
    return index


def exact_code(index, code, name):
    return index.get(code) or index.get(normalized(name or ""))


def communities(db):
    records = query(
        db,
        """
       SELECT 's65' AS session,c.observation_id AS record_id,c.community_nif AS nif,c.community_key AS literal_key,
              c.published_name AS name,c.municipality,c.published_address AS address,
              a.case_id,o.source_url,c.identity_status AS state
       FROM s65_community_reference c JOIN s65_observation o USING(observation_id)
       LEFT JOIN s65_administrative_observation a USING(observation_id)
       UNION ALL
       SELECT 's66',c.record_id,c.nif,c.literal_key,r.published_name,r.municipality,r.address,
              r.case_id,s.url,c.disposition
       FROM s66_community_reference c JOIN s66_record r USING(record_id)
       JOIN s66_source s ON s.source_id=r.first_source_id
       ORDER BY session,record_id
    """,
    )
    resolved = {
        row[0]
        for row in db.execute("""
        SELECT target FROM s66_relationship WHERE predicate='community_reference_resolution'
        AND evidence='verified'
    """)
    }
    by_identity = {}
    for r in records:
        identifier = r["nif"] or r["literal_key"] or r["record_id"]
        entry = by_identity.setdefault(
            identifier, {**r, "key": identifier, "occurrences": 0, "sources": set(), "cases": set()}
        )
        entry["occurrences"] += 1
        if r["record_id"] in resolved and r["session"] == "s66":
            entry["resolved_occurrences"] = entry.get("resolved_occurrences", 0) + 1
        if r["source_url"]:
            entry["sources"].add(r["source_url"])
        if r["case_id"]:
            entry["cases"].add(r["case_id"])
        for field in ("municipality", "address", "name", "case_id", "source_url"):
            if not entry[field]:
                entry[field] = r[field]
    for entry in by_identity.values():
        entry["verified_identity_resolution"] = (
            not entry["nif"] and entry.get("resolved_occurrences", 0) == entry["occurrences"]
        )
        entry["sources"] = sorted(entry["sources"])
        entry["cases"] = sorted(entry["cases"])
        entry["full_address"] = bool(re.search(r"\b\d+[A-Za-z]?\b", entry["address"] or ""))
    return list(by_identity.values())


def year_from_literal(value):
    text = str(value or "").strip()
    if re.fullmatch(r"(?:19|20)[0-9]{2}", text):
        return text
    if re.fullmatch(r"(?:19|20)[0-9]{2}-[0-9]{2}(?:-[0-9]{2})?", text):
        try:
            date.fromisoformat(text if len(text) == 10 else text + "-01")
            return text[:4]
        except ValueError:
            return ""
    match = re.fullmatch(r"([0-9]{1,2})/([0-9]{1,2})/((?:19|20)[0-9]{2})", text)
    if match:
        try:
            date(int(match[3]), int(match[2]), int(match[1]))
            return match[3]
        except ValueError:
            return ""
    return ""


def administrative(db, catalogue, research=()):
    index = municipality_index(catalogue)
    by_code = {item["municipality_code"]: item["name"] for item in catalogue}
    rows = query(
        db,
        """
        SELECT 's65' AS session,a.observation_id AS id,administrative_kind AS kind,a.municipality,a.municipality_code AS ine,
        coalesce(a.event_date,nullif(json_extract(o.payload_json,'$.fecha_acto_o_evidencia'),''),
                 nullif(json_extract(o.payload_json,'$.fecha_acto'),'')) AS day,a.published_state AS state,a.program_or_label AS programme,o.source_url AS url,
        a.case_id,a.published_address AS address,coalesce(nullif(json_extract(o.payload_json,'$.anio_obligacion'),''),nullif(json_extract(o.payload_json,'$.fecha_limite'),'')) AS obligation_year,
        a.fact_key AS document_key,c.community_nif AS nif
        FROM s65_administrative_observation a JOIN s65_observation o USING(observation_id)
        LEFT JOIN s65_community_reference c USING(observation_id)
        UNION ALL
        SELECT 's66',record_id,kind,r.municipality,
        coalesce(json_extract(r.payload,'$.payload.ine'),json_extract(r.payload,'$.payload.municipality_ine')),
        event_date,status,json_extract(r.payload,'$.payload.program'),s.url,case_id,address,
        json_extract(r.payload,'$.payload.obligation_year'),r.document_key,c.nif
        FROM s66_record r JOIN s66_source s ON s.source_id=r.first_source_id
        LEFT JOIN s66_community_reference c USING(record_id)
        WHERE kind IN ('grant','grant_programme','inspection','work','authorization','license','declaration','order')
    """,
    )
    if table(db, "session64_award_observation"):
        rows.extend(
            query(
                db,
                """
          SELECT 's64' AS session,observation_id AS id,'aid_observation' AS kind,
                 municipality_as_published AS municipality,NULL AS ine,NULL AS day,
                 administrative_status AS state,program AS programme,source_url AS url,case_id,
                 source_address AS address,NULL AS obligation_year,source_record_id AS document_key,
                 NULL AS nif FROM session64_award_observation
        """,
            )
        )
    grouped = {"grants": {}, "ite": {}}
    acts = []
    for r in rows:
        kind = r["kind"]
        code = exact_code(index, r["ine"], r["municipality"])
        r["code"] = code
        if kind in {
            "work",
            "authorization",
            "license",
            "declaration",
            "order",
            "work_or_administrative_action",
            "license_or_demanial_act",
        }:
            acts.append(r)
        group = (
            "grants"
            if kind in {"grant", "grant_programme", "aid_observation", "aid_aggregate"}
            else "ite"
            if kind in {"inspection", "inspection_or_obligation"}
            else None
        )
        if not group:
            continue
        year = year_from_literal(r["obligation_year"] if group == "ite" else r["day"])
        programme = (r["programme"] or "") if group == "grants" else ""
        key = (code or "", programme, year, r["state"] or "")
        entry = grouped[group].setdefault(
            key,
            {
                "municipality_code": code or "",
                "municipality": by_code.get(code, ""),
                "programme": programme,
                "year": year,
                "administrative_status": r["state"] or "",
                "coverage": "investigada_integrada",
                "source_urls": set(),
                "observations": 0,
                "case_without_nif": 0,
                "act_without_municipality": 0,
                "unresolved_year": 0,
            },
        )
        if r["url"]:
            entry["source_urls"].add(r["url"])
        entry["observations"] += 1
        entry["case_without_nif"] += bool(r["case_id"] and not r["nif"])
        entry["act_without_municipality"] += not bool(code)
        entry["unresolved_year"] += not bool(year)
    for g, cells in grouped.items():
        observed = {key[0] for key in cells}
        for item in research:
            if item.get("family") != g or item.get("coverage") not in COVERAGE:
                continue
            code = item.get("municipality_code", "")
            if code not in by_code:
                continue
            key = (code, item.get("programme", ""), item.get("year", ""), "")
            cells.setdefault(
                key,
                {
                    "municipality_code": code,
                    "municipality": by_code[code],
                    "programme": key[1],
                    "year": key[2],
                    "administrative_status": "",
                    "coverage": item["coverage"],
                    "source_urls": {item["url"]} if item.get("url") else set(),
                    "observations": 0,
                    "case_without_nif": 0,
                    "act_without_municipality": 0,
                    "unresolved_year": 0,
                },
            )
        logged = {key[0] for key in cells}
        for code in sorted(set(by_code) - logged):
            cells[code, "", "", ""] = {
                "municipality_code": code,
                "municipality": by_code[code],
                "programme": "",
                "year": "",
                "administrative_status": "",
                "coverage": "cobertura_no_determinada",
                "source_urls": set(),
                "observations": 0,
                "case_without_nif": 0,
                "act_without_municipality": 0,
                "unresolved_year": 0,
            }
        grouped[g] = {
            "rows": [cells[key] for key in sorted(cells)],
            "municipalities_without_integrated_evidence": len(set(by_code) - observed),
        }
    return grouped, acts


def territorial(db):
    return query(
        db,
        """
      SELECT k.namespace,k.scope,count(*) AS known_keys,
       sum(EXISTS(SELECT 1 FROM s65_local_key_match m WHERE m.key_id=k.key_id)
        OR EXISTS(SELECT 1 FROM s66_relationship r WHERE r.predicate='historical_territorial_identifier' AND r.target=k.key_id)) AS matched_codes
      FROM s65_territorial_key k GROUP BY 1,2 ORDER BY 1,2
    """,
    )


def energy_diagnostics(db):
    return query(
        db,
        """
      SELECT coalesce(nullif(trim(municipality),''),'') AS municipality,count(*) AS certificates,
             sum(nullif(trim(address),'') IS NULL) AS without_published_address,
             sum(nullif(trim(json_extract(payload,'$.payload.edif_refcat')),'') IS NULL)
                 AS without_published_cadastral_literal
      FROM s66_record WHERE kind='ceee' GROUP BY 1 ORDER BY 1
    """,
    )


def madrid_diagnostics(db):
    return query(
        db,
        """
      SELECT coalesce(json_extract(o.payload_json,'$.codigo_distrito'),'') AS district,
             coalesce(json_extract(o.payload_json,'$.codigo_barrio'),'') AS neighborhood,
             a.administrative_kind AS kind,count(*) AS observations,
             sum(nullif(trim(a.published_address),'') IS NULL) AS without_literal_address
      FROM s65_administrative_observation a JOIN s65_observation o USING(observation_id)
      WHERE a.municipality_code='28079'
      GROUP BY 1,2,3 ORDER BY 1,2,3
    """,
    )


def relations(db):
    return query(
        db,
        """
       SELECT 's66' AS session,l.record_id AS record_id,l.predicate AS predicate,l.evidence AS evidence,
              l.target AS target,l.basis AS basis,r.municipality,s.url AS source_url
       FROM s66_relationship l JOIN s66_record r USING(record_id) JOIN s66_source s ON s.source_id=r.first_source_id
       WHERE l.evidence IN ('candidate','declared')
       UNION ALL
       SELECT 's65',l.observation_id,l.relation_type,
         CASE l.relation_status WHEN 'candidate_same_address_only' THEN 'candidate'
                                WHEN 'declared_first_party' THEN 'declared' ELSE 'reference_only' END,
         l.object_label,l.relation_status,a.municipality,o.source_url
       FROM s65_documentary_relationship l JOIN s65_observation o USING(observation_id)
       LEFT JOIN s65_administrative_observation a USING(observation_id)
       WHERE l.relation_status IN ('candidate_same_address_only','declared_first_party','reference_only')
       ORDER BY session,record_id,predicate,target
    """,
    )


def source_gaps(db, as_of):
    rows = query(
        db,
        """
       WITH used AS (SELECT o.source_id,count(*) AS occurrences FROM s66_occurrence o GROUP BY 1)
       SELECT r.source_id AS id,r.url AS url,r.batch AS family,r.municipality,r.retrieved_at AS last_review,
              r.examined,coalesce(u.occurrences,0) AS occurrences,
              CASE WHEN u.occurrences IS NULL THEN 'captured_without_occurrences' ELSE 'documentary_integrated' END AS state,
              r.terms AS conditions, '' AS hint
       FROM s66_source r LEFT JOIN used u USING(source_id) ORDER BY r.source_id
    """,
    )
    for row in rows:
        try:
            age = (as_of - date.fromisoformat(row["last_review"][:10])).days
        except (ValueError, TypeError):
            age = None
        row["days_since_review"] = age
        row["freshness"] = "unknown" if age is None else "review_due" if age > 365 else "recorded"
    rows.extend(
        query(
            db,
            """
         SELECT r.resource_id AS id,'' AS url,r.lot AS family,'' AS municipality,'' AS last_review,
                NULL AS examined,count(o.observation_id) AS occurrences,
                CASE WHEN count(o.observation_id)=0 THEN 's65_original_or_alternative'
                     ELSE 's65_documentary' END AS state,
                'Consult source lineage before reuse' AS conditions,r.path AS hint,
                NULL AS days_since_review,'unknown' AS freshness
         FROM s65_resource r LEFT JOIN s65_observation o USING(resource_id) GROUP BY r.resource_id
    """,
        )
    )
    for r in csv_rows(REPORTS / "session_65/manual_source_backlog.csv"):
        url = r["url"]
        rows.append(
            {
                "id": stable_id("gap-source", url),
                "url": url,
                "family": r["fuente"],
                "municipality": "",
                "last_review": "",
                "examined": None,
                "occurrences": None,
                "state": "pending_or_restricted",
                "conditions": r["bloqueo"],
                "hint": r["pasos_legitimos"],
                "days_since_review": None,
                "freshness": "unknown",
            }
        )
    for r in csv_rows(REPORTS / "session_66/pending_acquisitions.csv"):
        rows.append(
            {
                "id": stable_id("gap-source", r["fuente_o_familia"]),
                "url": "",
                "family": r["fuente_o_familia"],
                "municipality": "",
                "last_review": "",
                "examined": None,
                "occurrences": None,
                "state": r["estado"],
                "conditions": r["evidencia"],
                "hint": r["siguiente_accion"],
                "days_since_review": None,
                "freshness": "unknown",
            }
        )
    if table(db, "acq_resource"):
        s70_exclusions = (
            "AND NOT EXISTS (SELECT 1 FROM s70_resource t WHERE "
            "t.route=acq_resource.route AND t.source_hash=acq_resource.sha256)"
            if table(db, "s70_resource")
            else ""
        )
        s71_exclusions = (
            "AND NOT EXISTS (SELECT 1 FROM s71_resource t WHERE "
            "t.route=acq_resource.route AND t.sha256=acq_resource.sha256 "
            "AND t.original=t.prior+t.added)"
            if table(db, "s71_resource")
            else ""
        )
        rows.extend(
            query(
                db,
                f"""
            SELECT id,'' AS url,format AS family,'' AS municipality,'' AS last_review,NULL AS examined,rows AS occurrences,
                   state,coalesce(error,'') AS conditions,route AS hint,NULL AS days_since_review,'unknown' AS freshness
            FROM acq_resource WHERE state NOT IN ('typed','container') {s70_exclusions} {s71_exclusions} ORDER BY id
        """,
            )
        )
    return rows


def semantic_sidecar_gaps(db):
    """Count gaps in typed source datasets without mixing them with canonical units."""
    if not table(db, "s70_dataset"):
        return []
    catalog = "SELECT family,state,rows,missing_keys FROM s70_dataset"
    if table(db, "s71_dataset"):
        catalog += " UNION ALL SELECT family,state,rows,missing_keys FROM s71_dataset"
    return query(
        db,
        f"""
        SELECT family, state, count(*) AS datasets, sum(rows) AS sidecar_rows, sum(rows) AS occurrences,
               sum(missing_keys) AS occurrences_missing_declared_keys
        FROM ({catalog}) GROUP BY family,state ORDER BY family,state
        """,
    )


def summary(db, prof, refs, coverage, territory, sources, relationship, acts):
    official_actors = {
        r[0]
        for r in db.execute("""
        SELECT record_id FROM s66_relationship WHERE evidence='verified' AND predicate='madrid_cadma_ndp'
        UNION SELECT l.observation_id FROM s65_documentary_relationship l WHERE l.evidence_level='verified'
            AND l.relation_type='madrid_cadma_ndp'
    """)
    }
    totals = {}
    scopes = {}
    for role in sorted(set(r["entity_type"] for r in prof)):
        subset = [r for r in prof if r["entity_type"] == role]
        scopes[role] = professional_totals(subset)
    for family in sorted(set(ROLES.values())):
        totals[family] = professional_totals([r for r in prof if r["family"] == family])
    return {
        **(
            {"semantic_sidecar_gaps": semantic_sidecar_gaps(db)} if table(db, "s70_dataset") else {}
        ),
        "professionals": totals,
        "professional_roles": scopes,
        "communities_h": db.execute(
            "SELECT count(*) FROM community WHERE nif LIKE 'H%'"
        ).fetchone()[0],
        "canonical_grant_events": db.execute("SELECT count(*) FROM grant_event").fetchone()[0],
        "canonical_bdns": db.execute(
            "SELECT count(*) FROM grant_event WHERE id LIKE 'bdns:%'"
        ).fetchone()[0],
        "community_references_without_h": sum(
            not r["nif"] and not r["verified_identity_resolution"] for r in refs
        ),
        "community_refs_without_h_full_address_and_case": sum(
            not r["nif"] and r["full_address"] and bool(r["cases"]) for r in refs
        ),
        "community_h_with_documented_address_in_reference_register": sum(
            bool(r["nif"] and r["address"]) for r in refs
        ),
        "community_without_h_candidate_edges_s66": db.execute(
            "SELECT count(*) FROM s66_relationship WHERE predicate='historical_community_literal_candidate'"
        ).fetchone()[0],
        "community_reference_keys_with_multiple_urls": sum(len(r["sources"]) > 1 for r in refs),
        "municipal_coverage": {
            g: d["municipalities_without_integrated_evidence"] for g, d in coverage.items()
        },
        "source_states": dict(Counter(r["state"] for r in sources)),
        "source_pending_register_entries": sum(r["occurrences"] is None for r in sources),
        "documentary_acts_without_verified_ndp_in_compared_relations": sum(
            a["id"] not in official_actors for a in acts
        ),
        "documentary_acts_without_literal_address": sum(not a["address"] for a in acts),
        "territorial_totals": {
            ns: {
                "known": sum(r["known_keys"] for r in territory if r["namespace"] == ns),
                "unreconciled": sum(
                    r["known_keys"] - r["matched_codes"] for r in territory if r["namespace"] == ns
                ),
            }
            for ns in sorted({r["namespace"] for r in territory})
        },
        "relationship_review_observations": dict(Counter(r["evidence"] for r in relationship)),
    }


def professional_totals(rows):
    return {
        "total": len(rows),
        **{f"with_{k}": sum(bool(r[k]) for r in rows) for k in CHANNELS},
        "with_any": sum(r["any_contact"] for r in rows),
        "without_any": sum(not r["any_contact"] for r in rows),
        "without_phone_and_email": sum(not r["phone"] and not r["email"] for r in rows),
        "without_municipality": sum(not r["municipality"] for r in rows),
        "without_address": sum(not r["address_known"] for r in rows),
        "without_nif": sum(not r["tax_id"] for r in rows),
        "without_declared_area": sum(not r["declared_areas"] for r in rows),
        "without_specialty": sum(not r["specialties"] for r in rows),
        "weak_specialty": sum(
            bool(r["specialties"]) and not r["specialty_supported"] for r in rows
        ),
        "role_only": sum(r["categorization"] == "role_only" for r in rows),
        **{
            k: sum(bool(r[k]) for r in rows)
            for k in (
                "historical_office",
                "historical_activity",
                "project_review",
                "possible_duplicate",
                "potentially_stale_contact",
                "undated_contact",
            )
        },
        "contradictory_identity_fields": sum(
            r["tax_values"] > 1 or r["legal_names"] > 1 for r in rows
        ),
        "categories": dict(Counter(r["categorization"] for r in rows)),
    }
