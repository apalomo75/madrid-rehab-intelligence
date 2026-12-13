"""Contracts for the remaining archive records. No canonical identity promotion."""

import re
from pathlib import PurePosixPath

from madrid_rehab.session70_models import model

SQL = {
    "secciones_resumen": ("housing_aggregate", "census section summary", "aggregate"),
    "revisar_primero": ("review_queue", "documentary lead for review", "candidate"),
    "cobertura": ("source_control", "documented territorial sweep coverage", "aggregate"),
    "control_solapes": ("source_control", "reported comparison and overlap", "aggregate"),
    "cobertura_barrios": ("source_control", "documented neighbourhood sweep coverage", "aggregate"),
    "cee_ultimo_para_cruce": (
        "energy_certificate",
        "latest observed certificate view",
        "alternative",
    ),
    "cee_incrementales": ("energy_certificate", "documented certificate occurrence", "observation"),
    "observaciones": ("documentary_sweep", "documentary sweep record", "observation"),
    "observaciones_nuevas": ("documentary_sweep", "documentary sweep record", "observation"),
    "enlaces_portal_seccion": (
        "territorial_review",
        "reported portal-section crosswalk",
        "candidate",
    ),
    "enlaces_rc14_bu_cee": (
        "territorial_review",
        "reported portal, parcel and energy crosswalk",
        "candidate",
    ),
    "enlaces_cee_previos": (
        "energy_location",
        "reported certificate and parcel crosswalk",
        "candidate",
    ),
    "contexto_supramunicipal": (
        "programme_location",
        "administrative territorial context",
        "observation",
    ),
    "parque_catastral": ("housing_stock", "parcel housing stock", "observation"),
    "portales_catastrales": ("portal_reference", "cadastral address identifier", "observation"),
    "portales_cadma": ("portal_reference", "published CADMA address identifier", "observation"),
    "portales_territorio": (
        "territorial_review",
        "reported territorial attributes of portal",
        "candidate",
    ),
    "secciones_censales": ("municipality_reference", "census section reference", "observation"),
    "barrios_getafe": ("municipality_reference", "neighbourhood reference", "observation"),
    "senales_por_area": ("housing_aggregate", "documentary observations by area", "aggregate"),
}

# More specific rules precede broad documentary scopes. These rules apply only to
# the pinned archive's reviewed pending inventory, never to arbitrary incoming ZIPs.
RULES = (
    (
        r"apiru|huellas|^barrios_.*geojson",
        "housing_geometry",
        "published area or reference feature",
        "candidate",
    ),
    (
        r"fixtures|ejemplos_de_enrutado",
        "workflow_example",
        "provider validation example",
        "alternative",
    ),
    (r"arquitectura_compartida", "source_register_note", "documented workflow rule", "observation"),
    (
        r"manifiesto|^fuentes|_fuentes_|bitacora|cafmadrid_fuentes",
        "source_register_note",
        "source, review or stated conditions",
        "observation",
    ),
    (
        r"auditoria|cobertura|recuento|resumen|agregado|^control|_control_|oferta_en_municipio",
        "source_control",
        "reported coverage, aggregate or reconciliation control",
        "aggregate",
    ),
    (
        r"pares_candidato|comparables|alturas_mixtas|manzanas",
        "building_comparison",
        "parcel comparison for review",
        "candidate",
    ),
    (
        r"alias|no_promovidos|altas_probables|administradores_candidatos|_candidatos_actualizados|rehabilitadores_candidatos",
        "professional_identity_review",
        "professional identity or matching candidate",
        "candidate",
    ),
    (
        r"sin_vinculo|roles|casos_nombrados|actores_vecinales|especialidades|_reconfirmados",
        "professional_link",
        "reported professional role, capability or candidate",
        "candidate",
    ),
    (
        r"oficinas|institucional|contactos_administracion|rutas_urbanizaciones|rutas_tecnicas|vista_rutas|rutas_y_contactos",
        "institutional_contact",
        "reported referral channel or service location",
        "observation",
    ),
    (
        r"contacto|profesional|rehabilitador|administrador|^prof\.csv",
        "professional_evidence",
        "historical professional detail, role or channel",
        "observation",
    ),
    (r"cee_pisos", "energy_aggregate", "energy certificate sample by territory", "aggregate"),
    (
        r"cee_bloque|^ceee_metadata",
        "energy_certificate",
        "source certificate detail or catalogue metadata",
        "observation",
    ),
    (
        r"cola|revisar_primero|pistas|prioridades|oportunidades|lista_previa|mejoras_lote|cotejos_sin_puntos",
        "review_queue",
        "documentary reference requiring review",
        "candidate",
    ),
    (
        r"cruce|direcciones_para_cotejar|portales_rc14|delimitacion_8",
        "territorial_review",
        "reported spatial or documentary association",
        "candidate",
    ),
    (r"unidades_catastrales", "housing_stock", "sample cadastral unit", "alternative"),
    (
        r"fichas_portal|anclas|referencias_en_casos",
        "building_evidence",
        "documentary observations by location",
        "alternative",
    ),
    (
        r"padron|estado_tecnico",
        "inspection_obligation",
        "published inspection schedule or status reference",
        "observation",
    ),
    (
        r"cronologia|trazabilidad_documentos|historial_portales",
        "event_index",
        "source chronology or publication locator",
        "alternative",
    ),
    (
        r"complementos_por_conjunto|calendario|plazos|anualidades|contexto|ambitos|programas|planificacion|^planes|^06_regeneracion|^29_torrejon",
        "programme_schedule",
        "territorial programme or publication context",
        "observation",
    ),
    (r"contratos", "contract_evidence", "historical contract observation", "observation"),
    (
        r"bdns|concesion|ayuda|coste_protegible|acta_octubre",
        "grant_document",
        "grant or accounting evidence with source status",
        "observation",
    ),
    (
        r"licencias|actuacion|actos_municipales|obra|tramos_via_publica",
        "urban_act",
        "published administrative act or reported works stage",
        "observation",
    ),
    (
        r"^0[79]_evidencias_|^04_valle_norte",
        "documentary_sweep",
        "territorial documentary sweep observation",
        "observation",
    ),
)

KEY_FIELDS = (
    "id_observacion",
    "clave_observacion",
    "id_certificado",
    "codigo_registro",
    "id_evidencia",
    "id_concesion_bdns",
    "id_estadistico",
    "id_concesion_bd_nacional",
    "id_prioritario",
    "id_documento",
    "id_publicacion",
    "id_entidad",
    "id_staging",
    "id_contacto",
    "contacto_id",
    "id_apiru",
    "id_unidad",
    "id_portal",
    "programa",
    "expediente",
    "zona_id",
    "id_zona",
    "codigo_ine",
    "ine",
    "ndp",
    "rc14",
    "codigo_barrio",
    "seccion_censal",
    "codigo_distrito",
    "referencia",
    "id",
)


def contract(path, dataset, columns):
    if dataset:
        spec = SQL.get(dataset)
    else:
        name = PurePosixPath(path).name.casefold()
        spec = next((rule[1:] for rule in RULES if re.search(rule[0], name)), None)
    if not spec:
        return None
    keys = " ".join(field for field in KEY_FIELDS if field in columns)
    return model(*spec[:2], keys, spec[2])
