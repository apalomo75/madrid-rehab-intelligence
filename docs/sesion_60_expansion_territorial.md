# Sesión 60 — Expansión territorial y captación comercial

**Fecha de comprobación:** 2 de diciembre de 2026  
**Base de origen:** `data/private/session_59/master_session59.sqlite`  
**Base S60:** `data/private/session_60/master_session60.sqlite`  
**Ámbito:** adquisición privada y trazable. No se modificó Streamlit ni la aplicación pública.

## Resultado consolidado

La base S60 preserva S59 y añade carriles de observaciones para profesionales, referencias comunitarias, eventos de ayuda y actividad de búsqueda. Las entidades nuevas no se promovieron automáticamente a las tablas canónicas de profesionales.

| Indicador | S59 | Altas netas/observaciones S60 | Estado S60 |
|---|---:|---:|---:|
| Administradores canónicos | 95 | 0 promociones canónicas | 95 |
| Despachos administrativos nuevos con identidad distinguible | — | 57 observaciones únicas | 57 en carril S60 |
| Profesionales individuales de administración nuevos | — | 1 | 1 en carril S60 |
| Administradores nuevos con algún contacto | — | 58 | 58; 54 teléfono, 40 correo, 52 web |
| Rehabilitadores canónicos (`role=contractor`) | 63 | 0 promociones canónicas | 63 |
| Candidatos nuevos de rehabilitación | — | 8 | 8 con al menos un canal; 2 A, 5 B, 1 C |
| Comunidades con NIF H | 2.686 | +697 | 3.383 |
| Beneficiarios H únicos en resoluciones/observaciones de concesión S60 | — | 728 | 665 NIF no presentes en S59 |
| Concesiones BDNS canónicas | 2.428 | 0 | 2.428; no se ejecutaron consultas BDNS nuevas |
| Observaciones municipales de concesión con resolución/dataset final | — | 737 | 737; separadas de BDNS |
| Observación municipal provisional | — | 1 | 1 propuesta provisional, no concesión firme |
| Referencias comunitarias documentales | — | 171 | Incluye solicitudes excluidas; no equivale a 171 comunidades nuevas |

### Administradores

Los 58 perfiles nuevos con identidad distinguible se componen de **57 despachos y 1 profesional individual**. Todos tienen al menos un canal publicado: teléfono en 54, correo en 40 y web en 52 (los canales se solapan). Evidencia: 45 nivel A, 9 nivel B y 4 nivel C. El nivel mide soporte/identificación, no probabilidad comercial.

Se capturaron cinco coincidencias por identificador fuerte con entidades ya observadas en la base anterior; se conservaron como observaciones enlazadas, sin sobrescribir ni fusionar los datos existentes. Tres referencias quedaron pendientes de resolver y no se contabilizan como empresas nuevas.

**La tabla canónica sigue en 95 administradores.** Las 58 altas se conservan en `session60_professional_observation`, preparadas para revisión/promotion futura.

### Rehabilitadores

Se añadieron ocho candidatos comerciales, separados del censo canónico de 63 empresas. Los ocho tienen canal profesional. Siete cuentan con actividad residencial o dirigida a comunidades declarada en páginas empresariales; un registro se conserva en nivel C porque no se acreditó actividad residencial con comunidades. Las especialidades declaradas incluyen rehabilitación integral, fachadas, cubiertas, aislamiento/SATE, impermeabilización, accesibilidad, eficiencia energética y refuerzo estructural. La sesión no documentó obras terminadas nuevas; las declaraciones de servicios no se presentan como obras ejecutadas.

### Comunidades y ayudas

Se integraron **697 NIF H únicos nuevos** en la tabla de comunidades. De ellos, 665 aparecen como beneficiarios en fuentes S60 con resolución/listado de concesión; los 32 restantes proceden de referencias de solicitantes excluidos o procedimientos provisionales y no se presentan como ayudas concedidas. Las fuentes S60 reúnen 728 beneficiarios H distintos; algunos ya existían en S59.

La descarga estructurada del Ayuntamiento de Madrid examinó **10.911 filas brutas de 2017 y 2018** y seleccionó 608 observaciones compatibles con ayudas residenciales a comunidades, con 602 NIF H únicos y 550 nuevas comunidades frente a S59. El dataset atribuye concesiones, pero las filas no incluyen domicilio de actuación, barrio, parcela, pago ni final de obra. Su ubicación se registra solo al nivel del ámbito municipal de la convocatoria.

Las resoluciones de Torrejón, Alcorcón y Fuenlabrada aportaron otras observaciones. En total, **129 de las 737 observaciones de concesión tienen una dirección documentada** y ninguna tiene referencia catastral incorporada en esta adquisición. Dirección publicada no equivale a parcela confirmada.

Las 737 observaciones no son 737 concesiones BDNS nuevas ni se suman a las 2.428 canónicas. Se comprobó duplicidad exacta por NIF+importe+fecha frente a S59 y entre las fuentes S60: no aparecieron coincidencias exactas completas. Esta comprobación no descarta equivalencias administrativas con identificadores distintos. No se infirieron pagos ni obras finalizadas.

