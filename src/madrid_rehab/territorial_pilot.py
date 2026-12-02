"""Piloto local S40. La evidencia revisada se aporta en JSON privado."""

import argparse
import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, replace
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pyarrow.parquet as pq

from madrid_rehab.bdns import SEARCH, BDNSClient, BDNSError, normalize_nif, utc_now
from madrid_rehab.grants import reference

ROOT = Path("data/processed/territorial_pilot")
PLAN = Path("data/processed/plan_rehabilita/session_23_01")
PRTR = Path("data/processed/grants/session_11_final_03")
LEGAL = "https://www.infosubvenciones.es/bdnstrans/GE/es/avisolegal"


@dataclass(frozen=True)
class Community:
    nif: str
    denominacion: str
    tipo_entidad: str
    fuente_identificacion: str
    fecha_consulta: str
    condiciones_reutilizacion: str
    municipio: str = ""
    codigo_postal: str = ""
    direccion_documentada: str = ""

    @property
    def quality(self):
        if self.tipo_entidad == "otra_entidad" and not self.nif.startswith("H"):
            return "otra_entidad"
        if (
            self.tipo_entidad == "comunidad_propietarios"
            and self.nif.startswith("H")
            and self.denominacion.strip()
            and self.fuente_identificacion.startswith("https://")
            and self.condiciones_reutilizacion.strip()
        ):
            return "comunidad_identificada"
        return "ambigua"


def communities(records):
    groups = defaultdict(set)
    for row in records:
        nif = normalize_nif(row["nif"])
        if nif is None:
            raise ValueError("NIF de entrada inválido")
        try:
            date.fromisoformat(row["fecha_consulta"][:10])
        except (TypeError, ValueError):
            raise ValueError("Fecha de identificación inválida") from None
        groups[nif].add(Community(**{**row, "nif": nif}))
    result = []
    for group in groups.values():
        if len(group) == 1:
            row = next(iter(group))
            result.append({**asdict(row), "calidad_identificacion": row.quality})
        else:
            result.extend(
                {
                    **asdict(replace(row, tipo_entidad="ambiguo")),
                    "calidad_identificacion": "ambigua",
                }
                for row in sorted(group, key=repr)
            )
    return result


@dataclass(frozen=True)
class Grant:
    id_concesion: str
    id_convocatoria: str
    nif_beneficiario: str
    nombre_beneficiario: str
    administracion_concedente: str
    programa: str
    fecha_concesion: str
    importe: int
    estado: str
    fuente: str
    fecha_extraccion: str
    instrumento: str
    codigo_concesion: str
    municipio_actuacion: str = ""
    codigo_postal_actuacion: str = ""
    direccion_actuacion: str = ""
    referencia_catastral: str = ""
    ambito_territorial: str = ""
    calidad_vinculo_geografico: str = "E"
    fuente_vinculo: str = ""
    tipo_evidencia_geografica: str = ""


def normalize_grant(row, nif, captured):
    beneficiary, _, name = (row.get("beneficiario") or "").strip().partition(" ")
    if normalize_nif(beneficiary) != nif or not name.strip():
        raise ValueError("Beneficiario no comprobado")
    key = row.get("id")
    call = str(row.get("numeroConvocatoria") or "")
    if type(key) is not int or key <= 0 or not re.fullmatch(r"[0-9]+", call):
        raise ValueError("Identidad de concesión incompleta")
    raw_date = row.get("fechaConcesion") or ""
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", raw_date):
        raise ValueError("Fecha de concesión inválida")
    date.fromisoformat(raw_date)
    try:
        amount = Decimal(str(row["importe"])) * 100
        if not amount.is_finite() or amount < 0 or amount != amount.to_integral_value():
            raise ValueError("Importe inválido")
    except (KeyError, InvalidOperation):
        raise ValueError("Importe inválido") from None
    return Grant(
        id_concesion=str(key),
        id_convocatoria=call,
        nif_beneficiario=nif,
        nombre_beneficiario=name.strip(),
        administracion_concedente=" / ".join(
            row[k] for k in ("nivel1", "nivel2", "nivel3") if row.get(k)
        ),
        programa=(row.get("convocatoria") or "").strip(),
        fecha_concesion=raw_date,
        importe=int(amount),
        estado="concedida_en_snpsap",
        fuente=SEARCH,
        fecha_extraccion=captured,
        instrumento=row.get("instrumento") or "",
        codigo_concesion=str(row.get("codConcesion") or ""),
    )


