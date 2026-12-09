"""Inventory cited source URLs and record acquisition and access decisions."""

from __future__ import annotations

import argparse
import csv
import json
import re
import sqlite3
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit

from madrid_rehab.session65_cae_sources import REGISTER as CAE
from madrid_rehab.session65_contract_sources import CATALOG
from madrid_rehab.session65_municipal_sources import DATASETS as MUNICIPAL_DATASETS

WEB_URL = re.compile(r'https?://[^\s<>"\';|,\\]+', re.IGNORECASE)
BOE = "https://www.boe.es/datosabiertos/faq/borme.php?lang=es"
ERRP = (
    "https://www.comunidad.madrid/vivienda/"
    "entornos-residenciales-rehabilitacion-programada-errp-programa-1"
)
TORREJON = "https://www.ayto-torrejon.es/subvenciones"
CEE = "https://datos.comunidad.madrid/dataset/registro_certificados_eficiencia_energetica"
GETAFE = "https://www.bocm.es/boletin/CM_Orden_BOCM/2026/11/10/BOCM-20261110-80.PDF"
CADASTRE = "https://www.catastro.hacienda.gob.es/webinspire/"
CADMA = "https://datos.madrid.es/dataset/213605-0-callejero-oficial-madrid"
CAFM = "https://cafmadrid.es/aviso-legal/"
SOL = "https://solucionaf.com/aviso-legal/"
PLACSP = (
    "https://www.hacienda.gob.es/es-es/gobiernoabierto/datos%20abiertos/paginas/"
    "licitaciones_plataforma_contratacion.aspx"
)
ASCENSORES = "https://www.comunidad.madrid/industria/buscador-empresas-instaladoras-mantenedoras"
CENSO = "https://censo.camara.es/index.html"
REA = "https://gestiona.comunidad.madrid/srea_pub/html/web/EmpresaConsultar.icm"
ALCOBENDAS = "https://datos.gob.es/es/catalogo/l01280066-directorio-de-empresas"
BORME_LICENSE = "https://www.boe.es/informacion/aviso_legal/index.php"
MADRID_LICENSE = "https://datos.madrid.es/pages/condiciones-de-uso"
LICENSE_ACTS, DECLARATION_ACTS = [
    f"https://datos.madrid.es/dataset/{slug}" for slug in MUNICIPAL_DATASETS
]

