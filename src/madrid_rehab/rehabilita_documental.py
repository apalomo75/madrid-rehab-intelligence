"""Cotejo local de concesiones S40 con filas revisadas de anexos definitivos BOAM."""

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path

import pyarrow.parquet as pq

from madrid_rehab import address_search as postal, plan_rehabilita_store
from madrid_rehab.bdns import normalize_nif
from madrid_rehab.ingest import digest
from madrid_rehab.plan_rehabilita import numeric
from madrid_rehab.territorial_pilot import PLAN, SEARCH, Grant, save

ROOT = Path("data/processed/territorial_s41")
S40 = Path("data/processed/territorial_pilot/s40_final_01")
MADRID = "28079"
PILOT = "566922"
EDITIONS = {PILOT: "REHABILITA 2021", "634401": "REHABILITA 2022"}
# Disposiciones definitivas revisadas, unidad documental y edición de la resolución.
BULLETINS = {"9427": ("2183", PILOT), "9514": ("3356", PILOT), "9515": ("3377", "634401")}
CASE = r"[0-9]{3}/[0-9]{4}/[0-9]{5}"
NIF = r"[A-Z][0-9]{7}[0-9A-J]"
BENEFICIARY = r"COM\.\s*PROP\."
EURO = r"([0-9]{1,3}(?:\.[0-9]{3})*|[0-9]+),([0-9]{2})"


@dataclass(frozen=True)
class AnnexRow:
    convocatoria: str
    expediente: str
    direccion: str
    nif: str
    tipo_beneficiario: str
    importe: int
    fecha_decreto: str
    boam: str
    anuncio: str
    fuente: str
    localizador: str


def read_annexes(records):
    """Normaliza extractos selectivos con números de línea del visor documental."""
    result = []
    for bulletin, entry in sorted(records.items()):
        notice, call = BULLETINS[bulletin]
        if not entry["url"].startswith("https://sede.madrid.es/"):
            raise ValueError("Origen de anexo no municipal")
        lines = []
        for line in entry["lines"]:
            match = re.fullmatch(r"(L[0-9]+(?:@P[0-9]+)?):\s*(.*)", line)
            if not match:
                raise ValueError("Línea de anexo sin localizador")
            lines.append(match.groups())
        groups = []
        for locator, line in lines:
            if re.match(rf"\|?\s*{CASE}\b", line):
                groups.append([])
            if not groups:
                raise ValueError("Fila de anexo sin expediente inicial")
            groups[-1].append((locator, line))
        for group in groups:
            row = " ".join(" ".join(line.replace("|", " ").split()) for _, line in group)
            shape = (
                rf"\s*({CASE})\s+(.+?)\s+"
                rf"(?:(?:{BENEFICIARY})\s+({NIF})|({NIF})\s+(?:{BENEFICIARY}))"
                rf"\s+{EURO}\s*€\s+{EURO}\s*€\s+(\d{{2}}/\d{{2}}/\d{{4}})\b"
            )
            match = re.match(shape, row)
            if not match:
                raise ValueError("Formato de fila definitiva no reconocido")
            case, address, nif_before, nif_after, _, _, euros, cents, day = match.groups()
            nif = normalize_nif(nif_before or nif_after)
            if nif is None:
                raise ValueError("NIF documental inválido")
            amount, state = numeric(euros.replace(".", "") + "." + cents, money=True)
            if state != "observed" or amount <= 0:
                raise ValueError("Importe documental inválido")
            result.append(
                AnnexRow(
                    call,
                    case,
                    address,
                    nif,
                    "comunidad_propietarios",
                    amount,
                    datetime.strptime(day, "%d/%m/%Y").date().isoformat(),
                    bulletin,
                    notice,
                    entry["url"],
                    ",".join(locator for locator, _ in group),
                )
            )
    return result


def postal_keys(address):
    # El anexo puede separar explícitamente el portal al final de la literal.
    return postal.parse_query(re.sub(r"\s+PORTAL\s+([A-Z])$", r" \1", address, flags=re.I))


