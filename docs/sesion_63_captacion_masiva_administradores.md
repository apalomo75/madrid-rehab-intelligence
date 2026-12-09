# Sesión 63 — Captación masiva de administradores

Fecha de corte: 2 de diciembre de 2026.

## Resultado

Se creó una copia privada nueva en `data/private/session_63/master_session63.sqlite`, sin modificar S62 ni Streamlit. La adquisición utilizó tres agentes de búsqueda por separado (Madrid capital centro/norte, capital sur/este/oeste y municipios provinciales), con oleadas sucesivas; el coordinador fue el único que integró en SQLite.

| Indicador | S62 | S63 | Variación |
|---|---:|---:|---:|
| Identidades administrativas registradas | 424 | 557 | +133 |
| Identidades administrativas no enlazadas a un par de posible duplicado | — | 556 | +132 frente a S62 |
| Despachos/organizaciones | 414 | 544 | +130 |
| Profesionales individuales | 10 | 13 | +3 |
| Administradores con algún canal | 307 | 413 | +106 |
| Administradores sin canal | 117 | 144 | +27 |
| Rehabilitadores identificados | 144 | 163 | +19 |
| Rehabilitadores con algún canal | 117 | 135 | +18 |
| Comunidades canónicas con NIF H | 3.383 | 3.434 | +51 |
| Concesiones BDNS canónicas | 2.428 | 2.428 | 0 |

El catálogo S62/S63 no es un censo certificado. De las 133 nuevas identidades administrativas que quedan en S63, una está relacionada con un par de posible duplicado pendiente; 132 no están asociadas a esos pares. No se promovieron los prospectos al censo canónico: este conserva 95 administradores y 63 rehabilitadores.

De las 133 identidades administrativas nuevas, 104 tienen teléfono, correo o web; 103 no están implicadas en un candidato de duplicado. Hay 29 nuevas sin canal y se conservan como prospectos. El total S63 con canal es 413. Dos entidades anteriores se enriquecieron con información de contacto, por eso el aumento total de contactables (+106) supera las altas nuevas contactables (+104). Los canales se solapan: 393 fichas tienen teléfono, 303 correo y 376 web.

Entre los nuevos registros hay entidades de actividad actual declarada, prácticas con contacto y referencias históricas. TAINSA se conserva como pista histórica con web, pero la observación BORME de apertura de liquidación impide tratarla como despacho actualmente disponible. Se incorporaron 12 observaciones de estado BORME; dos mencionan extinción/disolución.

## Oleadas y fuentes

Se registraron 36 lotes con métricas y 31 archivos de búsqueda. Las líneas de administración abarcaron 6 lotes de capital norte, 12 de capital sur/este/oeste y 8 provinciales, además de una pasada de estado BORME. Se reexaminaron lotes conforme terminaban los agentes; no se declararon exhaustivos los barrios o municipios.

Fuentes de mayor productividad registradas por el consolidador (las altas por fuente pueden solaparse y no deben sumarse):

| Lote/fuente | Identidades nuevas enlazadas | Nuevas con canal | Nota |
|---|---:|---:|---|
| Búsqueda provincial inicial S63 | 19 | 18 | Incluye 1 enriquecimiento de entidad previa |
| Capital, lote 2 | 16 | 16 | 5 enriquecimientos y referencias D separadas |
| Búsqueda capital inicial | 10 | 10 | Consultas web y comerciales territoriales |
| Provincial, lote 2 | 10 | 10 | Algunas coincidencias se resolvieron en consolidación |
| Rehabilitadores, lote 1 | 10 | 9 | Sin obras terminadas verificadas en este lote |
| Capital norte, lote inicial | 9 | 9 | Nuevas entidades distinguibles |
| Capital norte, lote 3 | 9 | 7 | Hubo identidades ya existentes/enriquecidas |
| Rehabilitadores, lote 2 | 8 | 8 | Una coincidencia con entidad anterior |
| Provincial, lote 5 | 7 | 0 | Referencias BORME sin contacto/actividad actual confirmada |
| Provincial, lote 4 | 6 | 2 | El resto, sin canal publicado |