POLICIES = {
    BOE: (
        "BORME",
        "Provincia de Madrid",
        "Actos inscritos y objeto social",
        "API oficial y condiciones BOE; atribución, fecha y transformación",
        "Procesar fechas/días y sección A Madrid; normalizar hoja mercantil y número de acto",
    ),
    CATALOG: (
        "Contratación Madrid",
        "Ayuntamiento de Madrid",
        "Adjudicatarios, expedientes y papeles",
        "CC BY 4.0, atribución y adaptación; solo papeles corporativos",
        "Leer CSV oficiales y conciliar número de registro/expediente y NIF corporativo",
    ),
    TORREJON: (
        "Actos municipales ERRP",
        "Torrejón de Ardoz",
        "Anulación por renuncia y modificaciones de convocatorias",
        "Consulta pública municipal; captura estructurada selectiva con localizador",
        "Conciliar acta, fecha, convocatoria, fase y expediente con anexos municipales",
    ),
    ERRP: (
        "ERRP",
        "Municipios incluidos por la Comunidad de Madrid",
        "Delimitaciones, convocatorias, adendas y listados",
        "Documentación institucional pública; revisar acto y finalidad de cada expediente",
        "Comparar anexos publicados y versiones antes de incorporar expedientes o delimitaciones",
    ),
    CEE: (
        "CEEE",
        "Comunidad de Madrid",
        "Certificados de eficiencia energética",
        "Creative Commons Attribution según ficha de los datos",
        "Descargar cuatro recursos oficiales y contrastar el ID y el ámbito de cada certificado",
    ),
    CADASTRE: (
        "Catastro INSPIRE",
        "Municipal según feed",
        "Objetos BU y direcciones AD",
        "Aplicar términos del producto oficial y atribuir a DGC",
        "Revisar descarga, correspondencia INE y versiones BU/AD antes de ampliar",
    ),
    CADMA: (
        "CADMA",
        "Madrid",
        "Portales, barrios y calles",
        "Verificar licencia y esquema por recurso del portal de datos abiertos",
        "Conciliar ID de portal y barrio, sin inferir comunidad o titularidad",
    ),
    GETAFE: (
        "Padrón ITE",
        "Getafe",
        "Aprobación del padrón 2027",
        "Anuncio BOCM verificable; el anexo nominal se expone temporalmente en tablón",
        "Obtener anexo por canal municipal oficial y guardar la versión y fechas",
    ),
    CAFM: (
        "Colegio profesional",
        "Madrid y Guadalajara",
        "Colegiación individual y memorias",
        "Aviso legal restringe copia/extracción sustancial",
        "Obtener autorización expresa y exportación con campos profesionales mínimos",
    ),
    SOL: (
        "Directorio sectorial",
        "Madrid y cobertura declarada",
        "Empresas proveedoras de comunidades",
        "Aviso legal restringe copia/extracción sustancial",
        "Obtener autorización expresa o verificar individualmente en webs propias",
    ),
    PLACSP: (
        "Contratación nacional",
        "España; filtrar órgano y lugar de ejecución Madrid",
        "Licitaciones, adjudicaciones y entidades jurídicas",
        "Descarga oficial de datos abiertos; comprobar conjunto y período",
        "Conciliar ID PLACSP y expediente, papel, fecha y NIF corporativo",
    ),
    ASCENSORES: (
        "Registro industrial",
        "Comunidad de Madrid",
        "Empresas habilitadas por actividad",
        "Consulta oficial; alcance y uso del extracto masivo pendientes",
        "Obtener conjunto oficialmente reutilizable y versionar la habilitación",
    ),
    CENSO: (
        "Censo cámaras",
        "España",
        "Censo de empresas",
        "No se verificó un conjunto recopilable para esta finalidad",
        "Solicitar acreditación de base jurídica y de condiciones antes de considerar un extracto",
    ),
    REA: (
        "Registro REA",
        "Comunidad de Madrid",
        "Acreditación de empresa por identificador",
        "Consulta individual; exportación masiva sin acreditar",
        "Validar candidatos prioritarios por el mecanismo autorizado, o conseguir exportación autorizada",
    ),
    CAE: (
        "Registro de agentes CAE",
        "España; domicilio publicado en provincia de Madrid",
        "Acreditaciones de sujetos delegados con NIF y código de registro",
        "Aviso legal MITECO; atribución, fecha publicada y no desnaturalización",
        "Repetir al cambiar la fecha del listado; separar acreditación y ejecución de obra",
    ),
    LICENSE_ACTS: (
        "Licencias urbanísticas otorgadas",
        "Madrid",
        "Expediente, órgano, fecha de resolución y portal NDP",
        "CC BY 4.0; expedientes anonimizados; categoría de interesado sin identidad",
        "Comparar cortes mensuales por expediente, NDP y fecha; tipo residencial no prueba rehabilitación",
    ),
    DECLARATION_ACTS: (
        "Declaraciones responsables",
        "Madrid",
        "Expediente, órgano, fecha de alta y portal NDP",
        "CC BY 4.0; expedientes anonimizados; categoría de interesado sin identidad",
        "Comparar cortes mensuales, separar presentación de licencia y ejecución",
    ),
    ALCOBENDAS: (
        "Directorio municipal",
        "Alcobendas",
        "Metadatos de empresas y comercios",
        "El API y el CSV del catálogo oficial devolvieron HTTP 403 a la ejecución S65.",
        "Consultar disponibilidad de recurso oficial alternativo publicado o autorización de descarga",
    ),
}

CHECKS = {
    "boe": (BOE, "consulta y adquisición"),
    "cae": (CAE, "consulta del listado oficial y adquisición"),
    "licencias": (LICENSE_ACTS, "consulta de metadatos CC BY 4.0 y adquisición"),
    "declaraciones": (DECLARATION_ACTS, "consulta de metadatos CC BY 4.0 y adquisición"),
    "alcobendas": (ALCOBENDAS, "ficha oficial consultada; API y CSV retornan HTTP 403"),
    "contratos": (CATALOG, "consulta y adquisición"),
    "errp": (ERRP, "consulta del índice oficial"),
    "cee": (CEE, "consulta del catálogo oficial"),
    "getafe": (GETAFE, "verificación del anuncio oficial; sin anexo nominal"),
    "cafmadrid": (CAFM, "aviso legal consultado"),
    "solucionaf": (SOL, "aviso legal consultado"),
}


