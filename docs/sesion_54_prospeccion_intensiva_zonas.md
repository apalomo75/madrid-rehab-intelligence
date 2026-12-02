# Sesión 54 — Prospección intensiva por zonas prioritarias

**Corte:** 2026-12-02. Investigación comercial privada sobre las zonas S52. No se modificó Streamlit, no se consultó BDNS, no se descargó Catastro y no se accedió a sistemas de UCI. La base S53 se conservó y se usó como solo lectura; la salida es una copia nueva.

## Crecimiento consolidado S53 → S54

| Indicador | S53 | S54 | Cambio |
|---|---:|---:|---:|
| Perfiles profesionales con rol administrador | 79 | 94 | +15 |
| Despachos normalizados (`administrator_desk`) | 71 | 85 | +14 |
| Profesionales individuales nuevos, fuera del censo de despachos | — | 1 | +1 |
| Perfiles de contratista/rehabilitador | 60 | 63 | +3 |
| Comunidades con NIF H | 2.633 | 2.634 | +1 |
| NIF con concesión en el anexo BOAM revisado | 2 existentes | 3 | +1 nuevo |
| Concesiones de ese anexo | — | 3 por 118.818,08 € | 3 observaciones |
| Relaciones administrador–comunidad confirmadas nuevas | — | 0 | 0 |

Las cifras distinguen perfiles de despachos: el profesional colegiado Fernando Lago/Finca Fácil se conserva como perfil individual, no como una empresa con despacho normalizado. Quince perfiles nuevos de administrador tienen web; 15 publican teléfono y 13 correo empresarial/profesional. Entre los tres nuevos rehabilitadores, los tres tienen web, teléfono y correo; dos tienen CIF documentado y el tercero publica su denominación, pero no se obtuvo CIF.

Los cinco lotes produjeron **54 observaciones brutas**. Se deduplicaron **3 filas exactas** del mismo anexo BOAM por NIF, expediente y URL; quedaron 51 observaciones fuente. Se incorporaron 18 perfiles nuevos al directorio canónico (15 administradores y 3 rehabilitadores), se asociaron 6 observaciones de enriquecimiento a entidades existentes y se mantuvieron 14 registros candidatos (10 identidades profesionales o territoriales y 4 observaciones de obra/candidato, según las unidades de las tablas; el conteo auditable está en `reports/session_54/metrics.json`). Los candidatos no se cuentan como altas.

## Resultado por zona

