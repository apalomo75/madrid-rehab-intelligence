"""Reviewed official financing evidence for the 2027–2028 territorial workspace."""

from dataclasses import dataclass
from datetime import date

CHECKED_ON = date(2026, 11, 30)
HORIZON_YEARS = frozenset({2027, 2028})

STATUS_LABELS = {
    "open": ("Convocatoria abierta", "Call open"),
    "published_pending": ("Publicada, pendiente de apertura", "Published, awaiting opening"),
    "closed_execution": (
        "Convocatoria cerrada con actuaciones previstas",
        "Closed call with planned activity",
    ),
    "approved_budget": (
        "Presupuesto aprobado sin convocatoria específica",
        "Approved budget without a specific call",
    ),
    "draft_budget": ("Proyecto presupuestario", "Draft budget"),
    "multiannual_program": ("Programa plurianual", "Multi-year program"),
    "historical": (
        "Histórico sin nueva solicitud acreditada",
        "Historical, no verified new application window",
    ),
    "tax_incentive": ("Deducción fiscal regulada", "Statutory tax deduction"),
}


def funding_status_label(status: str, language: str = "es") -> str:
    return STATUS_LABELS[status][language == "en"]


@dataclass(frozen=True)
class FundingProgram:
    identifier: str
    name: str
    authority: str
    url: str
    status: str
    horizon_years: tuple[int, ...]
    territory_scope: str
    territory_label: str
    territorial_certainty: str
    nature: str
    description: str
    beneficiaries: str
    requirements: str
    checked_on: date = CHECKED_ON
    published_on: date | None = None
    opens_on: date | None = None
    closes_on: date | None = None
    budget_eur: int | None = None
    budget_years: tuple[int, ...] = ()
    annual_budget_eur: tuple[tuple[int, int], ...] = ()
    application_years: tuple[int, ...] = ()
    execution_years: tuple[int, ...] = ()
    administrative_years: tuple[int, ...] = ()
    municipality_codes: tuple[str, ...] = ()
    partial_municipality_codes: tuple[str, ...] = ()
    district_codes: tuple[str, ...] = ()
    contextual_neighborhood_codes: tuple[str, ...] = ()
    extra_sources: tuple[str, ...] = ()
    english: tuple[tuple[str, str], ...] = ()

    def localized(self, field: str, language: str = "es") -> str:
        value = getattr(self, field)
        return dict(self.english).get(field, value) if language == "en" else value

    def accepts_applications(self, year: int, as_of: date = CHECKED_ON) -> bool:
        """Check that the verified window still reaches the indicated year."""
        if self.opens_on is None or self.closes_on is None:
            return False
        return max(as_of, self.opens_on, date(year, 1, 1)) <= min(
            self.closes_on, date(year, 12, 31)
        )


# The source covers 16 complete municipalities and Peralejo within El Escorial.
SIERRA_OESTE = (
    "28008",
    "28031",
    "28037",
    "28042",
    "28051",
    "28054",
    "28056",
    "28095",
    "28099",
    "28109",
    "28125",
    "28128",
    "28133",
    "28135",
    "28159",
    "28171",
    "28183",
)
REGIONAL_DRAFT = "https://www.comunidad.madrid/docs/2026-10/2027-proyecto-libro-16-transportes.pdf"
MADRID_BUDGET = (
    "https://www.madrid.es/UnidadesDescentralizadas/Presupuestos/PresupuestosAnuales/"
    "Ppto2027/Proyecto2027/FicherosProyecto2027/"
)
BDNS = "https://www.infosubvenciones.es/bdnstrans/GE/es/convocatoria/"