def urls(value):
    if not isinstance(value, str):
        return set()
    return {match.rstrip(").]") for match in WEB_URL.findall(value)}


def host(url):
    return urlsplit(url).netloc.casefold().removeprefix("www.")


def s64_urls(path):
    counts = Counter()
    with sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True) as db:
        for (table,) in db.execute("SELECT name FROM sqlite_master WHERE type='table'"):
            for _, column, *_ in db.execute(f'PRAGMA table_info("{table}")'):
                if "url" not in column.casefold():
                    continue
                for (value,) in db.execute(
                    f'SELECT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL'
                ):
                    counts.update(urls(value))
    return counts


def package_urls(path):
    counts = Counter()
    files = defaultdict(set)
    municipalities = defaultdict(set)
    for artifact in sorted(path.rglob("*")):
        relative = artifact.relative_to(path).as_posix()
        if artifact.suffix.lower() in {".csv", ".tsv"}:
            with artifact.open(newline="", encoding="utf-8-sig", errors="replace") as stream:
                sample = stream.read(4096)
                stream.seek(0)
                delimiter = "\t" if artifact.suffix.lower() == ".tsv" else ";"
                try:
                    delimiter = csv.Sniffer().sniff(sample, delimiters=";,\t").delimiter
                except csv.Error:
                    pass
                for row in csv.DictReader(stream, delimiter=delimiter):
                    codes = {
                        value
                        for key, value in row.items()
                        if key
                        and "ine" in key.casefold()
                        and isinstance(value, str)
                        and re.fullmatch(r"28\d{3}", value)
                    }
                    observed = set()
                    for value in row.values():
                        if isinstance(value, list):
                            for extra in value:
                                observed.update(urls(extra))
                        else:
                            observed.update(urls(value))
                    counts.update(observed)
                    for url in observed:
                        files[url].add(relative)
                        municipalities[url].update(codes)
        elif artifact.suffix.lower() in {".txt", ".geojson", ".sql", ".md", ".json"}:
            for url in urls(artifact.read_text(encoding="utf-8-sig", errors="replace")):
                counts[url] += 1
                files[url].add(relative)
    return counts, files, municipalities


def policy_key(url):
    hostname = host(url)
    if hostname == "boe.es" and ("borme" in url.casefold() or "avis_legal" in url):
        return BOE
    if hostname == "miteco.gob.es" and "/cae/agentes" in url:
        return CAE
    if hostname == "datos.madrid.es":
        for slug, key in zip(MUNICIPAL_DATASETS, (LICENSE_ACTS, DECLARATION_ACTS), strict=True):
            if slug in url:
                return key
        for tag, key in (("216876-", CATALOG), ("213605-", CADMA), ("200075-", CADMA)):
            if tag in url:
                return key
    if hostname == "comunidad.madrid":
        if "errp" in url.casefold() and "registro_cert" not in url:
            return ERRP
        if "buscador-empresas-instaladoras" in url:
            return ASCENSORES
    if hostname == "datos.comunidad.madrid" and "eficiencia_energetica" in url:
        return CEE
    if hostname in {"catastro.hacienda.gob.es", "catastro.meh.es"}:
        return CADASTRE
    if hostname == "cafmadrid.es":
        return CAFM
    if hostname == "solucionaf.com":
        return SOL
    if hostname == "gestiona.comunidad.madrid" and "srea" in url:
        return REA
    if hostname == "contrataciondelestado.es":
        return PLACSP
    return url if url in POLICIES else None


def write_csv(path, fields, records):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fields)
        writer.writeheader()
        writer.writerows(records)
    path.chmod(0o600)