def link_geography(grant, evidence):
    """Solo admite evidencia revisada sobre la actuación de esta concesión."""
    if not evidence or evidence.get("ambito") not in {"actuacion", "convocatoria"}:
        return grant
    if evidence.get("id_concesion") != grant.id_concesion:
        return grant
    source = evidence.get("fuente", "")
    if not source.startswith("https://"):
        return grant
    if evidence["ambito"] == "convocatoria":
        territory = evidence.get("ambito_territorial", "").strip()
        if not territory or evidence.get("id_convocatoria") != grant.id_convocatoria:
            return grant
        return replace(
            grant,
            ambito_territorial=territory,
            calidad_vinculo_geografico="D",
            fuente_vinculo=source,
            tipo_evidencia_geografica="ambito_convocatoria",
        )
    parcel = reference(evidence.get("referencia_catastral"))
    if evidence.get("parcela_confirmada") is not True:
        parcel = None
    address = evidence.get("direccion_actuacion", "").strip()
    postcode = evidence.get("codigo_postal_actuacion", "").strip()
    if not re.fullmatch(r"(?:0[1-9]|[1-4][0-9]|5[0-2])[0-9]{3}", postcode):
        postcode = ""
    municipality = evidence.get("municipio_actuacion", "").strip()
    territory = evidence.get("ambito_territorial", "").strip()
    level = next(
        (
            letter
            for letter, value in zip("ABCD", (parcel, address, postcode, municipality or territory))
            if value
        ),
        "E",
    )
    return replace(
        grant,
        municipio_actuacion=municipality,
        codigo_postal_actuacion=postcode,
        direccion_actuacion=address,
        referencia_catastral=parcel or "",
        ambito_territorial=territory,
        calidad_vinculo_geografico=level,
        fuente_vinculo=source if level != "E" else "",
        tipo_evidencia_geografica="actuacion" if level != "E" else "",
    )


def summarize(grants):
    def groups(key):
        return dict(Counter(key(grant) for grant in grants))

    return {
        "concesiones": len(grants),
        "importe_nominal_centimos": sum(g.importe for g in grants) if grants else None,
        "por_anio": groups(lambda g: g.fecha_concesion[:4]),
        "por_convocatoria": groups(lambda g: g.id_convocatoria),
        "por_programa": groups(lambda g: g.programa),
        "por_instrumento": groups(lambda g: g.instrumento),
        "por_precision": groups(lambda g: g.calidad_vinculo_geografico),
        "por_tipo_evidencia": groups(lambda g: g.tipo_evidencia_geografica or "sin_acreditar"),
        "ubicacion_actuacion_verificable_pct": (
            round(
                100 * sum(g.tipo_evidencia_geografica == "actuacion" for g in grants) / len(grants),
                2,
            )
            if grants
            else None
        ),
        "por_ambito": groups(
            lambda g: g.municipio_actuacion or g.ambito_territorial or "sin_acreditar"
        ),
        "ubicacion_o_ambito_verificable_pct": (
            round(100 * sum(g.calidad_vinculo_geografico != "E" for g in grants) / len(grants), 2)
            if grants
            else None
        ),
    }


def existing_audit(grants, plan=PLAN, prtr=PRTR):
    """Compara sin fusionar. Expedientes locales carecen de identificadores BDNS."""
    plan_cases = pq.read_table(
        plan / "cases.parquet", columns=["call", "SUB_AYTO_R_cents", "SUB_AYTO_R_state"]
    ).to_pylist()
    plan_links = pq.read_table(plan / "locations.parquet", columns=["link_class"])
    prtr_cases = pq.read_table(
        prtr / "grants.parquet", columns=["fecha_concesion", "importe_centimos"]
    ).to_pylist()
    plan_amounts = Counter(
        (row["call"], row["SUB_AYTO_R_cents"])
        for row in plan_cases
        if row["SUB_AYTO_R_state"] == "observed"
    )
    prtr_amounts = Counter(
        (str(row["fecha_concesion"]), row["importe_centimos"]) for row in prtr_cases
    )
    plan_pairs = 0
    prtr_pairs = 0
    for grant in grants:
        edition = re.search(r"\brehabilita(?:\s+madrid)?\s+(20[0-9]{2})\b", grant.programa, re.I)
        if edition and grant.administracion_concedente.upper().startswith(
            ("LOCAL / MADRID / ", "LOCAL / AYUNTAMIENTO DE MADRID / ")
        ):
            plan_pairs += plan_amounts[f"REHABILITA {edition[1]}", grant.importe]
        prtr_pairs += prtr_amounts[grant.fecha_concesion, grant.importe]
    return {
        "plan_expedientes": len(plan_cases),
        "plan_por_convocatoria": dict(Counter(row["call"] for row in plan_cases)),
        "plan_vinculos_s23": dict(Counter(plan_links.column(0).to_pylist())),
        "prtr_expedientes": len(prtr_cases),
        "plan_pares_candidatos_edicion_importe": plan_pairs,
        "prtr_pares_candidatos_fecha_importe": prtr_pairs,
        "duplicados_entre_fuentes_confirmados": 0,
        "estado_reconciliacion": "sin_clave_compartida",
    }