def geography(row, case, locations, search):
    street, number, complement = postal_keys(row.direccion)
    other, other_number, other_complement = postal.parse_query(case["original_address"])
    result = {
        "precision": "direccion_actuacion",
        "municipio": MADRID,
        "direccion_boam": row.direccion,
        "direccion_s23": case["original_address"],
        "indice_postal": "sin_concordancia_exacta",
    }
    if not number or (number, complement) != (other_number, other_complement):
        return result
    # Cuando el anexo omite clase de vía, contrastar la clase que consta en el mismo
    # expediente del Geoportal. El índice debe devolver la versión exacta usada por S23.
    other_kind, _, other_name = other.partition(" ")
    query = other if other_name == street else street
    found, total = search(MADRID, query, number, complement)
    if not found or not total or total != len(found):
        return result
    explicit_portal = re.search(r"\s+PORTAL\s+[A-Z]$", row.direccion, re.I)
    if any(
        (r["number_key"], r["complement_key"]) != (number, complement)
        or postal.normalize(r["kind"]) != other_kind
        or (explicit_portal and postal.normalize(r["access_type"]) != "PORTAL")
        for r in found
    ):
        return result
    if len(locations) != 1:
        return result
    loc = locations[0]
    if (
        loc["matching_method"] != "exact_official_alias_number_qualifier"
        or {r["id"] for r in found} != set(json.loads(loc["postal_version_ids"]))
        or {r["access_id"] for r in found} != set(json.loads(loc["access_ids"]))
    ):
        return result
    result.update(
        indice_postal="versiones_s23_concordantes",
        via=query,
        numero=number,
        calificador=complement,
        versiones_postales=sorted(r["id"] for r in found),
        accesos=sorted({r["access_id"] for r in found}),
    )
    ref = loc["parcel_ref14"]
    if (
        loc["link_class"] == "A"
        and bool(ref)
        and len(result["accesos"]) == 1
        and all(r["status"] == "confirmed" and json.loads(r["refs"]) == [ref] for r in found)
    ):
        result.update(precision="parcela_confirmada", referencia_catastral=ref)
    return result


def reconcile(grants, annexes, cases, locations, search):
    by_case = defaultdict(list)
    by_amount = defaultdict(list)
    by_location = defaultdict(list)
    by_beneficiary = defaultdict(list)
    for case in cases:
        by_case[case["case_id"]].append(case)
        if case["SUB_AYTO_R_state"] == "observed":
            by_amount[case["call"], case["SUB_AYTO_R_cents"]].append(case["case_id"])
    for loc in locations:
        by_location[loc["case_id"]].append(loc)
    for row in annexes:
        by_beneficiary[row.convocatoria, row.nif].append(row)

    outcomes = []
    claims = Counter()
    for g in grants:
        pool = by_beneficiary[g.id_convocatoria, g.nif_beneficiario]
        edition = EDITIONS.get(g.id_convocatoria)
        candidates = [
            row
            for row in pool
            if row.importe == g.importe or row.fecha_decreto == g.fecha_concesion
        ]
        exact = []
        for row in candidates:
            local = by_case[row.expediente]
            if (
                row.importe == g.importe
                and row.fecha_decreto == g.fecha_concesion
                and len(local) == 1
                and local[0]["identity_usable"]
                and local[0]["call"] == edition
            ):
                exact.append(row)
        case_ids = {r.expediente for r in exact}
        claims.update({r.expediente for r in candidates})
        compatible = {(r.importe, r.fecha_decreto, postal_keys(r.direccion)) for r in candidates}
        if (
            len(case_ids) == 1
            and {r.expediente for r in candidates} == case_ids
            and len(compatible) == 1
        ):
            key = next(iter(case_ids))
        else:
            key = None
        outcomes.append((g, edition, candidates, exact, key))

    results = []
    for g, edition, candidates, exact, key in outcomes:
        exploratory = sorted(by_amount[edition, g.importe])
        row = {
            "bdns": asdict(g),
            "en_cohorte_2021": g.id_convocatoria == PILOT,
            "evidencia_anexos": [asdict(c) for c in candidates],
            "candidatos_s40_edicion_importe": exploratory,
            "expedientes_anexo_s23": [
                {
                    "expediente": c.expediente,
                    "fuente": "Plan Rehabilita S23 / SUB_TOTAL_XY",
                    "importe_revisado_centimos": local["SUB_AYTO_R_cents"],
                    "convocatoria_s23": local["call"],
                    "sha256_registro": local["source_record_sha256"],
                    "identidad_s23_utilizable": local["identity_usable"],
                }
                for c in sorted(
                    {x.expediente: x for x in candidates}.values(), key=lambda x: x.expediente
                )
                for local in by_case[c.expediente]
            ],
            "calidad_documental": "D",
            "motivo": "sin_evidencia_comparable" if edition else "fuera_de_las_ediciones_cotejadas",
            "duplicado_bdns_plan_confirmado": False,
            "geografia": {
                "precision": "ambito_convocatoria" if g.ambito_territorial else "sin_localizacion",
                "fuente": g.fuente_vinculo if g.ambito_territorial else "",
            },
        }
        if key and claims[key] == 1 and len({postal_keys(doc.direccion) for doc in exact}) == 1:
            case = by_case[key][0]
            row.update(
                calidad_documental="A",
                motivo="convocatoria_nif_importe_fecha_exactos_y_expediente_s23_univoco",
                expediente_confirmado=key,
                duplicado_bdns_plan_confirmado=True,
                geografia=geography(exact[0], case, by_location[key], search),
            )
        elif candidates:
            row.update(
                calidad_documental="B",
                motivo=(
                    "fecha_decreto_y_fecha_bdns_discrepan"
                    if all(doc.fecha_decreto != g.fecha_concesion for doc in candidates)
                    else "requiere_verificar_importe_expediente_o_conflicto"
                ),
            )
        elif exploratory:
            row.update(calidad_documental="C", motivo="solo_edicion_importe_revisado")
        results.append(row)
    return results