def report(staging, base, acquisition, output):
    output.mkdir(parents=True, exist_ok=True)
    cited, files, municipalities = package_urls(staging)
    existing = s64_urls(base)
    documents = {}
    borme_days = Counter()
    borme_dates = []
    for path in (acquisition / "checkpoints").glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        borme_days[data["status"]] += 1
        borme_dates.append(data["date"])
        for document in data["documents"]:
            documents[document["url"]] = sum(
                item["fuente_url"] == document["url"] for item in data["records"]
            )
    contracts = []
    contracts_log = acquisition / "contracts_productivity.json"
    if contracts_log.is_file():
        contracts = json.loads(contracts_log.read_text(encoding="utf-8"))
    cae_log = acquisition / "cae_productivity.json"
    cae = json.loads(cae_log.read_text(encoding="utf-8")) if cae_log.is_file() else {}
    municipal_log = acquisition / "municipal_acts_productivity.json"
    municipal = (
        json.loads(municipal_log.read_text(encoding="utf-8")) if municipal_log.is_file() else {}
    )
    errp_log = acquisition / "errp_productivity.json"
    errp = json.loads(errp_log.read_text(encoding="utf-8")) if errp_log.is_file() else {}
    torrejon_log = acquisition / "torrejon_errp_productivity.json"
    torrejon = (
        json.loads(torrejon_log.read_text(encoding="utf-8")) if torrejon_log.is_file() else {}
    )
    observed = documents | {
        log["source_url"]: log.get("productive_records", 0)
        for log in [*contracts, *municipal.values(), *([cae] if cae else [])]
    }
    if errp:
        observed[ERRP] = errp["normalised_programme_acts"]
        observed.update({document["url"]: 1 for document in errp["documents"].values()})
    if torrejon:
        observed[TORREJON] = torrejon["new_observations"]
        first_act, second_act = torrejon["sources"]
        observed[first_act] = torrejon["annulment_of_previously_recorded_award"]
        observed[second_act] = torrejon["programme_modifications"]
    observed[BOE] = sum(documents.values())
    observed[CATALOG] = sum(log.get("productive_records", 0) for log in contracts)
    if municipal:
        observed[LICENSE_ACTS] = municipal["licencia_residencial"]["productive_records"]
        observed[DECLARATION_ACTS] = municipal["declaracion_responsable_residencial"][
            "productive_records"
        ]
    all_urls = set(cited) | set(POLICIES) | set(observed)
    for url in all_urls:
        if not host(url):
            raise ValueError(f"Invalid source URL: {url}")
    verification = {url: method for url, method in CHECKS.values()}
    fields = [
        "url_original",
        "dominio",
        "categoria",
        "territorio",
        "registros_o_hechos",
        "volumen_potencial",
        "referencias_zip",
        "referencias_url_exacta_s64",
        "observaciones_nueva_captura_preconciliacion",
        "archivos_zip",
        "ine_observados",
        "verificacion_s65",
        "restriccion",
        "metodo_y_siguiente_paso",
        "estado",
    ]
    rows = []
    manual = []
    for url in sorted(all_urls, key=lambda value: (-cited[value], value)):
        key = policy_key(url)
        default = (
            "Fuente documental sin clasificación comprobada",
            "según recurso",
            "Según cita BOTDOT",
            "Reutilización masiva no evaluada para este recurso",
            "Revisar edición/página original y sus condiciones; validar hechos antes de ampliar",
        )
        if host(url) == "bocm.es":
            default = (
                "Boletín oficial autonómico",
                "Comunidad de Madrid",
                "Publicación oficial, estado o expediente según acto",
                "Consultar publicación y condiciones por acto; proteger datos personales",
                "Comprobar el acto y su localizador; separar actos, ayudas, obras y padrones",
            )
        category, territory, facts, restrictions, next_step = POLICIES.get(key, default)
        state = "seleccionado_para_adquisicion"
        if key in {CAFM, SOL, REA, CENSO, ALCOBENDAS, GETAFE, ASCENSORES}:
            state = "requiere_revision_manual_o_autorizacion"
        elif url in observed:
            state = "evaluado_en_captura"
        elif url in verification:
            state = "verificado_catalogo_o_aviso"
        elif url not in POLICIES:
            state = "identificado_por_cita"
        potential = ""
        if url == ERRP and errp:
            potential = f"{errp['indexed_bocm_documents']} documentos índice BOCM; {errp['new_documents_retrieved']} capturados; anejos municipales por medir"
        elif url == BOE:
            potential = (
                f"{sum(borme_days.values())} fechas procesadas; potencial histórico por medir"
            )
        elif url == CATALOG:
            potential = f"{sum(log.get('raw_rows', 0) for log in contracts)} filas revisadas en los recursos procesados"
        elif url == CEE:
            potential = "4 recursos oficiales (histórico, 2024, 2025 y 2026)"
        elif url == CAE and cae:
            potential = f"{cae['cards_with_corporate_registration']} registros nacionales; {cae['cards_with_madrid_address']} domicilios en Madrid"
        elif key in {LICENSE_ACTS, DECLARATION_ACTS} and municipal:
            family = (
                "licencia_residencial"
                if key == LICENSE_ACTS
                else "declaracion_responsable_residencial"
            )
            measurement = municipal[family]
            potential = f"{measurement['rows']} filas; {measurement['community_residential']} actos residenciales con comunidad como categoría"
        elif url == ASCENSORES:
            potential = "204 resultados en la consulta BOTDOT; 201 personas jurídicas según el lote"
        elif url == CATALOG or key == CATALOG:
            potential = next(
                (
                    str(log["raw_rows"])
                    for log in contracts
                    if log["source_url"] == url and "raw_rows" in log
                ),
                "",
            )
        rows.append(
            dict(
                zip(
                    fields,
                    (
                        url,
                        host(url),
                        category,
                        territory,
                        facts,
                        potential,
                        cited[url],
                        existing[url],
                        observed.get(url, ""),
                        " | ".join(sorted(files[url])),
                        " | ".join(sorted(municipalities[url])),
                        verification.get(url, "captura documental" if url in observed else ""),
                        restrictions,
                        next_step,
                        state,
                    ),
                    strict=True,
                )
            )
        )
        if state == "requiere_revision_manual_o_autorizacion" and url in POLICIES:
            manual.append(
                {
                    "fuente": category,
                    "url": url,
                    "bloqueo": restrictions,
                    "pasos_legitimos": next_step,
                    "registros_pendientes": potential,
                }
            )
    write_csv(output / "source_expansion_opportunities.csv", fields, rows)
    write_csv(
        output / "manual_source_backlog.csv",
        ["fuente", "url", "bloqueo", "pasos_legitimos", "registros_pendientes"],
        manual,
    )
    priorities = [
        BOE,
        CATALOG,
        LICENSE_ACTS,
        DECLARATION_ACTS,
        CAE,
        ERRP,
        PLACSP,
        CEE,
        CADASTRE,
        CADMA,
        GETAFE,
        ASCENSORES,
        CAFM,
        SOL,
        ALCOBENDAS,
        REA,
        CENSO,
    ]
    queue = []
    for priority, key in enumerate(priorities, start=1):
        category, territory, facts, restrictions, next_step = POLICIES[key]
        queue.append(
            {
                "prioridad": priority,
                "fuente": category,
                "url": key,
                "territorio": territory,
                "hechos": facts,
                "metodo": next_step,
                "condiciones": restrictions,
            }
        )
    write_csv(
        output / "next_acquisition_queue.csv",
        ["prioridad", "fuente", "url", "territorio", "hechos", "metodo", "condiciones"],
        queue,
    )
    metrics = {
        "cited_urls": len(cited),
        "cited_hosts": len({host(url) for url in cited}),
        "exact_urls_already_in_s64": sum(url in existing for url in cited),
        "exact_cited_urls_absent_from_s64_url_fields": sum(url not in existing for url in cited),
        "productive_source_families": sum(
            observed.get(url, 0) > 0
            for url in (BOE, CATALOG, LICENSE_ACTS, DECLARATION_ACTS, CAE, ERRP, TORREJON)
        ),
        "captured_borme_first_checked": min(borme_dates, default=None),
        "captured_borme_last_checked": max(borme_dates, default=None),
        "captured_borme_dates_by_status": borme_days,
        "captured_borme_docs": len(documents),
        "captured_borme_observations": sum(documents.values()),
        "contract_reports": contracts,
        "municipal_acts": municipal,
        "cae": cae,
        "errp": errp,
        "torrejon_errp": torrejon,
        "manual_source_families": len(manual),
    }
    metrics_path = output / "source_expansion_metrics.json"
    metrics_path.write_text(json.dumps(metrics, ensure_ascii=False, indent=2), encoding="utf-8")
    metrics_path.chmod(0o600)
    print(
        json.dumps(
            {
                key: value
                for key, value in metrics.items()
                if key not in {"contract_reports", "errp"}
            },
            ensure_ascii=False,
        )
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("staging", "base", "acquisition", "output"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    args = parser.parse_args()
    report(args.staging, args.base, args.acquisition, args.output)


if __name__ == "__main__":
    main()
