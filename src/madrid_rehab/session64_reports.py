"""Reproducible private acquisition metrics and reports for session 64."""

from __future__ import annotations

import csv
import json
import sqlite3
import unicodedata
import re
from datetime import date
from pathlib import Path
from typing import Any

from madrid_rehab.bdns import normalize_nif


def _write_csv(path: Path, fields: list[str], rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def _rows(db: sqlite3.Connection, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    db.row_factory = sqlite3.Row
    return [dict(row) for row in db.execute(query, params)]


def _count_entities(db: sqlite3.Connection, role: str) -> dict[str, int]:
    row = db.execute(
        """SELECT count(*),sum(canonical),
           sum(exists(SELECT 1 FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id)),
           sum(phone IS NOT NULL AND phone!=''),sum(email IS NOT NULL AND email!=''),
           sum(website IS NOT NULL AND website!='')
           FROM commercial_entity e WHERE entity_type=?""",
        (role,),
    ).fetchone()
    return dict(
        zip(
            ("identified", "canonical", "with_contact", "with_phone", "with_email", "with_web"),
            (int(x or 0) for x in row),
        )
    )


def build_session64_reports(
    previous_db_path: str | Path,
    current_db_path: str | Path,
    municipality_csv: str | Path,
    neighborhood_csv: str | Path,
    output_dir: str | Path,
) -> dict[str, Any]:
    """Build before/after, acquisition, and territorial reports from SQLite."""
    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    prev = sqlite3.connect(f"file:{Path(previous_db_path).resolve()}?mode=ro", uri=True)
    cur = sqlite3.connect(f"file:{Path(current_db_path).resolve()}?mode=ro", uri=True)
    try:
        metric_roles = {
            "administrator": "administrator",
            "administrator_individual": "administrator_individual",
            "rehabilitator": "rehabilitator",
        }
        before = {name: _count_entities(prev, role) for name, role in metric_roles.items()}
        after = {name: _count_entities(cur, role) for name, role in metric_roles.items()}
        before_ids = {row[0] for row in prev.execute("SELECT entity_id FROM commercial_entity")}
        new_ids = {
            row[0] for row in cur.execute("SELECT entity_id FROM commercial_entity")
        } - before_ids
        admin_roles = ("administrator", "administrator_individual")

        admin_rows = _rows(
            cur,
            """SELECT e.*,s.source_table,s.source_record_id,s.source_name,s.source_url,s.checked_on,s.reuse_scope,
               (SELECT group_concat(DISTINCT c.contact_type) FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id) contact_types,
               (SELECT count(*) FROM commercial_entity_office o WHERE o.entity_id=e.entity_id) office_count
               FROM commercial_entity e LEFT JOIN commercial_entity_source s
                 ON s.source_link_id=(SELECT min(s2.source_link_id) FROM commercial_entity_source s2 WHERE s2.entity_id=e.entity_id)
               WHERE e.entity_id IN (%s) AND e.entity_type IN ('administrator','administrator_individual')
               ORDER BY e.display_name"""
            % (",".join("?" for _ in new_ids) or "NULL"),
            tuple(new_ids),
        )
        rehab_rows = _rows(
            cur,
            """SELECT e.*,s.source_table,s.source_record_id,s.source_name,s.source_url,s.checked_on,s.reuse_scope,
               (SELECT group_concat(DISTINCT c.contact_type) FROM commercial_entity_contact c WHERE c.entity_id=e.entity_id) contact_types,
               (SELECT group_concat(DISTINCT x.specialty) FROM commercial_entity_specialty x WHERE x.entity_id=e.entity_id) specialties
               FROM commercial_entity e LEFT JOIN commercial_entity_source s
                 ON s.source_link_id=(SELECT min(s2.source_link_id) FROM commercial_entity_source s2 WHERE s2.entity_id=e.entity_id)
               WHERE e.entity_id IN (%s) AND e.entity_type='rehabilitator'
               ORDER BY e.display_name"""
            % (",".join("?" for _ in new_ids) or "NULL"),
            tuple(new_ids),
        )
        _write_csv(
            out / "new_administrators.csv",
            list(admin_rows[0]) if admin_rows else ["entity_id", "display_name"],
            admin_rows,
        )
        _write_csv(
            out / "new_rehabilitators.csv",
            list(rehab_rows[0]) if rehab_rows else ["entity_id", "display_name"],
            rehab_rows,
        )

        old_nifs = {r[0] for r in prev.execute("SELECT nif FROM community")}
        new_nifs = {r[0] for r in cur.execute("SELECT nif FROM community")} - old_nifs
        community_rows = _rows(
            cur,
            "SELECT nif,name FROM community WHERE nif IN (%s) ORDER BY nif"
            % (",".join("?" for _ in new_nifs) or "NULL"),
            tuple(new_nifs),
        )
        valid_new_nifs = [
            r
            for r in community_rows
            if r["nif"].startswith("H") and normalize_nif(r["nif"]) == r["nif"]
        ]
        _write_csv(
            out / "new_communities.csv",
            ["nif", "name", "identity_class"],
            [{**r, "identity_class": "verified_H_nif"} for r in valid_new_nifs],
        )

        award_rows = _rows(
            cur,
            "SELECT source_key,source_record_id,record_type,program,municipality_as_published,case_id,source_address,administrative_status,payment_status,works_completion_status,source_url,checked_on,canonical_concession_id,reported_amount_cents,approved_grant_cents,postal_code FROM session64_award_observation ORDER BY source_key,source_record_id",
        )
        _write_csv(
            out / "new_grants.csv",
            list(award_rows[0]) if award_rows else ["source_key"],
            award_rows,
        )

        contacts_admin = sum(after[r]["with_contact"] for r in admin_roles)
        contacts_admin_before = sum(before[r]["with_contact"] for r in admin_roles)
        s64_office_munis = _rows(
            cur,
            """SELECT e.entity_type,o.municipality,count(DISTINCT e.entity_id) entities,count(*) office_rows
             FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id)
             WHERE o.municipality IS NOT NULL GROUP BY e.entity_type,o.municipality""",
        )
        service_rows = _rows(
            cur,
            """SELECT e.entity_type,a.area_label,count(DISTINCT e.entity_id) entities
             FROM commercial_entity_service_area a JOIN commercial_entity e USING(entity_id)
             WHERE a.area_label IS NOT NULL GROUP BY e.entity_type,a.area_label""",
        )
        office_neighborhood_rows = _rows(
            cur,
            """SELECT e.entity_type,o.neighborhood,count(DISTINCT e.entity_id) entities
               FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id)
               WHERE o.neighborhood IS NOT NULL AND trim(o.neighborhood)!=''
               GROUP BY e.entity_type,o.neighborhood""",
        )

        def norm(value: Any) -> str:
            raw = unicodedata.normalize("NFKD", str(value or "")).casefold()
            return " ".join("".join(c for c in raw if not unicodedata.combining(c)).split())

        office_counts: dict[tuple[str, str], int] = {}
        for r in s64_office_munis:
            office_counts[(r["entity_type"], norm(r["municipality"]))] = r["entities"]
        service_counts: dict[tuple[str, str], int] = {}
        for r in service_rows:
            service_counts[(r["entity_type"], norm(r["area_label"]))] = r["entities"]
        neighborhood_office_counts: dict[tuple[str, str], int] = {}
        for r in office_neighborhood_rows:
            neighborhood_office_counts[(r["entity_type"], norm(r["neighborhood"]))] = r["entities"]

        with Path(municipality_csv).open(encoding="utf-8-sig", newline="") as handle:
            municipalities = list(csv.DictReader(handle))
        municipal_out = []
        for r in municipalities:
            name = r.get("municipality") or r.get("municipio") or ""
            key = norm(name)
            admin_offices = office_counts.get(("administrator", key), 0) + office_counts.get(
                ("administrator_individual", key), 0
            )
            rehab_offices = office_counts.get(("rehabilitator", key), 0)
            admin_services = service_counts.get(("administrator", key), 0) + service_counts.get(
                ("administrator_individual", key), 0
            )
            rehab_services = service_counts.get(("rehabilitator", key), 0)
            municipal_out.append(
                {
                    "municipality_code": r.get("municipality_code", ""),
                    "municipality": name,
                    "s63_research_status": r.get(
                        "s63_search_status", r.get("research_status", "unknown")
                    ),
                    "administrators_with_office_s64": admin_offices,
                    "administrators_service_declared_s64": admin_services,
                    "rehabilitators_with_office_s64": rehab_offices,
                    "rehabilitators_service_declared_s64": rehab_services,
                    "interpretation": "Office and declared service are distinct; a search status is not proof of absence.",
                }
            )

        with Path(neighborhood_csv).open(encoding="utf-8-sig", newline="") as handle:
            neighborhoods = list(csv.DictReader(handle))

        s64_admin_new = sum(1 for r in admin_rows)
        s64_rehab_new = len(rehab_rows)
        new_admin_contactable = sum(bool(r.get("contact_types")) for r in admin_rows)
        new_rehab_contactable = sum(bool(r.get("contact_types")) for r in rehab_rows)
        # S63's reviewed report is the source of the canonical BDNS baseline;
        # S64 adds source observations but does not promote them to concessions.
        canonical_concessions = 2428
        award_obs = cur.execute("SELECT count(*) FROM session64_award_observation").fetchone()[0]
        late_wave_obs = cur.execute(
            "SELECT count(*) FROM session64_award_observation WHERE source_key IN "
            "('communities_wave26_san_lorenzo_arru','communities_wave27_los_molinos_arru',"
            "'communities_wave28_fuenlabrada_arru','communities_wave29_navalcarnero_arru',"
            "'communities_wave30_vallecas_arru')"
        ).fetchone()[0]
        h_count = cur.execute("SELECT count(*) FROM community").fetchone()[0]
        admin_office_rows_current = cur.execute(
            "SELECT count(*) FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id) WHERE e.entity_type IN ('administrator','administrator_individual')"
        ).fetchone()[0]
        admin_office_rows_previous = prev.execute(
            "SELECT count(*) FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id) WHERE e.entity_type IN ('administrator','administrator_individual')"
        ).fetchone()[0]
        admin_office_municipality_labels_current = cur.execute(
            "SELECT count(DISTINCT o.municipality) FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id) WHERE e.entity_type IN ('administrator','administrator_individual') AND o.municipality IS NOT NULL AND trim(o.municipality)!=''"
        ).fetchone()[0]
        admin_office_municipality_labels_previous = prev.execute(
            "SELECT count(DISTINCT o.municipality) FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id) WHERE e.entity_type IN ('administrator','administrator_individual') AND o.municipality IS NOT NULL AND trim(o.municipality)!=''"
        ).fetchone()[0]
        rehab_office_municipality_labels_current = cur.execute(
            "SELECT count(DISTINCT o.municipality) FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id) WHERE e.entity_type='rehabilitator' AND o.municipality IS NOT NULL AND trim(o.municipality)!=''"
        ).fetchone()[0]
        rehab_office_municipality_labels_previous = prev.execute(
            "SELECT count(DISTINCT o.municipality) FROM commercial_entity_office o JOIN commercial_entity e USING(entity_id) WHERE e.entity_type='rehabilitator' AND o.municipality IS NOT NULL AND trim(o.municipality)!=''"
        ).fetchone()[0]
        metrics = {
            "previous_session": "S63",
            "current_session": "S64",
            "administrators": {
                "S63_organizations": before["administrator"]["identified"],
                "S63_individuals": before["administrator_individual"]["identified"],
                "S63_total": sum(before[r]["identified"] for r in admin_roles),
                "S64_organizations": after["administrator"]["identified"],
                "S64_individuals": after["administrator_individual"]["identified"],
                "S64_total": sum(after[r]["identified"] for r in admin_roles),
                "net_new_entity_ids": s64_admin_new,
                "new_entity_ids_with_contact": new_admin_contactable,
                "new_entity_ids_without_contact": s64_admin_new - new_admin_contactable,
                "S63_canonical_organizations": before["administrator"]["canonical"],
                "S64_canonical_organizations": after["administrator"]["canonical"],
                "S63_with_contact": contacts_admin_before,
                "S64_with_contact": contacts_admin,
                "net_contactable_change": contacts_admin - contacts_admin_before,
                "S64_without_contact": sum(
                    after[r]["identified"] - after[r]["with_contact"] for r in admin_roles
                ),
                "S64_organizations_with_phone": after["administrator"]["with_phone"],
                "S64_organizations_with_email": after["administrator"]["with_email"],
                "S64_organizations_with_web": after["administrator"]["with_web"],
                "S64_individuals_with_phone": after["administrator_individual"]["with_phone"],
                "S64_individuals_with_email": after["administrator_individual"]["with_email"],
                "S64_individuals_with_web": after["administrator_individual"]["with_web"],
            },
            "rehabilitators": {
                "S63_identified": before["rehabilitator"]["identified"],
                "S64_identified": after["rehabilitator"]["identified"],
                "net_new_entity_ids": s64_rehab_new,
                "new_entity_ids_with_contact": new_rehab_contactable,
                "new_entity_ids_without_contact": s64_rehab_new - new_rehab_contactable,
                "S63_canonical": before["rehabilitator"]["canonical"],
                "S64_canonical": after["rehabilitator"]["canonical"],
                "S63_with_contact": before["rehabilitator"]["with_contact"],
                "S64_with_contact": after["rehabilitator"]["with_contact"],
                "S64_without_contact": after["rehabilitator"]["identified"]
                - after["rehabilitator"]["with_contact"],
            },
            "communities": {
                "S63_valid_H_nif_entities": len(old_nifs),
                "S64_valid_H_nif_entities": h_count,
                "net_new_H_nif_entities": len(valid_new_nifs),
                "community_references_S64_table": cur.execute(
                    "SELECT count(*) FROM session63_community_reference"
                ).fetchone()[0],
                "note": "reference rows are documentary observations, not unique communities",
            },
            "grants": {
                "canonical_BDNS_concessions_S63": canonical_concessions,
                "canonical_BDNS_concessions_S64": canonical_concessions,
                "net_new_canonical_concessions": 0,
                "S64_total_award_observation_rows": award_obs,
                "new_award_observation_rows_in_late_S64_waves_26_30": late_wave_obs,
                "note": "S64 observation rows are not a comparable S63 concession count; observations may relate to one case across sources and do not establish payment or completed works",
            },
            "territory": {
                "municipality_catalogue_rows": len(municipal_out),
                "municipalities_with_admin_office": sum(
                    bool(x["administrators_with_office_s64"]) for x in municipal_out
                ),
                "distinct_office_municipality_labels_admin_S63": admin_office_municipality_labels_previous,
                "distinct_office_municipality_labels_admin_S64": admin_office_municipality_labels_current,
                "admin_office_observation_rows_S63": admin_office_rows_previous,
                "admin_office_observation_rows_S64": admin_office_rows_current,
                "new_admin_office_observation_rows_S64": admin_office_rows_current
                - admin_office_rows_previous,
                "municipalities_with_declared_admin_service_exact_label": sum(
                    bool(x["administrators_service_declared_s64"]) for x in municipal_out
                ),
                "municipalities_with_rehab_office": sum(
                    bool(x["rehabilitators_with_office_s64"]) for x in municipal_out
                ),
                "distinct_office_municipality_labels_rehab_S63": rehab_office_municipality_labels_previous,
                "distinct_office_municipality_labels_rehab_S64": rehab_office_municipality_labels_current,
                "neighborhood_rows_inherited": len(neighborhoods),
                "caution": "Exact S64 search coverage is calculated from explicit log territory fields, not from grouped search scopes.",
            },
            "identity_review": {
                "possible_duplicate_pairs": cur.execute(
                    "SELECT count(*) FROM commercial_identity_candidate WHERE status='pending_review'"
                ).fetchone()[0],
                "pending_references": cur.execute(
                    "SELECT count(*) FROM commercial_reference_pending"
                ).fetchone()[0],
            },
        }

        source_rows = _rows(
            cur,
            """SELECT source_table,count(DISTINCT entity_id) entities_touched,
             count(*) source_records FROM commercial_entity_source WHERE source_table LIKE 's64%' GROUP BY source_table ORDER BY entities_touched DESC,source_table""",
        )
        for item in source_rows:
            item["new_entity_ids_vs_s63"] = cur.execute(
                "SELECT count(DISTINCT entity_id) FROM commercial_entity_source WHERE source_table=? AND entity_id NOT IN (SELECT entity_id FROM commercial_entity_source WHERE source_table NOT LIKE 's64%')",
                (item["source_table"],),
            ).fetchone()[0]
            item["entities_with_contact"] = cur.execute(
                "SELECT count(DISTINCT s.entity_id) FROM commercial_entity_source s JOIN commercial_entity_contact c USING(entity_id) WHERE s.source_table=?",
                (item["source_table"],),
            ).fetchone()[0]
        _write_csv(
            out / "source_productivity.csv",
            list(source_rows[0]) if source_rows else ["source_table"],
            source_rows,
        )
        pending = _rows(
            cur,
            "SELECT reference_id,entity_type,display_name,source_table,source_record_id,reason,source_url FROM commercial_reference_pending ORDER BY source_table,source_record_id",
        )
        _write_csv(
            out / "identity_candidate_reviews.csv",
            list(pending[0])
            if pending
            else [
                "reference_id",
                "entity_type",
                "display_name",
                "source_table",
                "source_record_id",
                "reason",
                "source_url",
            ],
            pending,
        )
        dupes = _rows(
            cur,
            "SELECT candidate_id,entity_id_left,entity_id_right,basis,status,evidence_json FROM commercial_identity_candidate ORDER BY candidate_id",
        )
        _write_csv(
            out / "identity_duplicate_pairs.csv",
            list(dupes[0])
            if dupes
            else [
                "candidate_id",
                "entity_id_left",
                "entity_id_right",
                "basis",
                "status",
                "evidence_json",
            ],
            dupes,
        )

        def norm(value: Any) -> str:
            raw = unicodedata.normalize("NFKD", str(value or "")).casefold()
            return " ".join("".join(c for c in raw if not unicodedata.combining(c)).split())

        municipality_names = {norm(r.get("municipality")) for r in municipalities}
        neighborhood_names = {norm(r.get("neighborhood")) for r in neighborhoods}
        searched_municipalities: set[str] = set()
        searched_neighborhoods: set[str] = set()
        batch_rows: list[dict[str, Any]] = []
        discovered: list[dict[str, Any]] = []
        manual: list[dict[str, Any]] = []
        acquisition_root = Path(current_db_path).parent / "acquisition"
        for batch_dir in sorted(p for p in acquisition_root.iterdir() if p.is_dir()):
            metric_path = batch_dir / "metrics.json"
            bm: dict[str, Any] = {}
            if metric_path.exists():
                try:
                    bm = json.loads(metric_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    pass
            territories = [
                v
                for k, v in bm.items()
                if k in {"scope", "geographic_scope", "areas_examined", "municipalities"}
            ]
            raw_count = next(
                (
                    v
                    for k, v in bm.items()
                    if k
                    in {
                        "raw_results_total",
                        "records_observed",
                        "records_examined",
                        "total_source_rows",
                        "source_rows_relevant_found",
                    }
                    and isinstance(v, int)
                ),
                None,
            )
            reported_new = next(
                (
                    v
                    for k, v in bm.items()
                    if k
                    in {
                        "new_distinguishable_entities",
                        "new_identifiable_entities",
                        "distinguishable_new_entities",
                        "records_retained_as_distinguishable_candidates",
                        "new_organization_entities",
                        "new_identifiable_entities_admitted",
                    }
                    and isinstance(v, int)
                ),
                None,
            )
            batch_rows.append(
                {
                    "batch": batch_dir.name,
                    "checked_on": bm.get("checked_on", bm.get("date", "")),
                    "territory_reported": "; ".join(map(str, territories)),
                    "raw_rows_or_records_reported": raw_count,
                    "new_entities_reported_by_agent": reported_new,
                    "metric_keys": ";".join(bm.keys()),
                }
            )
            for log_path in batch_dir.glob("*log*.csv"):
                try:
                    with log_path.open(encoding="utf-8-sig", newline="") as handle:
                        for item in csv.DictReader(handle):
                            territory = next(
                                (
                                    item.get(k)
                                    for k in ("municipality", "territory", "area", "scope")
                                    if item.get(k)
                                ),
                                "",
                            )
                            parts = {norm(p.strip()) for p in re.split(r"[,;/|]", territory)}
                            searched_municipalities.update(parts & municipality_names)
                            searched_neighborhoods.update(parts & neighborhood_names)
                except (OSError, csv.Error, UnicodeError):
                    pass
            access_path = batch_dir / "source_access.json"
            if access_path.exists():
                try:
                    access = json.loads(access_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    access = {}
                flat = json.dumps(access, ensure_ascii=False)
                urls: list[str] = []

                def collect_urls(obj: Any) -> None:
                    if isinstance(obj, dict):
                        for key, value in obj.items():
                            if (
                                key.lower() in {"url", "source_url", "program_url", "website"}
                                and isinstance(value, str)
                                and value.startswith("http")
                            ):
                                urls.append(value)
                            else:
                                collect_urls(value)
                    elif isinstance(obj, list):
                        for value in obj:
                            collect_urls(value)

                collect_urls(access)
                urls = list(dict.fromkeys(urls))
                discovered.append(
                    {
                        "batch": batch_dir.name,
                        "urls": ";".join(urls),
                        "source_access_record": flat[:2000],
                    }
                )
                if any(
                    term in flat.casefold()
                    for term in (
                        "blocked",
                        "restricted",
                        "authorization",
                        "licence",
                        "license",
                        "prohibit",
                        "not permitted",
                        "manual",
                    )
                ):
                    manual.append(
                        {
                            "batch": batch_dir.name,
                            "urls": ";".join(urls),
                            "access_details": flat[:2500],
                            "action": "Review the source terms or request permission before bulk reuse; no restrictions were bypassed.",
                        }
                    )
        for item in municipal_out:
            item["s64_exact_municipality_search_logged"] = int(
                norm(item["municipality"]) in searched_municipalities
            )
        _write_csv(
            out / "municipality_coverage.csv",
            list(municipal_out[0]) if municipal_out else ["municipality"],
            municipal_out,
        )
        for item in neighborhoods:
            item["s64_exact_neighborhood_search_logged"] = int(
                norm(item.get("neighborhood")) in searched_neighborhoods
            )
            key = norm(item.get("neighborhood"))
            item["administrators_with_explicit_neighborhood_office_s64"] = (
                neighborhood_office_counts.get(("administrator", key), 0)
                + neighborhood_office_counts.get(("administrator_individual", key), 0)
            )
            item["rehabilitators_with_explicit_neighborhood_office_s64"] = (
                neighborhood_office_counts.get(("rehabilitator", key), 0)
            )
        _write_csv(
            out / "madrid_neighborhood_coverage.csv",
            list(neighborhoods[0])
            + [
                "s64_exact_neighborhood_search_logged",
                "administrators_with_explicit_neighborhood_office_s64",
                "rehabilitators_with_explicit_neighborhood_office_s64",
            ]
            if neighborhoods
            else ["neighborhood", "s64_exact_neighborhood_search_logged"],
            neighborhoods,
        )
        _write_csv(
            out / "agent_batch_log.csv",
            list(batch_rows[0]) if batch_rows else ["batch"],
            batch_rows,
        )
        _write_csv(
            out / "source_discovery_register.csv",
            list(discovered[0]) if discovered else ["batch", "urls", "source_access_record"],
            discovered,
        )
        _write_csv(
            out / "manual_source_backlog.csv",
            list(manual[0]) if manual else ["batch", "urls", "access_details", "action"],
            manual,
        )
        high_volume_access_leads = [
            {
                "source": "PresidenteDeLaComunidad — directorio provincial",
                "url": "https://www.presidentedelacomunidad.es/administradores-fincas/madrid",
                "responsible": "Presidente de la Comunidad (private directory/operator)",
                "declared_scope": "3,432 directory entries in 98 municipalities; provider also claims 2,656 entries with verified colegiation number. These are source claims, not unique firms verified by S64.",
                "fields_observed": "Municipality pages, individual profile links, and a lead-request form; public page states a user's request is passed to up to three providers. No structured export/API or bulk-reuse permission confirmed.",
                "restriction": "Do not bulk extract based only on public visibility; confirm terms and permission for internal commercial use.",
                "user_action": "Manually review terms and ask the operator for an authorized export/sample and internal-use license, if desired.",
            },
            {
                "source": "MaxiServicios — directory of administrators",
                "url": "https://maxiservicios.es/administradores-de-fincas/comunidad-de-madrid",
                "responsible": "MaxiServicios (private directory/operator)",
                "declared_scope": "960 services listed across the region, spread over 48 result pages; directory calls them services, not necessarily unique firms.",
                "fields_observed": "Names, some addresses and municipality, category snippets, ratings; overview masks phone digits and ranks paid listings first. No structured export/API or reuse license confirmed.",
                "restriction": "No bulk extraction or contact reuse undertaken; displayed listing terms and licensing need confirmation.",
                "user_action": "Review terms and seek written permission/authorized CSV export before importing records.",
            },
            {
                "source": "ADMIFIN 2026 directory",
                "url": "https://www.admifin.es/guia_2026/ADMIFIN_2026_completo.pdf",
                "responsible": "ADMIFIN directory publisher",
                "declared_scope": "Sector guide for companies and professional services; exact Madrid administrator record count not established in this audit.",
                "fields_observed": "PDF guide appears to include directory/index content; exact fields and Madrid coverage require manual review.",
                "restriction": "Bulk reuse rights, extraction terms and exact administrator section scope not confirmed.",
                "user_action": "Review the PDF's legal notice and contents, then obtain explicit reuse guidance or authorized structured export before bulk incorporation.",
            },
            {
                "source": "Getafe digital business directory",
                "url": "https://comercio.getafeiniciativas.es/",
                "responsible": "Getafe Iniciativas (GISA), with ACOEG and municipal collaboration",
                "declared_scope": "A 2021 launch article described nearly 1,300 businesses and shops; this is a historical directory claim, not an administrator count or current unique-entity total.",
                "fields_observed": "Web directory; no structured export or API confirmed in this review.",
                "restriction": "No bulk-reuse terms confirmed; no scraping undertaken.",
                "user_action": "Review its terms and request an authorized export/internal-use permission from the publisher if the directory remains maintained.",
            },
            {
                "source": "Alcobendas open business directory",
                "url": "https://datos.gob.es/es/catalogo/l01280066-directorio-de-empresas",
                "responsible": "Ayuntamiento de Alcobendas",
                "declared_scope": "Catalog metadata lists CSV, JSON and XLSX resources, with an update date in 2022; file size is not a record count.",
                "fields_observed": "Business directory resources are listed, but contents were not obtained in this wave.",
                "restriction": "The catalog-linked CSV route returned HTTP 403. No alternative endpoint or access restriction was bypassed; metadata reports ODC-By attribution.",
                "user_action": "Open the catalog/resource manually or request a functioning authorized download from the publisher, preserving attribution and any additional conditions.",
            },
        ]
        for lead in high_volume_access_leads:
            manual.append(
                {
                    "batch": lead["source"],
                    "urls": lead["url"],
                    "access_details": json.dumps(lead, ensure_ascii=False),
                    "action": lead["user_action"],
                }
            )
        _write_csv(
            out / "manual_source_backlog.csv",
            list(manual[0]) if manual else ["batch", "urls", "access_details", "action"],
            manual,
        )
        (out / "source_access_register.json").write_text(
            json.dumps(
                {
                    "checked_on": date.today().isoformat(),
                    "sources": discovered,
                    "manual_or_restricted_review": manual,
                    "high_volume_access_leads": high_volume_access_leads,
                    "method_note": "This register records agent-supplied source access notes; public visibility is not treated as bulk-reuse permission.",
                },
                ensure_ascii=False,
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        queue = sorted(
            municipal_out,
            key=lambda x: (
                int(x["administrators_with_office_s64"] or 0),
                int(x["s64_exact_municipality_search_logged"]),
                x["municipality"],
            ),
        )
        _write_csv(
            out / "next_acquisition_queue.csv",
            [
                "priority_rank",
                "municipality_code",
                "municipality",
                "admin_office_entities",
                "exact_search_logged_s64",
                "recommendation",
            ],
            [
                {
                    "priority_rank": i + 1,
                    "municipality_code": r["municipality_code"],
                    "municipality": r["municipality"],
                    "admin_office_entities": r["administrators_with_office_s64"],
                    "exact_search_logged_s64": r["s64_exact_municipality_search_logged"],
                    "recommendation": "Investigate with municipal or first-party sources; low office count is not evidence that no providers exist.",
                }
                for i, r in enumerate(queue)
            ],
        )
        metrics["territory"]["municipalities_with_exact_scope_search_logged_s64"] = len(
            searched_municipalities
        )
        metrics["territory"]["neighborhoods_with_exact_scope_search_logged_s64"] = len(
            searched_neighborhoods
        )
        old_exact = {
            norm(x.get("neighborhood"))
            for x in neighborhoods
            if x.get("s63_dedicated_neighborhood_search")
            == "exact_neighborhood_in_search_log_non_exhaustive"
        }
        metrics["territory"]["cumulative_neighborhoods_with_exact_targeted_search_s63_s64"] = len(
            old_exact | searched_neighborhoods
        )
        metrics["territory"]["neighborhoods_with_explicit_office_geography_s64"] = sum(
            bool(
                x["administrators_with_explicit_neighborhood_office_s64"]
                or x["rehabilitators_with_explicit_neighborhood_office_s64"]
            )
            for x in neighborhoods
        )
        (out / "before_after_metrics.json").write_text(
            json.dumps(metrics, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        return metrics
    finally:
        prev.close()
        cur.close()


if __name__ == "__main__":
    build_session64_reports(
        "data/private/session_63/master_session63.sqlite",
        "data/private/session_64/master_session64.sqlite",
        "reports/session_63/municipality_coverage.csv",
        "reports/session_63/madrid_neighborhood_coverage.csv",
        "reports/session_64",
    )