def summarize(rows):
    levels = Counter(row["calidad_documental"] for row in rows)
    geo = Counter(row["geografia"]["precision"] for row in rows)
    verified = [row for row in rows if row["calidad_documental"] == "A"]
    located = [
        row
        for row in verified
        if row["geografia"]["precision"] in {"direccion_actuacion", "parcela_confirmada"}
    ]
    return {
        "concesiones": len(rows),
        "calidad_documental": {level: levels[level] for level in "ABCD"},
        "precision_geografica": dict(geo),
        "direcciones_actuacion_confirmadas": len(located),
        "parcelas_distintas_confirmadas": len(
            {
                row["geografia"]["referencia_catastral"]
                for row in located
                if row["geografia"]["precision"] == "parcela_confirmada"
            }
        ),
        "importe_localizado_centimos_bdns": sum(row["bdns"]["importe"] for row in located),
        "nominal_total_centimos_bdns": sum(row["bdns"]["importe"] for row in rows),
        "duplicados_bdns_plan_confirmados": sum(r["duplicado_bdns_plan_confirmado"] for r in rows),
        "pendientes": len(rows) - len(verified),
        "pct_verificadas": round(100 * len(verified) / len(rows), 2) if rows else None,
    }


def run(annex_path, run_name, s40=S40, control=None):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", run_name):
        raise ValueError("Nombre de ejecución inválido")
    output = ROOT / run_name
    if output.exists():
        raise ValueError("Usa un nombre de ejecución nuevo")
    source = s40 / "concesiones.json"
    if control and digest(source) != digest(control / "concesiones.json"):
        raise ValueError("El replay S40 diverge del origen")
    grants = [Grant(**r) for r in json.loads(source.read_text())]
    metrics = json.loads((s40 / "metricas.json").read_text())["resultado"]
    if (
        not 1 <= len(grants) <= 20
        or len({r.id_concesion for r in grants}) != len(grants)
        or any(r.fuente != SEARCH for r in grants)
        or len(grants) != metrics["concesiones"]
        or sum(g.importe for g in grants) != metrics["importe_nominal_centimos"]
    ):
        raise ValueError("Concesiones S40 inconsistentes")
    plan_manifest = plan_rehabilita_store.verify(PLAN, plan_rehabilita_store.signature(PLAN))
    annexes = read_annexes(json.loads(annex_path.read_text()))
    cases = pq.read_table(PLAN / "cases.parquet").to_pylist()
    locations = pq.read_table(PLAN / "locations.parquet").to_pylist()
    results = reconcile(grants, annexes, cases, locations, postal.search)
    metrics = {
        "bdns_peticiones": 0,
        "s40_sha256": digest(source),
        "s40_replay_cotejado": control is not None,
        "anexos_extractos_sha256": digest(annex_path),
        "filas_anexo_revisadas": len(annexes),
        "documentos_con_filas_revisadas": len({r.boam for r in annexes}),
        "plan_cases_sha256": plan_manifest["outputs"]["cases.parquet"],
        "plan_locations_sha256": plan_manifest["outputs"]["locations.parquet"],
        "postal_sqlite_sha256": plan_manifest["postal_sha256"],
        "cp_municipal_sha256": plan_manifest["cp_sha256"],
        "cohorte_rehabilita_2021": summarize([r for r in results if r["en_cohorte_2021"]]),
        "total_revisado": summarize(results),
        "pares_s40_edicion_importe": sum(len(r["candidatos_s40_edicion_importe"]) for r in results),
    }
    output.mkdir(mode=0o700, parents=True)
    save(output / "vinculos_privados.json", results)
    save(output / "metricas.json", metrics)
    return metrics


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--anexos", type=Path, required=True)
    parser.add_argument("--run", required=True)
    parser.add_argument("--control-s40", type=Path)
    args = parser.parse_args()
    metrics = run(args.anexos, args.run, control=args.control_s40)
    cohort = metrics["cohorte_rehabilita_2021"]
    print(f"{cohort['concesiones']} concesiones en cohorte, {cohort['calidad_documental']['A']} A")


if __name__ == "__main__":
    main()