| Zona o ámbito según fuente | Administradores S54 | Rehabilitadores | Comunidades/obras y calidad |
|---|---|---|---|
| Orcasitas | Avancity declara servicio en Orcasitas; no acredita comunidades gestionadas. Gestrad ya constaba en S53. | Sin empresa privada nueva con obra verificada en esta zona. Renovamos Madrid se enriquece con el reportaje sobre 90 de 107 bloques renovados/beneficiados; no identifica portal ni recepción de cada obra. | BOAM: comunidad Segura 2, NIF H79225108, concesión 55.000 €. EMVS exp. 058/2026 es adecuación de entorno/pavimentación, no rehabilitación privada residencial. |
| Meseta de Orcasitas | Sin nueva relación territorial de administrador confirmada. | Sin nueva empresa privada con obra localizada. | BOAM: Plaza Mil de Delegados 8, NIF H79564787, 39.818,08 €; Plaza Solidaridad 10, NIF H79827234, 24.000 €. El último NIF es el único nuevo. Direcciones publicadas sin parcela catastral. |
| San Cristóbal de los Ángeles | Avancity declara servicio; Gestrad ya constaba en S53. | No se añade nueva empresa con obra residencial comprobada. KALAM ya era referencia S53; no se volvió a contar como alta. | No se confirmó relación administrador–comunidad. |
| Carabanchel (escala de distrito salvo fuente más precisa) | 5 despachos nuevos con identidad/contacto y oficina o servicio publicado: Abascal, Corcho, Fincas Merino, Morillas y Q R Gestión. “Administraciones Prieto” queda candidata por posible coincidencia nominal con Prieto Jimeno de S53 y por página directa no accesible en la revisión. | Alexsa Soluciones Constructivas declara rehabilitación comunitaria/SATE. M. DISTRICT declara especialidades, pero sus obras concretas siguen candidatas. | Intervención municipal en Azcoitia 24 describe SATE y ascensores con 18 vecinos; no publica NIF ni contratista atribuible. No se creó relación comunidad–empresa. |
| Aluche / Latina / Puerto Chico | No se añadió una relación nueva y específica de barrio. | Sin alta nueva de rehabilitador con obra residencial independiente acreditada en estas subzonas. | Ureka/GTC y las actuaciones EMVS permanecen como iniciativa o regeneración de espacio público. No equivalen a contratos privados de comunidades. Tres casos de M. DISTRICT son autodeclarados y quedan candidatos (sin comunidad contratante, fecha o corroboración independiente). |
| Poblado Dirigido de Fuencarral-Santa Ana | Ningún despacho con servicio/cartera en perímetro exacto confirmado; LPM es candidato general Fuencarral. | Sin nuevo rehabilitador residencial. LICUAS aparece adjudicataria de obra de pavimentación/entorno EMVS, no de rehabilitación privada de edificios. | La ejecución pública del ERRP se conserva con el perímetro descrito; el avance general no prueba terminación de ese contrato individual. |
| Valverde | AGESCO declara servicio para Valverde. C3L/J&A declaran un ámbito compuesto Las Tablas/Valverde, que se mantiene sin repartir a barrios. Gestrad ya constaba en S53. | Reformas Prime queda candidato: especialidad/territorio autodeclarados, sin CIF u obra verificable. | 5 NIF comunitarios con parcela confirmada ya estaban en S53; S54 no añade NIF ni parcela en Valverde. |
| Pilar | Dos despachos nuevos declaran servicio en Pilar: Admitablas y C3L. Gestrad y Heredero ya constaban en S53; la web de Gestrad dice “Del Pilar”, alias cuya equivalencia oficial sigue pendiente. | Sin alta nueva ni obra documentada específica. | No hay comunidades del conjunto S53 vinculadas a parcela en este barrio. Pilar es código oficial 084; no se utilizó 062 (Cuatro Caminos). |
| Las Tablas | Dos oficinas nuevas localizadas (Admitablas e IAMP) y declaraciones de servicio de C3L/J&A; oficina Las Tablas se conserva separada de Valverde. | Ninguna alta nueva específica. | No se asignó cartera de comunidades. |
| San Blas-Canillejas / Moratalaz | 4 nuevos perfiles: Communitas, SJ Asesores, LOMUG y Finca Fácil. Los tres primeros publican oficina en el distrito/Las Rosas; Finca Fácil (colegiado 11614) declara cobertura de ambos distritos y de los 21 distritos madrileños. No se infiere presencia en Amposta. | Ninguna nueva empresa para los barrios del este. | No se hallaron NIF o relaciones de administrador–comunidad nuevos. |
| Fontarrón / Moratalaz | Sin nueva relación de administrador localizada en el barrio. | Sin nueva alta empresarial: se añadieron trabajos de firmas que ya estaban en S53. | Renovamos documenta Arroyo Fontarrón 19 y Hacienda de Pavones 45–47; finalización autodeclarada, sin acta de recepción/NIF. SERYMA tiene caso de éxito ANERR en Avenida de Moratalaz 17–19 (2018), sin NIF de comunidad. No se asigna automáticamente a un barrio oficial cuando la dirección está solo en distrito. |
| Amposta / Vinateros | Sin nueva oficina/servicio en esos barrios; los directorios candidatos no se promueven. | Sin nueva empresa ni obra confirmada específicamente allí. | Las 4 comunidades de Vinateros, 3 de Fontarrón y 1 de Amposta son hallazgos S53 con parcela confirmada; no son nuevas relaciones S54 ni prueba de necesidad pendiente. |
| Villaverde (distrito) | No se asignan las oficinas de otros barrios del distrito a San Cristóbal. | Rosfer Fachadas SL añade una oficina en Villaverde Alto, CIF B86403326; esto no acredita por sí solo obras en los barrios objetivos. M. DISTRICT declara servicio a nivel de Usera, no trabajo localizado en San Cristóbal. | PADECASA y LICUAS solo se incluyen como adjudicatarios de obras públicas de entorno cuando corresponde; no como rehabilitadores residenciales. |