La búsqueda de primera parte continuó con nuevas fichas: Ageco, ADMONFIN, Administración de Fincas MM, Antolín y Bravo, Brito, Gonzalo de la Fuente, Suárez Morillo, B&A y otras. La procedencia, dirección y canal disponibles están en `reports/session_63/new_administrators.csv` y en cada observación de SQLite. La sede se registra aparte de un servicio declarado; no se asignó cartera de comunidades por cercanía.

De las fuentes con reutilización no aclarada o expresamente restringida no se copiaron directorios en bloque. Las fichas de Páginas Amarillas de una oleada quedaron fuera del catálogo hasta revisar sus términos. También se excluyeron expresamente páginas con prohibición de uso comercial, contenido ficticio y fuentes sin identidad suficientemente separable. El registro de acceso está en `reports/session_63/source_access_register.json` y `manual_source_backlog.csv`.

## Rehabilitadores

Se añadieron 19 identidades de rehabilitación/auxiliares al carril comercial (18 con algún canal); el censo canónico sigue en 63. Las especialidades declaradas y su calidad permanecen en las observaciones fuente. No se generaron relaciones nuevas de obra: el recuento de relaciones de proyecto S63 es cero; una especialidad declarada no demuestra una obra ejecutada.

## Comunidades, ayudas y expedientes

El censo canónico pasó de 3.383 a 3.434 NIF H válidos. Los 51 nuevos corresponden a 16 comunidades H de Getafe y 35 identidades H válidas del expediente ARRU de Aranjuez: 33 filas de beneficiarios aprobados y dos solicitudes excluidas con identidad comunitaria válida. Los dos solicitantes excluidos no cuentan como beneficiarios.

Se integraron como observaciones, no como nuevas concesiones BDNS:

- **Aranjuez, ARRU Las Aves:** 38 filas aprobadas (33 H válidos, un H publicado inválido y cuatro CIF E), 592 viviendas. El total oficial declarado es 2.013.482,13 €, mientras la suma transcrita de filas es 2.013.482,17 €; se mantiene la diferencia de 0,04 € sin corregir filas. Dos referencias del anexo de excluidos se conservan separadas. No se acreditaron pagos ni finalización de obras. [Orden y anexos BOCM](https://www.comunidad.madrid/sites/default/files/doc/vivienda/arrur_aranjuez_orden_concesion_bocm-20230124-12.pdf).
- **Getafe, convocatoria 2012:** 17 referencias aprobadas y obligación de pago reconocida, con 16 H y un CIF E, por 89.628,54 €. El documento no prueba transferencia bancaria ni obra finalizada.
- **Leganés, acta municipal 2006:** 35 referencias de comunidades con nombre/dirección, sin NIF. El PDF directo devolvió 403; se conservó el extracto indexado de la fuente oficial sin eludir el acceso. No se imputaron importe ni categoría de obra por ambigüedad de columnas.
- **Móstoles, ARRU Villafontana:** dos referencias de edificios beneficiarios, 51 viviendas y 260.344,52 €; no se conoce identidad jurídica comunitaria, por lo que no se suman como comunidades.
- **Fuenlabrada 2025:** se conservaron 35 filas de fuente; las 34 filas de concesión ya coincidían con observaciones canónicas S62 y la fila restante era una solicitud excluida. No hay concesiones BDNS canónicas nuevas en S63.
- **Torrejón ERRP:** 34 filas y 11.931.976,75 € estaban ya reconciliados en S62; no se duplicaron.

El fichero `new_communities.csv` contiene 129 observaciones/referencias de varias clases; no son 129 comunidades nuevas. Las 35 filas de Fuenlabrada y las de Torrejón son reconciliaciones históricas, no altas de concesión. `new_grants.csv` tampoco equivale a concesiones BDNS nuevas.

## Cobertura territorial

Los informes conservan las 179 filas municipales y los 131 barrios oficiales. Hay observaciones de oficina administrativa en 58 municipios, rehabilitadores en 25 y presencia de alguna de estas dos clases en 69. Solo se encontraron nombres municipales exactos en 36 municipios de los logs S63; otras búsquedas fueron agrupadas o territoriales y no se repartieron artificialmente.

Se registraron 72 objetivos de barrio en métricas de los agentes y 10 filas de log con coincidencia exacta de barrio; la unión asciende a 78 barrios con algún objetivo registrado. Sumando evidencia parcial previa S60/S61, 94 de los 131 barrios tienen algún registro de objetivo/investigación, no una auditoría exhaustiva. La oficina observada no implica servicio en el barrio ni comunidades administradas.

La mayor concentración de oficinas sigue en Madrid capital (286 despachos, 1 profesional individual y 42 rehabilitadores con observaciones de oficina; las filas/entidades no equivalen a comunidades gestionadas). Entre municipios, destacan Alcalá de Henares (11 despachos), Alcorcón (10), Tres Cantos (8), y Arganda del Rey, Fuenlabrada, Getafe, Móstoles y Pinto (7 cada uno). La tabla completa incluye municipios sin registros, sin convertir esa ausencia en inexistencia.

## Calidad, reconciliación y validación

- Se fusionaron dos representaciones S63 duplicadas de Administración de Fincas del Amo Ruiz en la identidad S62, porque compartían denominación legal distintiva, aviso BORME y dirección. Las observaciones fuente se preservaron en `session63_identity_merge_audit`; el NIF encontrado en una fuente se conserva en raw y no se promovió al resumen canónico sin una verificación independiente.
- Los 413 pares pendientes de posible duplicidad se mantienen; no se fusionaron por similitud genérica.
- Hay 34 referencias D generadas por S63 en el carril de referencias pendientes. Otras referencias de directorios cuya reutilización no pudo establecerse siguen solo en los archivos privados de adquisición/revisión, no se promovieron a empresa única.
- `integrity_check`: `ok`; `foreign_key_check`: vacío.
- Pruebas focalizadas S63 y regresión de catálogo S62: 12 pruebas aprobadas.
- Ruff check aprobado; formato aplicado y luego comprobado.
- Los ficheros privados de adquisición/base y reportes con contactos están fuera de Git y con permisos locales restringidos.
- No se ejecutó Streamlit ni Playwright; no hubo cambios de interfaz.

## Artefactos y siguiente lote

La base S63 y los JSON de adquisición están bajo `data/private/session_63/`. Las métricas, la lista de entidades, la productividad por fuente, la cobertura por municipio/barrio, el backlog manual y la cola S64 están en `reports/session_63/`.

Mayor rendimiento pendiente: solicitar a **ADMIFIN** un CSV/API autorizado y delimitado a administradores de Madrid; solicitar a **Oficina Verde** un directorio autorizado de empresas miembro; resolver permisos/licencia de CAFMadrid, PresidenteDeLaComunidad, Brekiadata, ANERR/ANETVA, Soicar y directorios municipales; y continuar con barrios sin objetivo exacto y municipios sin fila de búsqueda exacta. La cola no implica que esos territorios carezcan de profesionales.

Fuentes que requieren revisión manual: [ADMIFIN 2026](https://www.admifin.es/guia_2026/ADMIFIN_2026_completo.pdf), [red de entidades colaboradoras de Oficina Verde](https://www.madrid.es/portales/munimadrid/es/Inicio/Vivienda-urbanismo-y-obras/Vivienda/Oficina-verde/Entidades-colaboradoras/), [Soicar](https://soicar.com/administradores-de-fincas-c425/comunidad-de-madrid-r33/), además de las fuentes identificadas como restringidas en el registro de acceso. No se compraron datos, crearon cuentas ni realizaron contactos externos.
