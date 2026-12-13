"""Stage CODICE Atom observations with explicit place of performance in Madrid."""

import argparse
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from xml.etree import ElementTree
from zipfile import ZipFile

from madrid_rehab.bdns import normalize_nif
from madrid_rehab.session65_contract_sources import fold
from madrid_rehab.session66_municipal import BUILDING, LIFTS, PUBLIC_WORK, stable, write_staging

REGIONAL_FEED = "https://contratos-publicos.comunidad.madrid/feed/licitaciones2"
REGIONAL_TERMS = (
    "Comunidad de Madrid, Portal de la Contratación Pública. Conservar contenido y sentido, "
    "atribución y fecha de actualización. "
    "https://contratos-publicos.comunidad.madrid/perfil-contratante/datos-abiertos"
)

FEED_BASE = "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_643/"
TERMS = (
    "Origen de los datos: Ministerio de Hacienda, PLACSP. Condiciones generales de reutilización: "
    "https://www.hacienda.gob.es/es-ES/Paginas/AvisoLegal.aspx; transformación S66."
)


def tag(name):
    return "{*}" + name


def child_text(node, *parts):
    return (node.findtext("/".join(map(tag, parts))) or "").strip()


def extract_parties(folder):
    for result in folder.findall(tag("TenderResult")):
        for winner in result.findall(tag("WinningParty")):
            name = child_text(winner, "PartyName", "Name")
            for identifier in winner.findall(f"{tag('PartyIdentification')}/{tag('ID')}"):
                if identifier.get("schemeName") != "NIF":
                    continue
                nif = normalize_nif(identifier.text or "")
                if not nif or not name:
                    continue
                yield {
                    "name": name,
                    "nif": nif,
                    "party_role": "adjudicatario",
                    "award_date": child_text(result, "AwardDate"),
                    "codice_result_code": child_text(result, "ResultCode"),
                    "contract_formalization_date": child_text(result, "Contract", "IssueDate"),
                    "contract_number": child_text(result, "Contract", "ID"),
                }


def extract_entry(entry, member, seen):
    folder = entry.find(tag("ContractFolderStatus"))
    if folder is None:
        return None
    project = folder.find(tag("ProcurementProject"))
    if project is None:
        return None
    region = child_text(project, "RealizedLocation", "CountrySubentityCode")
    country = child_text(project, "RealizedLocation", "Address", "Country", "IdentificationCode")
    if region != "ES300" or country not in {"", "ES"}:
        return None
    location = child_text(project, "RealizedLocation", "Address", "CityName")
    subject = child_text(project, "Name") or child_text(entry, "title")
    subject_key = fold(subject)
    lift = bool(LIFTS.search(subject_key))
    if not lift and not (PUBLIC_WORK.search(subject_key) and BUILDING.search(subject_key)):
        return None
    entry_id = child_text(entry, "id")
    case = child_text(folder, "ContractFolderID")
    updated = child_text(entry, "updated")
    status = child_text(folder, "ContractFolderStatusCode")
    if not entry_id or not case or not status or not updated:
        return None
    key = stable("PLACSP", entry_id, updated)
    if key in seen:
        return None
    seen.add(key)
    parties = list(extract_parties(folder))
    primary = parties[0] if parties else {}
    codes = [
        item.text or ""
        for item in project.findall(
            f"{tag('RequiredCommodityClassification')}/{tag('ItemClassificationCode')}"
        )
    ]
    permalink = entry.find(tag("link"))
    authority = child_text(folder, "LocatedContractingParty", "Party", "PartyName", "Name")
    return {
        "kind": "contract",
        "key": key,
        "locator": f"{member}:{entry_id}, actualización {updated}",
        "status": f"placsp_{status.lower()}",
        "municipality": location or "Comunidad de Madrid",
        "date": updated[:10],
        "address": child_text(project, "RealizedLocation", "Address", "AddressLine", "Line"),
        "case_id": case,
        "name": primary.get("name", ""),
        "nif": primary.get("nif", ""),
        "role": "",
        "payload": {
            "party_role": primary.get("party_role", ""),
            "corporate_parties": parties,
            "contracting_organization": authority,
            "official_entry_id": entry_id,
            "official_detail_url": permalink.get("href", "") if permalink is not None else "",
            "published_detail": subject,
            "published_version": updated,
            "published_status": status,
            "public_procurement_cpv": codes,
            "published_region_nuts": region,
            "municipality_evidence": "municipio de ejecución literal" if location else "NUTS ES300",
            "scope": "public_procurement",
        },
    }


def atom_roots(path):
    if path.suffix == ".atom":
        yield path.name, ElementTree.parse(path).getroot()
        return
    with ZipFile(path) as archive:
        for item in archive.infolist():
            if item.filename.endswith(".atom"):
                with archive.open(item) as file:
                    yield item.filename, ElementTree.parse(file).getroot()


def scan_resource(path, seen):
    examined = 0
    updates = []
    records = []
    for member, root in atom_roots(path):
        updated = child_text(root, "updated")
        if updated:
            updates.append(updated)
        for entry in root.findall(tag("entry")):
            examined += 1
            item_record = extract_entry(entry, member, seen)
            if item_record is not None:
                records.append(item_record)
    with path.open("rb") as file:
        digest = hashlib.file_digest(file, "sha256").hexdigest()
    source_id = f"placsp:{path.stem}:{digest}"
    base = FEED_BASE
    if path.suffix == ".atom" and path.stem != "licitacionesPerfilesContratanteCompleto3":
        base = FEED_BASE.replace("contrataciondelsectorpublico.gob.es", "contrataciondelestado.es")
    regional = path.stem == "comunidad_licitaciones2"
    return {
        "id": source_id,
        "url": REGIONAL_FEED if regional else base + path.name,
        "sha256": digest,
        "path": str(path),
        "terms": REGIONAL_TERMS if regional else TERMS,
        "municipality": "Comunidad de Madrid",
        "examined": examined,
        "retrieved_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).isoformat(),
        "published_update_min": min(updates, default=""),
        "published_update_max": max(updates, default=""),
        "family": "contract",
    }, [dict(row, source=source_id) for row in records]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path("data/private/session_66"))
    args = parser.parse_args()
    seen = set()
    sources = []
    records = []
    raw = args.root / "placsp_raw"
    for path in sorted(raw.glob("*.zip")) + sorted(raw.glob("*.atom")):
        source, rows = scan_resource(path, seen)
        sources.append(source)
        records.extend(rows)
    write_staging(args.root / "staging", "placsp", sources, records)


if __name__ == "__main__":
    main()