CATALOG = (
    FundingProgram(
        identifier="BDNS-940275",
        name="Ayudas urgentes a la rehabilitación de viviendas por los incendios de la Sierra Oeste",
        authority="Comunidad de Madrid",
        url="https://sede.comunidad.madrid/ayudas-becas-subvenciones/ayudas-rehabilitacion-vivienda-incendios",
        status="open",
        horizon_years=(2027, 2028),
        territory_scope="targeted",
        territory_label=(
            "Aldea del Fresno, Cadalso de los Vidrios, Cenicientos, Chapinería, Colmenar del "
            "Arroyo, El Escorial (solo Peralejo), Fresnedillas de la Oliva, Navalagamella, "
            "Navas del Rey, Pelayos de la Presa, Robledo de Chavela, Rozas de Puerto Real, "
            "San Martín de Valdeiglesias, Santa María de la Alameda, Valdemaqueda, "
            "Villa del Prado y Zarzalejo."
        ),
        territorial_certainty="Ámbito publicado por municipio y pedanía, sin reparto de fondos.",
        nature="Subvención de concesión directa",
        description=(
            "Restitución de la habitabilidad de viviendas dañadas por los incendios de julio "
            "de 2026. Ayuda del 80 % hasta 100.000 € por vivienda. Obras de hasta 24 meses, "
            "con límite general anterior al 31 de diciembre de 2029."
        ),
        beneficiaries="Personas físicas mayores de edad propietarias que cumplan las bases.",
        requirements=(
            "Vivienda habitual dañada en julio de 2026. Requiere informe público de daños, "
            "legalidad urbanística y título habilitante u orden de ejecución. El Escorial "
            "solo incluye la pedanía de Peralejo."
        ),
        published_on=date(2026, 11, 10),
        opens_on=date(2026, 11, 11),
        closes_on=date(2027, 1, 11),
        budget_eur=8_000_000,
        application_years=(2026, 2027),
        execution_years=(2027, 2028, 2029),
        municipality_codes=SIERRA_OESTE,
        partial_municipality_codes=("28054",),
        extra_sources=(
            "https://www.bocm.es/boletin/CM_Orden_BOCM/2026/11/10/BOCM-20261110-38.PDF",
            BDNS + "940275",
        ),
        english=(
            (
                "territorial_certainty",
                "Published scope by municipality and settlement, with no fund allocation.",
            ),
            ("nature", "Direct grant"),
            (
                "description",
                "Restores homes damaged by the July 2026 wildfires. Covers 80% up to €100,000 per home. Works may take up to 24 months and must finish before 31 December 2029.",
            ),
            ("beneficiaries", "Adult individual owners meeting the scheme conditions."),
            (
                "requirements",
                "Habitual home damaged in July 2026. Requires a public damage report, lawful planning status and a permit or enforcement order. El Escorial covers Peralejo only.",
            ),
        ),
    ),
    FundingProgram(
        identifier="BDNS-908939",
        name="Plan Rehabilita Madrid 2026",
        authority="Ayuntamiento de Madrid",
        url="https://www.bocm.es/boletin/CM_Orden_BOCM/2026/06/02/BOCM-20260602-59.PDF",
        status="closed_execution",
        horizon_years=(2027, 2028),
        territory_scope="municipal",
        territory_label="Madrid capital (ámbitos ZETU y ZIRE)",
        territorial_certainty="Reglas municipales publicadas, sin reparto por barrio.",
        nature="Subvención municipal. Anualidades condicionadas al crédito",
        description=(
            "Accesibilidad, conservación, eficiencia energética, embellecimiento, salubridad "
            "y seguridad. Concesión prevista en 2027. Obras hasta 24 meses desde la notificación "
            "o el título habilitante, según las bases. El calendario de cada obra depende del expediente."
        ),
        beneficiaries="Comunidades, agrupaciones y demás titulares admitidos por las bases.",
        requirements="Edificio residencial existente y requisitos de uso, antigüedad y ámbito.",
        published_on=date(2026, 6, 2),
        opens_on=date(2026, 6, 3),
        closes_on=date(2026, 9, 30),
        budget_eur=50_000_000,
        budget_years=(2027, 2028),
        annual_budget_eur=((2027, 20_000_000), (2028, 30_000_000)),
        application_years=(2026,),
        execution_years=(2027, 2028),
        administrative_years=(2027,),
        municipality_codes=("28079",),
        extra_sources=(
            BDNS + "908939",
            "https://sede.madrid.es/FrameWork/generacionPDF/boam10138_2084.pdf"
            "?cacheKey=42&csv=true&guid=7e77288af556e910VgnVCM100000891ecb1aRCRD"
            "&idSeccion=2d9769b1aba3e910VgnVCM200000f921e388RCRD"
            "&nombreFichero=boam10138_2084&numeroPublicacion=10138",
            MADRID_BUDGET + "Tomo_4_proyecto_2027.pdf#page=63",
        ),
        english=(
            ("territory_label", "City of Madrid (ZETU and ZIRE areas)"),
            (
                "territorial_certainty",
                "Published municipal rules, with no neighbourhood budget allocation.",
            ),
            ("nature", "Municipal grant. Annual amounts are conditional on credit availability"),
            (
                "description",
                "Accessibility, conservation, energy efficiency, appearance, health and safety. Awards expected in 2027. Works may take up to 24 months from notification or permit, under the terms. Timing depends on the individual case.",
            ),
            (
                "beneficiaries",
                "Owners’ associations, groups and other holders admitted under the terms.",
            ),
            (
                "requirements",
                "Existing residential building meeting use, age and area requirements.",
            ),
        ),
    ),
    FundingProgram(
        identifier="BOCM-20260615-44",
        name="Plan Transforma tu Barrio 2026",
        authority="Ayuntamiento de Madrid",
        url="https://bocm.es/boletin/CM_Orden_BOCM/2026/06/15/BOCM-20260615-44.PDF",
        status="closed_execution",
        horizon_years=(2027, 2028),
        territory_scope="targeted",
        territory_label=(
            "Poblado Dirigido de Orcasitas, Meseta de Orcasitas, San Cristóbal de Los "
            "Ángeles, Poblado Dirigido de Fuencarral-Santa Ana y ERRP de Puerto Chico."
        ),
        territorial_certainty="Cinco ámbitos publicados. El barrio de referencia puede ser más amplio.",
        nature="Subvención municipal por ámbito",
        description=(
            "Accesibilidad, conservación, eficiencia energética y retirada de amianto según la línea. "
            "El BOCM publica 500.000 € para cada ámbito: ambos ámbitos de Orcasitas en 2026, "
            "San Cristóbal, Fuencarral-Santa Ana y Puerto Chico en 2027. Plazo de obras de hasta "
            "24 meses desde el inicio del cómputo en cada expediente."
        ),
        beneficiaries="Comunidades, agrupaciones, comunidades energéticas y titulares según las bases.",
        requirements="Revisar el perímetro y las actuaciones elegibles de la línea correspondiente.",
        published_on=date(2026, 6, 15),
        opens_on=date(2026, 6, 16),
        closes_on=date(2026, 10, 15),
        budget_eur=2_500_000,
        budget_years=(2026, 2027),
        annual_budget_eur=((2026, 1_000_000), (2027, 1_500_000)),
        application_years=(2026,),
        execution_years=(2027, 2028),
        municipality_codes=("28079",),
        partial_municipality_codes=("28079",),
        district_codes=("08", "10", "12", "17"),
        contextual_neighborhood_codes=("086", "104", "121", "172"),
        extra_sources=(
            BDNS + "912402",
            BDNS + "912406",
            BDNS + "912414",
            BDNS + "912419",
            BDNS + "912424",
            "https://sede.madrid.es/portal/site/tramites/menuitem.62876cb64654a55e2dbd7003a8a409a0/"
            "?vgnextchannel=2a8ca38813180210VgnVCM100000c90da8c0RCRD"
            "&vgnextfmt=default&vgnextoid=38f6115f12cae910VgnVCM100000891ecb1aRCRD",
            "https://diario.madrid.es/blog/notas-de-prensa/tras-movilizar-172-millones-de-euros-el-"
            "ayuntamiento-refuerza-el-plan-transforma-tu-barrio-con-nuevas-ayudas-para-comunidades-energeticas/",
            "https://diario.madrid.es/blog/notas-de-prensa/el-ayuntamiento-comienza-las-obras-"
            "de-regeneracion-urbana-en-la-colonia-de-puerto-chico-en-latina/",
            "https://patrimonioypaisaje.madrid.es/FWProjects/monumenta/ficheros/"
            "Propuestas%20de%20rehabilitaci%C3%B3n%20y%20regeneraci%C3%B3n%20de%20los%20espacios%20abiertos%20interbloque.PDF#page=17",
            "https://www.madrid.es/UnidadWeb/Contenidos/Publicaciones/JuntaDistritos/"
            "ActasUsera/2015/2015-03-11ActasSOrdUsera.pdf#page=13",
        ),
        english=(
            (
                "territorial_certainty",
                "Five published target areas. The reference neighbourhood may be wider.",
            ),
            ("nature", "Municipal grant by target area"),
            (
                "description",
                "Accessibility, conservation, energy efficiency and asbestos removal depending on the scheme line. The regional gazette publishes €500,000 per area: both Orcasitas areas in 2026, and San Cristóbal, Fuencarral-Santa Ana and Puerto Chico in 2027. Works may take up to 24 months from the start date set for each case.",
            ),
            (
                "beneficiaries",
                "Owners’ associations, groups, energy communities and holders under the terms.",
            ),
            ("requirements", "Check the boundary and eligible works in the relevant scheme line."),
        ),
    ),
    FundingProgram(
        identifier="CAM-PROYECTO-2027-REHABILITAR",
        name="Plan Rehabilitar Madrid y Plan Regional de Ascensores",
        authority="Comunidad de Madrid",
        url="https://www.comunidad.madrid/presupuestos/proyecto-presupuestos-generales-2027-politicas-publicas",
        status="draft_budget",
        horizon_years=(2027,),
        territory_scope="regional",
        territory_label="Comunidad de Madrid",
        territorial_certainty="Cifra autonómica de proyecto, sin reparto municipal o por barrio.",
        nature="Proyecto de crédito presupuestario",
        description=(
            "El proyecto prevé 112 M€ para rehabilitación y accesibilidad, de los que "
            "30 M€ corresponden al Plan Regional de Ascensores. El importe de ascensores "
            "está incluido en el total."
        ),
        beneficiaries="Pendientes de las normas aplicables a cada línea.",
        requirements="No se ha verificado un plazo de nuevas solicitudes en este proyecto.",
        published_on=date(2026, 10, 30),
        budget_eur=112_000_000,
        budget_years=(2027,),
        annual_budget_eur=((2027, 112_000_000),),
        extra_sources=(
            REGIONAL_DRAFT + "#page=43",
            "https://ctyp.asambleamadrid.es/documents/d/guest/boam_13_00180-pdf?download=true#page=3",
        ),
        english=(
            (
                "territorial_certainty",
                "Regional draft figure, with no municipality or neighbourhood allocation.",
            ),
            ("nature", "Draft budget allocation"),
            (
                "description",
                "The draft specifies €112m for rehabilitation and accessibility, including €30m for the regional lift scheme.",
            ),
            ("beneficiaries", "Subject to the rules for each scheme."),
            ("requirements", "This draft provides no verified new application window."),
        ),
    ),
    FundingProgram(
        identifier="MADRID-PROYECTO-2027-15220",
        name="Conservación y rehabilitación de vivienda · Proyecto de presupuesto 2027",
        authority="Ayuntamiento de Madrid",
        url=MADRID_BUDGET + "Tomo_5_proyecto_2027.pdf#page=60",
        status="draft_budget",
        horizon_years=(2027,),
        territory_scope="municipal",
        territory_label="Madrid capital",
        territorial_certainty="Crédito municipal conjunto, sin reparto verificado por barrio.",
        nature="Proyecto municipal de transferencias de capital a familias",
        description=(
            "56.824.381 € previstos para el programa de conservación y rehabilitación, "
            "principalmente Plan Rehabilita y Plan Adapta. Puede solaparse con las anualidades "
            "de convocatorias ya publicadas."
        ),
        beneficiaries="Los determina cada convocatoria.",
        requirements="Proyecto presupuestario. No acredita nuevas fechas de solicitud.",
        published_on=date(2026, 11, 6),
        budget_eur=56_824_381,
        budget_years=(2027,),
        annual_budget_eur=((2027, 56_824_381),),
        municipality_codes=("28079",),
        extra_sources=(
            "https://sede.madrid.es/portal/site/tramites/menuitem.b4c91589e7f6a5d829da39e5a8a409a0/"
            "?numPagina=1&target=texto&vgnextchannel=741d814231ede410VgnVCM1000000b205a0aRCRD"
            "&vgnextfmt=default&vgnextoid=4938767540c12a10VgnVCM200000f921e388RCRD",
        ),
        english=(
            ("territory_label", "City of Madrid"),
            (
                "territorial_certainty",
                "Combined municipal draft credit, with no verified neighbourhood allocation.",
            ),
            ("nature", "Draft municipal capital transfers to households"),
            (
                "description",
                "€56,824,381 proposed for conservation and rehabilitation, mainly Plan Rehabilita and Plan Adapta. The amount may overlap with annual amounts already published for individual calls.",
            ),
            ("beneficiaries", "Set by each call."),
            ("requirements", "The draft budget establishes no new application dates."),
        ),
    ),
    FundingProgram(
        identifier="BOE-A-2026-8872-REHABILITACION",
        name="Plan Estatal de Vivienda 2026–2030 · Rehabilitación edificatoria y renovación urbana y rural",
        authority="Ministerio de Vivienda y Agenda Urbana / Comunidad de Madrid",
        url="https://www.boe.es/eli/es/rd/2026/04/22/326/con",
        status="multiannual_program",
        horizon_years=(2027, 2028),
        territory_scope="regional",
        territory_label="Marco estatal de aplicación autonómica",
        territorial_certainty="Marco estatal y financiación global para Madrid; sin reparto local de esta línea.",
        nature="Marco legal de subvenciones con financiación estatal y autonómica",
        description=(
            "Rehabilitación integral, accesibilidad, eficiencia energética, rehabilitación de viviendas "
            "y regeneración urbana o rural. La cifra global del plan en Madrid incluye otras políticas "
            "de vivienda y no permite cuantificar esta línea por separado."
        ),
        beneficiaries="Según línea: propietarios, comunidades, cooperativas u otros sujetos habilitados.",
        requirements="Aplicación autonómica mediante instrumentos y convocatorias correspondientes.",
        published_on=date(2026, 4, 23),
        budget_years=(2026, 2027, 2028, 2029, 2030),
        extra_sources=(
            "https://mptmd.gob.es/portal/delegaciones_gobierno/delegaciones/madrid/actualidad/"
            "2026/el-gobierno-entrega-los-primeros-127-millones-a-la-comunidad-de-",
            "https://boe.es/diario_boe/txt.php?id=BOE-A-2026-23270",
        ),
        english=(
            ("territory_label", "National framework administered regionally"),
            (
                "territorial_certainty",
                "National framework and overall Madrid funding, with no local allocation for this line.",
            ),
            ("nature", "Statutory grant framework with national and regional financing"),
            (
                "description",
                "Comprehensive building rehabilitation, accessibility, energy efficiency, home improvement and urban or rural renewal. Madrid’s overall plan figure includes other housing policies and does not quantify this line separately.",
            ),
            (
                "beneficiaries",
                "Depending on the line: owners, associations, cooperatives or other eligible parties.",
            ),
            (
                "requirements",
                "Regional implementation requires the corresponding instruments and calls.",
            ),
        ),
    ),
    FundingProgram(
        identifier="UE-2023-955-PSPC-ES",
        name="Proyecto de Plan Social para el Clima · Edificación",
        authority="MITECO / Fondo Social para el Clima de la Unión Europea",
        url="https://www.miteco.gob.es/es/energia/participacion/2026/detalle-participacion-publica-k-832.html",
        status="multiannual_program",
        horizon_years=(2027, 2028),
        territory_scope="national",
        territory_label="Propuesta estatal. Aplicación en Madrid pendiente de instrumentos concretos.",
        territorial_certainty="Sin convocatoria madrileña ni reparto local verificado.",
        nature="Propuesta plurianual de inversión con cofinanciación europea",
        description=(
            "El borrador 2026–2032 incluye rehabilitación energética de viviendas y mejora de "
            "los sistemas de climatización. El plan completo también incluye movilidad, por "
            "lo que su importe agregado no mide la financiación de rehabilitación en Madrid."
        ),
        beneficiaries="Hogares vulnerables, según la propuesta y futura regulación.",
        requirements="Proyecto sometido a información pública. Pendiente de instrumentos de aplicación.",
        published_on=date(2026, 5, 25),
        budget_years=(2026, 2027, 2028, 2029, 2030, 2031, 2032),
        extra_sources=(
            "https://www.miteco.gob.es/es/energia/estrategia-normativa/plan-social-para-el-clima--pspc-.html",
            "https://employment-social-affairs.ec.europa.eu/policies-and-activities/funding/social-climate-fund/social-climate-fund-national-plans_en",
        ),
        english=(
            (
                "territory_label",
                "National proposal. Specific instruments for Madrid remain pending.",
            ),
            ("territorial_certainty", "No verified Madrid call or local allocation."),
            ("nature", "Multi-year investment proposal with EU co-financing"),
            (
                "description",
                "The 2026–2032 draft includes energy rehabilitation of homes and heating and cooling improvements. The total plan also covers transport and does not measure rehabilitation funding in Madrid.",
            ),
            ("beneficiaries", "Vulnerable households under the proposal and future rules."),
            (
                "requirements",
                "The draft underwent public consultation. Governing instruments are pending.",
            ),
        ),
    ),
    FundingProgram(
        identifier="BOE-A-2021-16233-PRTR-MADRID",
        name="PRTR · Rehabilitación residencial y oficinas de rehabilitación",
        authority="Comunidad de Madrid / Ministerio de Vivienda y Agenda Urbana",
        url=REGIONAL_DRAFT + "#page=42",
        status="historical",
        horizon_years=(2027,),
        territory_scope="regional",
        territory_label="Comunidad de Madrid",
        territorial_certainty="Continuidad administrativa en proyecto autonómico.",
        nature="Cierre administrativo de subvenciones europeas PRTR",
        description=(
            "El proyecto 2027 prevé justificación de oficinas (programa 2) y abono de "
            "subvenciones de edificios y viviendas (programas 3 y 4)."
        ),
        beneficiaries="Destinatarios de expedientes anteriores.",
        requirements="El seguimiento o abono pendiente no abre solicitudes ni acredita nuevas obras.",
        administrative_years=(2027,),
        extra_sources=("https://www.boe.es/eli/es/rd/2021/10/05/853/con",),
        english=(
            ("territorial_certainty", "Administrative follow-up in the regional draft."),
            ("nature", "Administrative close-out of EU recovery grants"),
            (
                "description",
                "The 2027 draft provides for checks on rehabilitation offices (program 2) and payments for buildings and homes (programs 3 and 4).",
            ),
            ("beneficiaries", "Recipients from previous rounds."),
            (
                "requirements",
                "Pending follow-up or payments create neither new applications nor evidence of new works.",
            ),
        ),
    ),
    FundingProgram(
        identifier="LIRPF-DA50-3",
        name="Deducción en IRPF por rehabilitación energética de edificios residenciales",
        authority="Estado",
        url="https://www.boe.es/buscar/act.php?id=BOE-A-2006-20764#da50",
        status="tax_incentive",
        horizon_years=(2027,),
        territory_scope="national",
        territory_label="Régimen fiscal común, aplicable en Madrid",
        territorial_certainty="Régimen fiscal general, sin asignación territorial.",
        nature="Deducción del IRPF, 60 % sobre base elegible",
        description=(
            "Obras de rehabilitación energética de edificios residenciales hasta el 31 de diciembre "
            "de 2027. Base anual máxima de 5.000 € y acumulada de 15.000 €."
        ),
        beneficiaries="Contribuyentes propietarios de viviendas en edificios de uso predominantemente residencial.",
        requirements=(
            "Certificado anterior a 2028 que acredite al menos un 30 % de reducción de energía "
            "primaria no renovable o calificación A/B. La base descuenta las subvenciones aplicables."
        ),
        published_on=date(2026, 3, 21),
        execution_years=(2027,),
        extra_sources=("https://www.boe.es/buscar/act.php?id=BOE-A-2026-6544#a36",),
        english=(
            ("territory_label", "General tax regime, applicable in Madrid"),
            ("territorial_certainty", "General tax regime with no territorial allocation."),
            ("nature", "Personal income tax deduction of 60% of eligible expenditure base"),
            (
                "description",
                "Energy rehabilitation of residential buildings through 31 December 2027. The eligible base is capped at €5,000 annually and €15,000 in total.",
            ),
            ("beneficiaries", "Taxpayers owning homes in predominantly residential buildings."),
            (
                "requirements",
                "A certificate issued before 2028 must show at least 30% less non-renewable primary energy use or a class A/B rating. Applicable grants reduce the eligible base.",
            ),
        ),
    ),
)


def funding_for_area(
    year: int | None,
    municipality: str | None = None,
    district: str | None = None,
    neighborhood: str | None = None,
) -> tuple[FundingProgram, ...]:
    """Return original programs as context, without allocating budgets to child areas."""
    if year is not None and year not in HORIZON_YEARS:
        raise ValueError(f"Unsupported funding year: {year}")
    if municipality is None and (district is not None or neighborhood is not None):
        raise ValueError("A municipality is required for submunicipal selection")
    return tuple(
        program
        for program in CATALOG
        if (year is None or year in program.horizon_years)
        and (
            municipality is None
            or not program.municipality_codes
            or municipality in program.municipality_codes
        )
        and (district is None or not program.district_codes or district in program.district_codes)
        and (
            neighborhood is None
            or not program.contextual_neighborhood_codes
            or neighborhood in program.contextual_neighborhood_codes
        )
    )