def capture(client, seeds, captured):
    grants = {}
    conflicts = set()
    queries = Counter()
    issues = Counter()
    for seed in seeds:
        if seed["calidad_identificacion"] != "comunidad_identificada":
            continue
        nif = seed["nif"]
        batch = []
        try:
            for page in client.by_nif(nif):
                batch.extend(page)
        except BDNSError as exc:
            queries[str(exc)] += 1
            if str(exc) in {"http_403", "http_429", "http_503"}:
                break
            continue
        queries["completadas"] += 1
        queries["sin_resultados"] += not batch
        for row in batch:
            try:
                grant = normalize_grant(row, nif, captured)
            except (ValueError, TypeError, AttributeError):
                issues["fila_no_utilizable"] += 1
                continue
            key = grant.id_concesion
            if key in grants:
                issues["id_repetido"] += 1
                if grants[key] != grant:
                    conflicts.add(key)
            else:
                grants[key] = grant
    issues["ids_en_conflicto"] = len(conflicts)
    return [g for k, g in grants.items() if k not in conflicts], dict(queries), dict(issues)


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, required=True, help="JSON local revisado")
    parser.add_argument("--run", required=True, help="Nombre de salida nuevo")
    parser.add_argument("--replay", type=Path, help="Reutiliza concesiones normalizadas sin red")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", args.run):
        parser.error("Nombre de ejecución inválido")
    output = ROOT / args.run
    if output.exists():
        parser.error("Usa un nombre de ejecución nuevo")
    document = json.loads(args.input.read_text())
    seeds = communities(document["comunidades"])
    count = sum(seed["calidad_identificacion"] == "comunidad_identificada" for seed in seeds)
    if not 1 <= count <= 5:
        parser.error("Se requieren entre una y cinco comunidades documentadas")
    evidence = {row["id_concesion"]: row for row in document.get("actuaciones", [])}
    scopes = {row["id_convocatoria"]: row for row in document.get("ambitos_convocatoria", [])}
    if len(scopes) != len(document.get("ambitos_convocatoria", [])):
        parser.error("Ámbito de convocatoria duplicado")
    if len(evidence) != len(document.get("actuaciones", [])):
        parser.error("Evidencia geográfica duplicada")
    captured = utc_now()
    client = BDNSClient()
    if args.replay:
        previous = json.loads((args.replay / "metricas.json").read_text())
        queries, issues = previous["consultas"], previous["incidencias"]
        grants = [
            Grant(**row) for row in json.loads((args.replay / "bdns_normalizado.json").read_text())
        ]
        previous_seeds = json.loads((args.replay / "comunidades.json").read_text())
        confirmed = {
            s["nif"] for s in seeds if s["calidad_identificacion"] == "comunidad_identificada"
        }
        previous_confirmed = {
            s["nif"]
            for s in previous_seeds
            if s["calidad_identificacion"] == "comunidad_identificada"
        }
        if confirmed != previous_confirmed or {g.nif_beneficiario for g in grants} - confirmed:
            parser.error("El replay contiene beneficiarios ajenos a la entrada")
    else:
        grants, queries, issues = capture(client, seeds, captured)
    linked = []
    for grant in grants:
        enriched = link_geography(grant, evidence.get(grant.id_concesion))
        scope = scopes.get(grant.id_convocatoria)
        if scope and enriched.calidad_vinculo_geografico == "E":
            enriched = link_geography(
                grant, {**scope, "ambito": "convocatoria", "id_concesion": grant.id_concesion}
            )
        linked.append(enriched)
    comparison = existing_audit(linked)
    output.mkdir(mode=0o700, parents=True)
    save(output / "comunidades.json", seeds)
    save(output / "bdns_normalizado.json", [asdict(g) for g in grants])
    save(output / "concesiones.json", [asdict(g) for g in linked])
    metrics = {
        "fecha_ejecucion_utc": captured,
        "fuente": SEARCH,
        "condiciones_bdns": LEGAL,
        "comunidades_identificadas": count,
        "nif_consultados": sum(v for k, v in queries.items() if k != "sin_resultados"),
        "consultas": queries,
        "peticiones_http": client.requests,
        "incidencias": issues,
        "resultado": summarize(linked),
        "comparacion_local": comparison,
        "modo": "replay" if args.replay else "captura",
        "fecha_captura_utc": previous.get("fecha_captura_utc", previous["fecha_ejecucion_utc"])
        if args.replay
        else captured,
        "publicacion": "no_evaluada",
    }
    save(output / "metricas.json", metrics)
    print(f"{queries.get('completadas', 0)} consultas completas, {len(linked)} concesiones")
    return 0 if queries.get("completadas") == count else 2


if __name__ == "__main__":
    raise SystemExit(main())
