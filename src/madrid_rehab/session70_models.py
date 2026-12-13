"""Reviewed semantic contracts for BOTDOT resources. Units are source observations."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Model:
    family: str
    unit: str
    keys: tuple[str, ...]
    state: str = "observation"


def model(family, unit, keys, state="observation"):
    return Model(family, unit, tuple(keys.split()), state)


FILES = {
    "02_RC14_parque_y_alturas_no_censo_ascensores.csv": model(
        "housing_stock", "parcel snapshot of building-part height indicators", "codigo_ine rc14"
    ),
    "01_Parque_residencial_Madrid_RC14.csv": model(
        "housing_stock", "parcel summary of residential stock", "codigo_ine rc14"
    ),
    "04_CEE_pisos_indicio_agregado_por_RC14.csv": model(
        "energy_aggregate",
        "distribution of observed dwelling labels per parcel",
        "codigo_ine rc14",
        "aggregate",
    ),
    "03_CEE_bloque_por_RC14.csv": model(
        "energy_certificate", "block certificate occurrence", "codigo_registro_bloque rc14"
    ),
    "34_CEE_bloques_indicadores_y_cronologia.csv": model(
        "energy_certificate", "block certificate measurements", "codigo_registro rc14"
    ),
    "03_Enlace_evento_portal.csv": model(
        "territorial_link", "event and portal crosswalk", "evento_id portal_id", "alternative"
    ),
    "04_Trazabilidad_geocodificada.csv": model(
        "territorial_link",
        "source-reported event to portal association",
        "evento_id portal_id",
        "candidate",
    ),
    "08_CEE_colectivo_referencia_espacial.csv": model(
        "energy_location",
        "cartographic reference for collective certificates",
        "edificio_referencia_id codigo_ine rc14",
        "candidate",
    ),
    "09_CEE_colectivo_referencia_espacial.geojson": model(
        "energy_location", "cartographic reference for collective certificates", "", "alternative"
    ),
    "06_Portales_con_evidencia_para_revision.geojson": model(
        "portal_geometry",
        "source portal feature with documentary evidence for review",
        "",
        "candidate",
    ),
    "Actos_urbanisticos_residenciales_comunidades_Madrid.csv": model(
        "urban_act", "published urban planning act", "id_observacion expediente"
    ),
    "urbanismo_residencial_general.csv": model(
        "urban_act", "historical urban planning extract", "fuente_id fila", "alternative"
    ),
    "12_Contexto_regional_ITE_IEE_Ley_10_2026.csv": model(
        "regulatory_context", "reported regulatory provision and applicability", "id_contexto"
    ),
    "13_Madrid_Plan_Rehabilita_2024_concesiones_BOAM.csv": model(
        "grant_stage",
        "published award and rectification evidence",
        "ine programa expediente boam fecha_publicacion_boam fase",
    ),
    "14_Madrid_Plan_Rehabilita_2024_documentos_y_rectificaciones.csv": model(
        "grant_publication", "publication or rectification reference", "boam fecha"
    ),
    "17_Zonas_y_ayudas_previstas_2027_2028.csv": model(
        "programme_schedule", "territorial programme signal", "id_zona programa anualidad_objetivo"
    ),
    "19_ERRP_prorrogas_edificios_por_ambito_2028.csv": model(
        "programme_schedule", "programme deadline by territorial agreement", "id_zona adenda"
    ),
    "22_Calendario_subvenciones_e_incentivos_2027_2028.csv": model(
        "programme_schedule", "programme timing and amount basis", "id"
    ),
    "23_Reglas_territoriales_Transforma_tu_Barrio_2026.csv": model(
        "programme_eligibility", "documented eligibility rule for a programme area", "id_zona"
    ),
    "24_Perimetros_TTB2026_4_ambitos.geojson": model(
        "programme_geometry", "reported perimeter of a programme area", ""
    ),
    "25_Direcciones_en_ambitos_TTB2026_no_son_beneficiarios.csv": model(
        "programme_location",
        "address membership in a programme area",
        "id_perimetro ndp",
        "candidate",
    ),
}
for name in (
    "01_Fuenlabrada_accesibilidad_obligacion_reconocida_2025.csv",
    "02_Fuenlabrada_accesibilidad_denegacion_2025.csv",
    "04_Fuenlabrada_accesibilidad_obligacion_2023_2024.csv",
    "05_Fuenlabrada_accesibilidad_denegacion_2023_2024.csv",
):
    FILES[name] = model(
        "grant_stage",
        "municipal grant stage and published accounting amount",
        "ine programa expediente fecha_acuerdo fase",
    )
for name in (
    "07_Getafe_ascensores_justificacion_y_obligacion_2024.csv",
    "08_Getafe_ascensores_denegacion_2024.csv",
):
    FILES[name] = model(
        "grant_stage", "municipal grant stage and published accounting amount", "ine id_evento fase"
    )

SQLITE = {
    "Madrid_Rehab_barrido_2026-12-08.sqlite": {
        "ceee": model(
            "energy_certificate",
            "historical registry certificate version",
            "fuente_id registro huella",
        ),
        "edificios": model(
            "building_evidence",
            "historical observation about an address or property",
            "fuente_id localizador",
        ),
        "urbanismo_residencial_general": model(
            "urban_act", "historical urban planning extract", "fuente_id fila"
        ),
        "fuentes": model("source_register", "historical resource", "id"),
        "notas_fuentes": model(
            "source_register_note", "historical source annotation", "fuente_id nota"
        ),
        "municipios": model("municipality_reference", "territorial reference", "ine"),
        "profesionales": model(
            "professional_evidence", "historical published professional mention", "id"
        ),
        "planes": model("programme_schedule", "historical programme snapshot", "id"),
        "convocatorias_documentales": model(
            "grant_document",
            "historical budget or grant document observation",
            "fuente_id pagina linea",
        ),
        "contratos": model(
            "contract_evidence", "historical procurement observation", "fuente_id fila"
        ),
        "control": model(
            "source_control", "historical extraction control total", "familia concepto", "aggregate"
        ),
    },
    "Madrid_Rehab_30_fichas_prueba.sqlite": {
        "unidad": model("housing_stock", "sample cadastral unit", "id_unidad", "alternative"),
        "portal": model("portal_reference", "sample portal", "id_portal", "alternative"),
        "cee_bloque": model(
            "energy_certificate",
            "sample block certificate",
            "id_unidad id_certificado",
            "alternative",
        ),
        "observacion": model(
            "building_evidence",
            "sample portal observation",
            "id_portal id_observacion",
            "alternative",
        ),
    },
}

# These contracts preserve the source scope, including negative conditions and review flags.
GROUPS = (
    (
        "energy_aggregate",
        "dwelling certificate sample medians per parcel",
        "codigo_ine rc14",
        "aggregate",
        ("35_CEE_apartamentos_muestra_no_es_nota_del_bloque.csv",),
    ),
    (
        "energy_aggregate",
        "certificate coverage per census section",
        "codigo_ine seccion_censal",
        "aggregate",
        ("02_Cobertura_CEE_secciones.csv",),
    ),
    (
        "energy_aggregate",
        "observed coverage by cohort and municipality",
        "cohorte ine",
        "aggregate",
        ("ceee_cobertura.csv",),
    ),
    (
        "housing_aggregate",
        "observed housing stock and height indicators by municipality",
        "codigo_ine",
        "aggregate",
        ("00_Contexto_regional_179_municipios.csv",),
    ),
    (
        "energy_aggregate",
        "observed block certificate coverage by municipality",
        "codigo_ine",
        "aggregate",
        ("01_Huecos_CEE_179_municipios.csv",),
    ),
    (
        "energy_aggregate",
        "observed block certificate coverage by neighbourhood",
        "codigo_ine codigo_barrio",
        "aggregate",
        ("02_Huecos_CEE_131_barrios_capital.csv",),
    ),
    (
        "energy_aggregate",
        "certificate coverage by municipality or neighbourhood",
        "",
        "aggregate",
        (
            "03_Cobertura_CEE_barrios_Getafe.csv",
            "10_CEE_pisos_muestra_agregada_municipal.csv",
        ),
    ),
    (
        "energy_geometry",
        "geometry of census section energy coverage",
        "",
        "alternative",
        ("Secciones_CEE_3_municipios.geojson",),
    ),
    (
        "housing_geometry",
        "cartographic counterpart of territorial stock metrics",
        "",
        "alternative",
        (
            "08_Mapa_municipal_tipologico.geojson",
            "09_Mapa_barrios_capital_tipologico.geojson",
            "Barrios_Madrid_131_datos_mapa.geojson",
        ),
    ),
    (
        "building_comparison",
        "parcel comparison for review",
        "codigo_ine rc14_candidata rc14_ancla",
        "candidate",
        (
            "25_PRA_comparables_mejor_ancla_privado.csv",
            "26_PRA_comparables_todos_pares.csv",
        ),
    ),
    (
        "review_queue",
        "parcel with supporting signals for documentary review",
        "codigo_ine rc14",
        "candidate",
        (
            "30_Cola_final_privada_sin_duplicar.csv",
            "06_Cola_capital_con_senal_municipal_y_sin_CEE_bloque.csv",
            "01_Cola_fincas_antiguas_sin_CEE_bloque.csv",
        ),
    ),
    (
        "building_evidence",
        "parcel snapshot of supporting signals",
        "codigo_ine rc14",
        "observation",
        (
            "33_Caracteristicas_y_senales_para_ficha.csv",
            "01_Parque_CEE_y_prioridad_por_RC14.csv",
        ),
    ),
    (
        "building_comparison_geometry",
        "cartographic reference for a comparison or lead",
        "",
        "candidate",
        (
            "28_PRA_Huellas_candidatos_y_referencias.geojson",
            "07_Huellas_comparaciones_municipales.geojson",
            "13_Huellas_unificadas_revision_interna.geojson",
            "31_Mapa_final_privado.geojson",
        ),
    ),
    (
        "roof_indicator",
        "imagery-derived polygon overlap requiring review",
        "id_observacion codigo_ine rc14",
        "candidate",
        ("03_Cubiertas_indicio_satelital_SOLO_REVISION_PRIVADA.csv",),
    ),
    (
        "planning_protection",
        "catalogued planning protection recorded at an address",
        "codigo_ine ndp numero_catalogo",
        "observation",
        ("37_Proteccion_urbanistica_en_portales_con_evidencia_Madrid.csv",),
    ),
    (
        "inspection_obligation",
        "published entry in an inspection schedule",
        "codigo_ine id_observacion anio_obligacion",
        "observation",
        ("01_Madrid_padron_2027_candidatos.csv",),
    ),
    (
        "inspection_obligation",
        "published entry in an inspection schedule",
        "codigo_ine clave",
        "observation",
        ("40_Padrones_2027_Alcobendas_Alcorcon_Pozuelo.csv",),
    ),
    (
        "inspection_registry",
        "published registry fields as consulted privately",
        "codigo_ine numero_registro_IEE",
        "observation",
        ("07_RIEECM_fichas_publicas_cotejadas_SOLO_REVISION_PRIVADA.csv",),
    ),
    (
        "urban_act",
        "published order observation",
        "codigo_ine id_observacion",
        "observation",
        ("Ordenes_no_localizadas_en_ZIP1.csv",),
    ),
    (
        "grant_stage",
        "published amendment or award stage",
        "expediente fase fecha_publicacion fuente",
        "observation",
        ("21_Historial_fases_de_concesion.csv",),
    ),
    (
        "grant_portal_evidence",
        "grant documents and candidate address association",
        "codigo_ine programa expediente",
        "candidate",
        ("20_Accesibilidad_concesiones_portales_privado.csv",),
    ),
    (
        "building_evidence",
        "published observation for a property",
        "codigo_ine id_observacion",
        "observation",
        ("01_Observaciones_por_finca.csv",),
    ),
    (
        "building_evidence",
        "source observation in a territorial sweep",
        "codigo_ine clave_observacion",
        "observation",
        (
            "07_Sierra_Norte_hechos_por_inmueble.csv",
            "08_Nordeste_hechos_por_inmueble.csv",
            "09_Sudeste_hechos_por_inmueble.csv",
            "01_Evidencias_MADRID_CAPITAL.csv",
            "02_Evidencias_NORTE_METROPOLITANO.csv",
            "03_Evidencias_ESTE_METROPOLITANO.csv",
            "04_Evidencias_SUR_METROPOLITANO.csv",
            "05_Evidencias_OESTE_METROPOLITANO.csv",
            "06_Evidencias_SIERRA_CENTRAL_GUADARRAMA.csv",
            "08_Evidencias_NORDESTE_CAMPINA.csv",
            "10_Evidencias_SUDOESTE_Y_SIERRA_SUR.csv",
        ),
    ),
    (
        "territorial_review",
        "source event with insufficient location evidence",
        "codigo_ine fuente localizador",
        "candidate",
        ("05_Revision_sin_pin.csv",),
    ),
    (
        "professional_link",
        "source-reported relationship between organisation and territory",
        "observacion_id zona_id tipo_relacion",
        "candidate",
        ("02_Vinculos_zonales_CON_EVIDENCIA.csv",),
    ),
    (
        "professional_channel",
        "published contact-channel claim",
        "id_staging tipo_canal fuente_del_canal",
        "observation",
        ("05_Evidencias_por_canal.csv",),
    ),
    (
        "professional_location",
        "cartographic professional link with stated relation type",
        "pin_id entidad_id observacion_id",
        "candidate",
        ("14_Enlace_punto_a_evidencia.csv",),
    ),
    (
        "professional_evidence",
        "published service, seat or professional channel",
        "proveedor_id",
        "observation",
        ("01_Proveedores_rehabilitacion_y_reforma.csv",),
    ),
    (
        "source_control",
        "reported research coverage observation",
        "",
        "aggregate",
        (
            "11_Cobertura_por_municipio_y_capa.csv",
            "12_Madrid_cobertura_por_distrito_y_capa.csv",
            "11_Cobertura_del_barrido.csv",
            "Cobertura_municipios_y_ambitos.csv",
            "Cobertura_ordenes_por_anio.csv",
        ),
    ),
    (
        "documentary_sweep",
        "historic regional sweep entry with source and evidence type",
        "ine tipo fuente_url localizador",
        "observation",
        (
            "01_Madrid_capital_ampliacion.csv",
            "02_Norte_metropolitano_ampliacion.csv",
            "03_Este_metropolitano_ampliacion.csv",
            "04_Sur_metropolitano_ampliacion.csv",
            "05_Oeste_metropolitano_ampliacion.csv",
            "06_Sierra_Central_Guadarrama_ampliacion.csv",
            "07_Sierra_Norte_ampliacion.csv",
            "08_Nordeste_Campina_ampliacion.csv",
            "09_Sudeste_Tajuna_y_Las_Vegas_ampliacion.csv",
            "10_Sudoeste_y_Sierra_Sur_ampliacion.csv",
        ),
    ),
)
for family, unit, keys, state, names in GROUPS:
    for name in names:
        FILES[name] = model(family, unit, keys, state)

FILES.update(
    {
        "00_INVENTARIO_FUSION.json": model(
            "package_index", "package manifest member and reuse instruction", "nombre sha256"
        ),
        "02_Roles_en_obras_programas_y_expedientes.csv": model(
            "professional_link",
            "source-reported role in a case",
            "caso_id organizacion_id rol fuente_rol",
            "candidate",
        ),
        "03_Enlace_geografico_CASO_A_PORTAL.csv": model(
            "case_location",
            "source-reported case-to-location association",
            "caso_id codigo_ine",
            "candidate",
        ),
        "15_Direcciones_NO_geocodificadas_no_crear_pins.csv": model(
            "professional_location_review",
            "professional reference with unresolved address",
            "entidad_id observacion_id",
            "candidate",
        ),
        "01_Administradores_contactables_y_lotes.csv": model(
            "professional_evidence", "professional directory entry as published", "admin_id"
        ),
        "03_Enriquecimientos_a_contactos_previos.csv": model(
            "professional_evidence",
            "proposed enrichment of a registered lead",
            "id_staging",
            "candidate",
        ),
        "10_Programa5_BDNS_concesiones_y_geografia.csv": model(
            "grant_portal_evidence",
            "published BDNS award with reported geography",
            "id_concesion_bdns",
            "candidate",
        ),
        "42_Fuenlabrada_Declaraciones_interes_para_ICIO_por_portal.csv": model(
            "urban_act",
            "published municipal declaration of special interest for ICIO",
            "codigo_ine fecha_acuerdo punto_acta",
        ),
        "03_Serie_CEE_dos_certificados_vista.csv": model(
            "energy_series",
            "comparison of two observed certificate records",
            "codigo_ine rc14 desde_certificado hasta_certificado",
            "alternative",
        ),
        "00_Municipios_y_zonas_INE.csv": model(
            "municipality_reference",
            "territorial identity and sweep group",
            "codigo_ine zona",
            "alternative",
        ),
        "05_Asignacion_179_municipios.csv": model(
            "source_control",
            "municipal assignment and sweep status",
            "codigo_ine zona_id",
            "aggregate",
        ),
        "01_Derivacion_base_179_municipios.csv": model(
            "institutional_contact",
            "published institutional referral route by municipality",
            "derivacion_id codigo_ine",
        ),
        "14_Bitacora_barrido_fuentes_y_limites.csv": model(
            "source_register_note",
            "documented source review and follow-up",
            "zona codigo_ine tema fuente_url",
        ),
        "06_Consultas_realizadas.csv": model(
            "source_control",
            "documented queries performed by territory",
            "zona_id codigo_ine consulta",
        ),
        "Cobertura_mapa_capital_por_distrito.csv": model(
            "source_control",
            "documentary event coverage by district",
            "codigo_distrito",
            "aggregate",
        ),
        "cobertura_del_barrido.csv": model(
            "source_control", "historical sweep counts by municipality", "ine", "aggregate"
        ),
    }
)
for name in (
    "MANIFIESTO.csv",
    "MANIFIESTO_CIERRE.csv",
    "MANIFIESTO_FUSION.csv",
    "MANIFIESTO_CONTACTOS.csv",
    "MANIFIESTO_importacion.csv",
):
    FILES[name] = model("package_index", "embedded resource metadata", "", "alternative")

VIEWS = (
    (
        "energy_certificate",
        "alternate collective certificate index",
        "codigo_registro rc14",
        ("07_CEE_colectivo_por_RC14_NO_REIMPORTAR.csv",),
    ),
    (
        "energy_location",
        "alternate collective certificate location index",
        "codigo_ine rc14 id_geo",
        (
            "03_CEE_colectivos_previos_NO_REIMPORTAR.csv",
            "06_Vista_CEE_colectivo_georreferenciado_ya_entregado.csv",
        ),
    ),
    (
        "event_index",
        "source event identifier and document summary",
        "evento_id",
        ("02_Eventos_por_fuente_NO_REIMPORTAR.csv",),
    ),
    (
        "portal_index",
        "cartographic evidence summary per published identifier",
        "codigo_ine id_geografico",
        ("45_Vista_mapa_puntos_con_evidencia_no_reimportar.csv",),
    ),
    (
        "portal_index",
        "cartographic summary per address reference",
        "codigo_ine id_geo",
        (
            "04_Vista_mapa_solo_evidencia_NO_REIMPORTAR.csv",
            "09_Vista_mapa_solo_evidencia_NO_REIMPORTAR.csv",
        ),
    ),
    (
        "portal_index",
        "cartographic summary per published NDP",
        "codigo_ine ndp",
        ("04_Vista_portales_con_evidencia_NO_REIMPORTAR.csv",),
    ),
    (
        "portal_index",
        "cartographic summary per published AD",
        "codigo_ine id_portal_AD",
        ("03_Vista_mapa_y_revision_NO_REIMPORTAR.csv",),
    ),
    (
        "event_index",
        "published timeline view of documentary acts at an address",
        "codigo_ine id_portal",
        ("44_Vista_de_cronologia_privada_no_reimportar.csv",),
    ),
    (
        "event_index",
        "chronology of published evidence by NDP",
        "codigo_ine ndp id_fuente_observacion",
        ("05_Cronologia_enlaces_NO_REIMPORTAR.csv",),
    ),
    (
        "event_index",
        "comparison view of previously published inspection and grant stages",
        "codigo_ine id_o_clave_previa",
        ("02_Fases_e_inspecciones_ya_entregadas_NO_REIMPORTAR.csv",),
    ),
    (
        "building_evidence",
        "historical building observation export",
        "fuente_id localizador",
        ("edificios.csv",),
    ),
    (
        "grant_document",
        "historical grant document export",
        "fuente_id pagina linea",
        ("convocatorias_documentales.csv",),
    ),
)
for family, unit, keys, names in VIEWS:
    for name in names:
        FILES[name] = model(family, unit, keys, "alternative")

FILES.update(
    {
        "01_ITE_IEE_pendientes_snapshot_Madrid.csv": model(
            "inspection_obligation",
            "published inspection obligation at the snapshot date",
            "codigo_ine id_observacion",
            "observation",
        ),
        "01_Observaciones_documentales_por_finca.csv": model(
            "building_evidence", "published property observation", "codigo_ine id_observacion"
        ),
        "01_Expedientes_estado_observado.csv": model(
            "grant_stage", "documented case stage at the source cut-off", "programa expediente"
        ),
        "02_Publicaciones_trazables.csv": model(
            "grant_stage",
            "publication and stage of a programme case",
            "programa expediente fase fuente",
        ),
        "05_Evidencias_territoriales_por_RC14.csv": model(
            "territorial_review",
            "source-reported evidence at cadastral parcel scope",
            "codigo_ine rc14 tipo fuente",
            "candidate",
        ),
        "13_Puntos_cotejados_indice_mapa.csv": model(
            "professional_location",
            "professional map index scoped by relationship type",
            "pin_id",
            "candidate",
        ),
        "16_Puntos_cotejados_WGS84.geojson": model(
            "professional_location",
            "cartographic counterpart of the professional location index",
            "pin_id",
            "alternative",
        ),
    }
)

S65_TYPED = (
    (
        "portal_reference",
        "published INSPIRE AD address point",
        "codigo_ine id_direccion_INSPIRE",
        "observation",
        (
            "Portales_AD_multivivienda.csv",
            "Portales_AD_de_parque_multivivienda.csv",
        ),
    ),
    (
        "portal_reference",
        "published Madrid CADMA address point",
        "codigo_ine ndp",
        "observation",
        ("Portales_CADMA_cuatro_distritos.csv",),
    ),
    (
        "territorial_review",
        "source-reported spatial link to a census section or neighbourhood",
        "codigo_ine id_direccion_INSPIRE",
        "candidate",
        (
            "Portales_secciones_y_barrios.csv",
            "Enlaces_portal_seccion_este.csv",
        ),
    ),
    (
        "territorial_review",
        "source-reported address, parcel and energy evidence references",
        "codigo_ine ndp",
        "candidate",
        ("Enlaces_CADMA_RC14_BU_CEE.csv",),
    ),
    (
        "housing_stock",
        "parcel housing-stock extraction",
        "codigo_ine rc14",
        "observation",
        ("Parque_catastral_BU_multivivienda.csv",),
    ),
    (
        "inspection_obligation",
        "source listing observation by address",
        "codigo_ine id_observacion",
        "observation",
        ("Listados_ITE_por_direccion.csv", "Listas_ITE_IEE.csv", "Inspecciones_padron.csv"),
    ),
    (
        "energy_certificate",
        "historical published energy certificate observation",
        "codigo_ine id_certificado",
        "observation",
        ("CEE_historicos_incrementales.csv",),
    ),
)
for family, unit, keys, state, names in S65_TYPED:
    for name in names:
        FILES[name] = model(family, unit, keys, state)

for name in (
    "03_cee_bloque_completo.csv",
    "07_tramites_de_comunidades.csv",
    "05_estado_tecnico.csv",
    "01_accesibilidad_y_proveedores.csv",
    "02_ayudas_y_fases.csv",
):
    FILES[name] = model(
        "documentary_sweep",
        "thematic export of historical source observations",
        "codigo_ine tipo url",
        "alternative",
    )
for name in (
    "03_Pistas_PENDIENTES_NO_PUBLICAR.csv",
    "10_Obras_y_proyectos_identificados_NO_MANDATOS_VIGENTES.csv",
):
    FILES[name] = model(
        "professional_link",
        "historical role or lead subject to evidence review",
        "observacion_id zona_id",
        "candidate",
    )
for name in (
    "BASE_REGIONAL/04_Cola_municipal_mejor_referencia_por_RC14.csv",
    "BASE_REGIONAL/05_Pares_de_comparacion_local.csv",
):
    FILES[name.split("/")[-1]] = model(
        "building_comparison",
        "parcel comparison requiring independent review",
        "codigo_ine rc14_candidata rc14_referencia",
        "candidate",
    )
FILES.update(
    {
        "07_Cotejo_parcial_lotes_anteriores.csv": model(
            "professional_identity_review",
            "possible correspondence with a historical professional record",
            "organizacion referencia_previa match_por",
            "candidate",
        ),
        "02_Altas_probables_rehabilitador.csv": model(
            "professional_identity_review",
            "potential professional addition",
            "id_staging",
            "candidate",
        ),
        "Revisar_primero.csv": model(
            "review_queue",
            "prioritised documentary sweep row for validation",
            "siguiente_comprobacion codigo_ine url",
            "candidate",
        ),
        "rural86_consultas.csv": model(
            "source_control", "record of locally targeted search", "ambito pasada consulta"
        ),
        "evidencias_por_portal.csv": model(
            "event_index", "published timeline entry per NDP", "ndp clave_evidencia", "alternative"
        ),
        "01_Getafe_ascensores_obra_justificada.csv": model(
            "grant_stage",
            "reported municipal justification or completion evidence",
            "codigo_ine id_observacion expediente_acta",
        ),
        "42_Alcobendas_ayudas_edificios_acuerdos_EMVIALSA.csv": model(
            "grant_stage",
            "municipal grant stage at the session date",
            "codigo_ine id_observacion expediente",
        ),
        "41_Tramos_ascensor_en_fachada_actualizacion_no_obra_privada.csv": model(
            "programme_location",
            "status snapshot of a public-space section",
            "codigo_ine emplazamiento_publicado fecha_corte_fase",
        ),
        "04_Sur_IEE_2027_candidatos.csv": model(
            "inspection_obligation",
            "published listing observation and candidate portal",
            "codigo_ine id_observacion anio_obligacion",
        ),
        "02_RIEECM_muestra_SOLO_REVISION_PRIVADA.csv": model(
            "inspection_registry",
            "published sample consulted for private review",
            "codigo_ine numero_registro_IEE",
        ),
        "03_Oficinas_moviles_ATENCION_AUTONOMICA_GENERAL.csv": model(
            "institutional_contact",
            "published mobile office stop",
            "codigo_ine parada_publicada corte",
        ),
    }
)

SQLITE["Madrid_Rehab_ZIP2_staging.sqlite"] = {
    "ordenes_candidatas": model(
        "urban_act", "alternate extraction of published orders", "id_observacion", "alternative"
    ),
    "ordenes_enriquecimiento": model(
        "urban_act", "alternate enrichment of published orders", "id_observacion", "alternative"
    ),
    "cobertura_ordenes": model(
        "source_control", "annual published order extraction coverage", "anio", "aggregate"
    ),
    "actos_comunidades": model(
        "urban_act",
        "alternate extraction of published community acts",
        "id_observacion",
        "alternative",
    ),
    "fuentes_pendientes": model(
        "source_register_note", "review status of source and period", "codigo_ine familia anio"
    ),
    "cruces_revision": model(
        "territorial_review",
        "possible correspondence between published acts",
        "id_orden id_acto_posterior",
        "candidate",
    ),
    "cobertura_distrito": model(
        "source_control", "district linkage extraction coverage", "codigo_distrito", "aggregate"
    ),
}

for name in (
    "01_Contexto_capital_131_barrios.csv",
    "02_Barrios_cobertura_y_senales.csv",
    "06_contexto_barrios_Madrid_sin_ranking.csv",
    "07_Cobertura_131_barrios_NO_REIMPORTAR.csv",
):
    FILES[name] = model(
        "housing_aggregate",
        "observed stock or documentary coverage by neighbourhood",
        "codigo_ine codigo_barrio",
        "aggregate",
    )
FILES.update(
    {
        "02_Madrid_padron_2027_solapes_no_reimportar.csv": model(
            "inspection_obligation",
            "overlap reported by the provider for the inspection schedule",
            "codigo_ine id_observacion",
            "alternative",
        ),
        "Ordenes_ZIP1_enriquecimiento_no_reimportar.csv": model(
            "urban_act",
            "alternate enriched extract of published orders",
            "codigo_ine id_observacion",
            "alternative",
        ),
        "38_Licencias_previa_proteccion_anexada_no_reimportar.csv": model(
            "planning_protection",
            "catalogued protection referenced in an act",
            "codigo_ine id_observacion_previa",
            "alternative",
        ),
        "12_Filtro_rapido_por_tipo_de_obra_NO_REIMPORTAR.csv": model(
            "professional_evidence",
            "derived role directory by type of work",
            "categoria proveedor_id",
            "alternative",
        ),
        "08_Solo_canales_nuevos_en_fichas_conocidas.csv": FILES["05_Evidencias_por_canal.csv"],
        "12_Cola_unificada_revision_interna.csv": FILES["30_Cola_final_privada_sin_duplicar.csv"],
        "07_Colmenar_Viejo_padron_2027_cruce_CEE.csv": model(
            "territorial_review",
            "inspection schedule and certificate comparison per parcel",
            "codigo_ine rc14 expediente",
            "candidate",
        ),
        "11_Vista_huellas_y_portales_candidatos_no_importar.csv": model(
            "portal_index",
            "derived map review index per parcel",
            "zona codigo_ine rc14",
            "alternative",
        ),
        "02_Contactos_especializados_delta.csv": model(
            "institutional_contact", "reported institutional referral contact", "contacto_id"
        ),
        "16_Cobertura_179_municipios_no_importar.csv": model(
            "source_control",
            "published sweep coverage by municipality",
            "zona codigo_ine",
            "aggregate",
        ),
        "05_Referencias_de_lotes_anteriores_NO_REIMPORTAR.csv": model(
            "event_index",
            "historical programme and inspection references by AD",
            "codigo_ine tipo fase fuente",
            "alternative",
        ),
        "02_Evidencias_municipales_fincas_de_la_cola.csv": model(
            "building_evidence",
            "documentary evidence with parcel candidate",
            "codigo_ine rc14 tipo fuente localizador",
        ),
        "04_P5_cobertura_privada_por_barrio.csv": model(
            "source_control",
            "Programme 5 documentary coverage by neighbourhood",
            "codigo_barrio",
            "aggregate",
        ),
        "06_ERRP_enriquecimientos_no_reimportar.csv": model(
            "grant_stage",
            "reported administrative phase enrichment for a published award",
            "id_concesion_bd_nacional fase",
            "alternative",
        ),
        "04_Auditoria_resultado_100_zonas.csv": model(
            "source_control", "professional research coverage by zone", "zona_id", "aggregate"
        ),
        "04_Vista_de_cobertura_95_pueblos_NO_REIMPORTAR.csv": model(
            "source_control",
            "institutional coverage status per municipality",
            "codigo_ine",
            "aggregate",
        ),
        "06_Eventos_ancla_y_procedencia.csv": model(
            "event_index",
            "anchor observation supporting a documented comparison",
            "codigo_ine rc14 id_evento url",
            "alternative",
        ),
    }
)

SWEPT = model(
    "documentary_sweep",
    "historical register entry with source and category",
    "ine tipo fuente_url localizador",
    "alternative",
)
THIRD_SWEEP = model(
    "documentary_sweep",
    "historical register entry with source and category",
    "codigo_ine tipo url",
    "alternative",
)
for name in (
    "Segundo_barrido_general.csv",
    "00_Ampliacion_Madrid_Rehab.csv",
    "01_Madrid_capital.csv",
    "02_Norte_metropolitano.csv",
    "03_Este_metropolitano.csv",
    "04_Sur_metropolitano.csv",
    "05_Oeste_metropolitano.csv",
    "06_Sierra_Central_Guadarrama.csv",
    "07_Sierra_Norte.csv",
    "08_Nordeste_Campina.csv",
    "09_Sudeste_Tajuna_y_Las_Vegas.csv",
    "10_Sudoeste_y_Sierra_Sur.csv",
):
    FILES[name] = SWEPT
for name in ("Tercer_barrido_general.csv", "00_Tercer_barrido_general.csv"):
    FILES[name] = THIRD_SWEEP

for name in ("Programas_y_delimitaciones.csv", "Ambitos.csv"):
    FILES[name] = model(
        "programme_schedule",
        "territorial programme or eligibility evidence",
        "codigo_ine id_observacion tipo",
        "observation",
    )

for name in ("Evidencias_barrido_masivo.csv", "Evidencias_lotes_anteriores.csv"):
    FILES[name] = model(
        "professional_evidence",
        "role, channel or historical evidence observed in a source",
        "id_evidencia rol nivel_evidencia",
    )
for name in ("Directorio_por_rol.csv", "Altas_probables_respecto_a_lotes_locales.csv"):
    FILES[name] = model(
        "professional_identity_review",
        "source directory view by professional role",
        "id_entidad rol",
        "candidate",
    )
for name in ("Revisar_primero_Capital_sur.csv", "Revisar_primero.csv"):
    FILES[name] = model("review_queue", "published sweep review queue", "codigo_ine", "candidate")
FILES.update(
    {
        "Enlaces_CEE_previos_con_Catastro.csv": model(
            "energy_location",
            "reported reference of a prior certificate to a parcel",
            "codigo_ine rc14 certificado_cee",
            "candidate",
        ),
        "CEE_ultimo_por_RC14_para_cruce.csv": model(
            "energy_certificate",
            "latest observed certificate view for parcel comparison",
            "codigo_ine id_certificado",
            "alternative",
        ),
        "Resumen_secciones_censales.csv": model(
            "housing_aggregate",
            "observations aggregated by census section",
            "codigo_ine seccion_censal",
            "aggregate",
        ),
        "Resumen_secciones_este.csv": model(
            "housing_aggregate",
            "observations aggregated by census section",
            "codigo_ine seccion_censal",
            "aggregate",
        ),
        "Inspecciones.csv": model(
            "inspection_obligation", "published inspection listing", "codigo_ine id_observacion"
        ),
        "Edificios_ayudas_y_contexto_nuevos.csv": model(
            "building_evidence",
            "published documentary context by property",
            "codigo_ine id_observacion",
        ),
        "Cobertura_BORME.csv": model(
            "source_control",
            "reviewed issue of the commercial register gazette",
            "anio numero_borme",
        ),
        "Madrid_Rehab_442_enriquecidos.csv": model(
            "territorial_review",
            "reported geographic enrichment of a lead",
            "id_prioritario",
            "candidate",
        ),
        "Evidencias_e_hitos_442.csv": model(
            "building_evidence",
            "source evidence for an administrative milestone",
            "id_prioritario categoria_evidencia",
        ),
        "Parque_por_municipio_IECM_2023.csv": model(
            "housing_aggregate",
            "official housing statistics by municipality and year",
            "codigo_ine anio",
            "aggregate",
        ),
        "Parque_por_barrio_IECM_2023.csv": model(
            "housing_aggregate",
            "official housing statistics by neighbourhood and year",
            "codigo_barrio anio",
            "aggregate",
        ),
        "Cobertura_179_municipios.csv": model(
            "source_control",
            "professional research coverage by municipality",
            "codigo_ine",
            "aggregate",
        ),
        "Senales_por_seccion_y_barrio.csv": model(
            "housing_aggregate",
            "counts of documentary signals by territorial unit",
            "codigo_ine nivel area",
            "aggregate",
        ),
        "Ordenes_previas_enriquecidas.csv": model(
            "urban_act",
            "evidence view of published orders",
            "codigo_ine id_observacion",
            "alternative",
        ),
        "Ayudas.csv": model(
            "grant_document",
            "documentary aid and programme observation",
            "codigo_ine id_observacion",
        ),
        "fuentes.csv": model(
            "source_register", "historical resource export", "id url", "alternative"
        ),
        "notas_fuentes.csv": model(
            "source_register_note",
            "historical source annotation export",
            "fuente_id nota",
            "alternative",
        ),
        "municipios.csv": model(
            "municipality_reference", "territorial reference export", "ine", "alternative"
        ),
        "06_Consultas_realizadas.csv": model(
            "source_control", "documented search carried out by territory", "zona_id codigo_ine"
        ),
    }
)
for name in ("Secciones_censales_sur.geojson", "Secciones_censales_este.geojson"):
    FILES[name] = model(
        "housing_geometry",
        "census section reference geometry",
        "codigo_ine seccion_censal",
        "alternative",
    )

PARTITION_VIEW = model(
    "documentary_sweep",
    "territorial partition of source observations",
    "codigo_ine id_observacion tipo",
    "alternative",
)


def contract_for(path, kind):
    filename = path.rsplit("/", 1)[-1]
    if filename in SQLITE:
        return SQLITE[filename]
    if filename in FILES:
        return {"": FILES[filename]}
    if kind == "csv" and path.startswith(("Por_distrito/", "Por_municipio/")):
        return {"": PARTITION_VIEW}
    return None