Fuentes oficiales de resolución: [Torrejón, acta JGL 13/10/2026](https://fiestasbackend.ayto-torrejon.es/sites/default/files/2026-10/63.-%20ACTA%20JGL%2013.10.2026%20ORD.PDF); [Alcorcón, Orden BOCM 157/2023](https://www.bocm.es/boletin/CM_Orden_BOCM/2023/03/08/BOCM-20230308-19.PDF); [Fuenlabrada, resolución 2025](https://www.ayto-fuenlabrada.es/documents/36561/1321797/61.6%2BPublicaciones%2BJGL%2B251219.report.pdf/4f31ffaa-3acc-4f85-42ca-1494ad88e68e?t=1766409688307), [2024](https://www.ayto-fuenlabrada.es/documents/36561/985587/26.%2BPublicaciones%2BJGL%2B241220.report.pdf/100f4995-2db3-9457-7d34-db6e0e9b0764?t=1735551151871) y [2023](https://transparencia.ayto-fuenlabrada.es/wp-content/uploads/2024/01/231229-ACTA-JGL.pdf#page=177).

## Cobertura territorial

La cobertura territorial de referencia conserva **179 municipios, 21 distritos y 131 barrios oficiales**. Los logs S60 documentan búsquedas en 43 municipios; en 33 se capturó al menos una nueva oficina administrativa, y en 3 una oficina de rehabilitador. Se encontraron oficinas administrativas nuevas en 33 municipios y áreas de servicio declaradas para otros municipios, que se mantienen separadas de la ubicación de oficina.

En Madrid capital se registró actividad de búsqueda parcial en 33 de los 131 barrios; dos barrios contienen oficinas nuevas documentadas. La búsqueda se organizó por distritos y agrupaciones de barrios, no constituye un barrido exhaustivo de cada barrio.

Municipios con más nuevas oficinas administrativas observadas:

| Municipio | Despachos/perfiles nuevos con oficina localizada |
|---|---:|
| Madrid | 11 |
| Ciempozuelos | 5 |
| Alcalá de Henares | 3 |
| Arroyomolinos | 3 |
| Alpedrete, Colmenarejo, Daganzo de Arriba, El Escorial, Navalcarnero, Rivas-Vaciamadrid, Torrejón de Ardoz, Torrejón de la Calzada, Velilla de San Antonio y Villanueva del Pardillo | 2 cada uno |

El archivo municipal incluye las 179 filas y marca investigación parcial, previa, pendiente o con resultados. **La ausencia de S60 en 136 municipios no significa que no haya administradores.** Los ámbitos de servicio declarados no se usan como oficinas ni como prueba de una comunidad gestionada.

## Productividad y fuentes

| Fuente/lote | Datos brutos | Registros relevantes | Altas netas principales | Calidad/limitación |
|---|---:|---:|---:|---|
| Datos abiertos de subvenciones Madrid 2017–2018 | 10.911 filas | 608 concesiones residenciales a comunidades | 550 NIF H nuevos | CSV oficial, CC BY 4.0; sin dirección de actuación |
| Administradores — norte metropolitano | 16 perfiles | 16 | 16 identidades administrativas | Fuentes mixtas; cobertura parcial de 15 municipios |
| Administradores — sur metropolitano | 16 perfiles | 16 | 16 | 14 municipios con nuevas oficinas; 3 candidatos conocidos no incorporados |
| Administradores — siguiente nivel territorial | 18 observaciones | 15 identidades, 3 referencias | 15, incluido 1 profesional individual | 17 municipios examinados parcialmente; 15 observaciones con canal |
| Administradores — barrios/distritos capital | 12 observaciones | 9 identidades nuevas, 1 coincidencia fuerte, 2 referencias | 9 netas | Búsqueda parcial; oficinas no atribuidas a barrios por proximidad |
| Administradores — seguimiento capital | 4 perfiles | 2 identidades nuevas, 2 coincidencias | 2 netas | Búsqueda parcial por distrito |
| Alcorcón ARRUR 2023 | 55 filas | 35 concesiones y 20 solicitudes excluidas | 35 nuevos NIF H adjudicatarios | BOCM; no verifica pago ni final de obra |
| Fuenlabrada accesibilidad 2023–2025 | 75 filas | 66 concesiones, 9 excluidas | 58 NIF H nuevos únicos entre concesiones | Actas municipales; no verifica pago ni obra terminada |
| Torrejón ascensores 2026 | 38 referencias | 29 aprobadas (27 H, 2 E), 9 excluidas | 22 NIF H nuevos adjudicatarios | Acta JGL; mención de crédito 2027 no abre nueva solicitud |
| Rehabilitadores — sitios y referencias sectoriales | 8 perfiles | 8 candidatos | 8 | 7 con actividad residencial/comunitaria declarada; 1 nivel C |

Las métricas por fuente, filas de adquisición, direcciones y detalles están en los informes privados de `reports/session_60/`.

### Fuentes con acceso pendiente

El registro de acceso agrega fuentes S59 y S60 y sus condiciones conocidas. Persisten bloqueadas o pendientes de autorización/exportación:

- **CAFMadrid:** directorio colegial; adquirir condiciones de exportación/API o autorización escrita antes de una extracción estructurada.
- **PresidenteDeLaComunidad:** el volumen declarado de 3.432 entradas no equivale a despachos únicos; solicitar exportación autorizada o términos de uso.
- **Brekiadata:** solicitar muestra y licencia/condiciones de uso; no se compró ni descargó una base de pago.
- **ANERR y ANETVA:** confirmar exportación de asociados y reutilización; no se hizo extracción masiva.
- **Algunas resoluciones autonómicas/municipales históricas:** los PDFs son públicos, pero la licencia de reutilización no está confirmada; se mantienen en uso privado y con atribución.

La fuente de mayor crecimiento de comunidades fue el CSV abierto municipal. Para administradores, los sitios empresariales de primera parte y búsquedas por municipio aportaron el mayor número de entidades nuevas con contacto. Los directorios restringidos no se eludieron.

## Sistema de adquisición y calidad

El tracker S60 preserva el catálogo territorial y ahora incluye **78 lotes de búsqueda**, asociados a 11 fuentes. Se registran 43 municipios, 12 distritos, 1 ámbito regional y 2 ámbitos agrupados no administrativos. En 69 lotes el volumen bruto no era medible y permanece nulo; no se sustituyó por cero. Las búsquedas parciales guardan su fila original como checkpoint y no se consideran cobertura exhaustiva.

Deduplicación profesional: CIF/dominio y claves fuertes; cinco matches se mantienen como observaciones enlazadas. Las coincidencias débiles no se fusionan automáticamente. Las bases S59 y S60 conservan roles canónicos, prospectos y observaciones separados.

Los contactos profesionales y los PDFs de resoluciones se guardan en rutas privadas ignoradas por Git. La presencia pública de un contacto no resuelve por sí sola el permiso para publicación o redistribución; cualquier uso externo requiere revisión de finalidad y términos.

## Pruebas y validación

- Ruff en los módulos S60 y sus pruebas: **correcto**.
- 12 pruebas focalizadas S59/S60 (adquisición, importación, deduplicación, fechas y admisión parcial): **correctas**.
- `PRAGMA integrity_check` en S60: `ok`; `PRAGMA foreign_key_check`: sin filas.
- Comprobación reproducible: 95 administradores canónicos y 63 contratistas canónicos se conservan; comunidades H 2.686 → 3.383; concesiones BDNS 2.428 → 2.428.
- Cobertura CSV: 179 municipios y 131 barrios; source register con 48 entradas entre fuentes nuevas, heredadas y acciones manuales.
- Datos S60 en `data/` y reportes en `reports/`: ignorados por Git. No se ejecutó Streamlit ni Playwright.
- No existe `tests/test_session59_master.py`; se ejecutó el conjunto de pruebas `test_session59_acquisition.py`.

## Archivos

- Nueva base privada: `data/private/session_60/master_session60.sqlite`.
- Tracker: `data/private/session_60/acquisition_tracker.sqlite`.
- Adquisición estructurada: `data/private/session_60/acquisition/`.
- Módulos: `session60_acquisition.py`, `session60_master.py`, `session60_open_grants.py`, `session60_reports.py`.
- Pruebas: `test_session60_acquisition.py`, `test_session60_master.py`.
- Informes: `before_after_metrics.json`, `source_productivity.csv`, `acquisition_productivity.csv`, `municipality_coverage.csv`, `madrid_neighborhood_coverage.csv`, `new_administrators.csv`, `new_rehabilitators.csv`, `new_communities.csv`, `new_grants.csv`, `source_access_register.json`.

## Próximo lote recomendado — S61

1. Continuar administradores en municipios metropolitanos grandes con poca adquisición S60: ampliar Getafe, Leganés, Alcorcón, Móstoles, Fuenlabrada, Parla, Valdemoro, Pinto, Coslada y San Fernando con fuentes municipales y páginas empresariales adicionales.
2. Completar consultas por barrio en Madrid capital, primero los 98 barrios sin lote registrado, diferenciando búsqueda realizada de oficina o servicio acreditado.
3. Mantener el barrido a los 179 municipios y priorizar los 136 sin log S60, empezando por municipios de mayor población y vivienda colectiva.
4. Buscar resoluciones residenciales oficiales de más municipios y ejercicios no procesados; priorizar anexos con dirección/NIF y términos de reutilización claros.
5. En una fase posterior, reconciliar las 129 direcciones de concesiones con Catastro mediante cruces documentales y conservar candidatas sin promoverlas a parcelas confirmadas.