La cobertura territorial solicitada no equivale a cobertura total del distrito: se conservaron las etiquetas de servicio tal como las publican las fuentes, incluyendo “distrito”, zonas compuestas y perímetros ERRP. Ninguna dirección se asignó a una comunidad por proximidad.

## Empresas y contactos nuevos

**Administradores (14 despachos y 1 perfil individual):** Avancity, Abascal, Administraciones C3L, Administraciones Corcho, Admitablas, AGESCO, Communitas, Finca Fácil/Fernando Lago, Fincas Merino, IAMP, J&A Asociados, LOMUG, Morillas y Asociados, Q R Gestión y SJ Administración de Fincas. El listado privado contiene contacto, domicilio, URL y afirmación de territorio por registro.

**Rehabilitadores (3):** Alexsa Soluciones Constructivas, M. DISTRICT/MAGNALTERIA DISTRICT SL (CIF B19940592) y Rosfer Fachadas SL (CIF B86403326). La identidad y el contacto de M. DISTRICT se conservan; las tres obras de su web no se presentan como trabajos independientes confirmados. Grupo SATE y Reformas Prime siguen candidatos por falta de confirmación suficiente de razón social/actividad ejecutada.

## Comunidades, concesiones y relaciones

El anexo BOAM del Plan Transforma tu Barrio registra tres concesiones en Poblado Dirigido de Orcasitas/Meseta por un total de **118.818,08 €**: H79225108 (55.000 €), H79564787 (39.818,08 €) y H79827234 (24.000 €). El anexo acredita beneficiario, dirección publicada, expediente e importe; no acredita parcela, pago, finalización ni administrador/contratista. [Anexo oficial BOAM](https://sede.madrid.es/UnidadesDescentralizadas/ViviendaWeb/FRTPLANTRANSFORMATUBARRIO2023/Ficheros/BOAM-Anuncio5denoviembrede2024.pdf).

El NIF H79827234 se añadió a la tabla de comunidades. No se fabricó relación con Catastro: las tres direcciones siguen como observaciones de concesión, no como parcelas. Total relaciones administrador–comunidad confirmadas incorporadas: **0**. Tres duplicados exactos del anexo encontrados entre agentes se deduplicaron.

## Fuentes y accesos pendientes

Se explotaron páginas oficiales de despachos, fuentes empresariales, un caso de éxito de ANERR, comunicaciones municipales/EMVS y el anexo BOAM. Los registros de fuentes con volumen elevado que necesitan gestión manual heredados de S53 se conservan en `reports/session_54/source_access_register.json`: CAFMadrid (solicitar exportación/licencia), PresidenteDeLaComunidad (pedir CSV/JSON y permiso de uso interno) y Brekiadata (pedir muestra, procedencia y licencia; no se compró nada). SATERMA se excluyó como contratista: su aviso legal describe intermediación, no ejecución. No se crearon cuentas ni se contactó a empresas.

Los registros privados no se deben redistribuir como directorio público: no se confirmó licencia colectiva de las fuentes comerciales. Cada agente guardó los lotes, métricas y fuentes bajo `data/private/session_54/<zona>/`.

## Validación y archivos

- Módulo de consolidación: `src/madrid_rehab/session54_master.py`.
- Pruebas focalizadas: `tests/test_session54_master.py` — 5 pasaron. Cubren deduplicación, candidatos, colisión débil de nombre, oficina y concesión sin parcela/relación admin.
- Ruff check: aprobado sobre módulo y prueba S54.
- SQLite nueva `data/private/session_54/master_session54.sqlite`: `quick_check=ok`, 0 infracciones de claves foráneas.
- 54 observaciones brutas, 51 tras deduplicación exacta; 14 registros candidatos separados de los profesionales integrados.
- No se ejecutó Streamlit/Playwright; no hubo commit, push ni despliegue.

Salidas solicitadas:
- `reports/session_54/territorial_acquisition.csv`
- `reports/session_54/source_access_register.json`
- `reports/session_54/metrics.json`
- `data/private/session_54/professionals.json`
- `data/private/session_54/relationships.json`
- `data/private/session_54/master_session54.sqlite`

La siguiente comprobación de más valor es verificar manualmente a Administraciones Prieto frente a Prieto Jimeno, pedir identificación del contratista de Azcoitia 24 y confirmar certificados/actas de recepción en los proyectos de SATE antes de promocionarlos como obra terminada.
