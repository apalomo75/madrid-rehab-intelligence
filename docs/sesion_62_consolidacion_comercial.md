# Sesión 62 — Consolidación comercial global

**Fecha de corte:** 2 de diciembre de 2026  
**Base de origen:** `data/private/session_61/master_session61.sqlite`  
**Base S62:** `data/private/session_62/master_session62.sqlite`

## Resultado

Se creó un catálogo privado deduplicado por identificadores fuertes, manteniendo separadas las entidades canónicas, las identificaciones comerciales incompletas, las oficinas, las personas y las referencias pendientes. El catálogo no cambia el censo canónico ni la aplicación Streamlit.

| Indicador | S61, con las reglas de consolidación S62 | S62 | Variación S62 |
|---|---:|---:|---:|
| Identidades de administrador, incluidos profesionales individuales | 405 (398 organizaciones/despachos + 7 personas) | 424 (414 organizaciones/despachos + 10 personas) | +19 (+16 + 3) |
| Administradores con algún teléfono, correo o web | 290 | 307 | +17 |
| Administradores sin canal de contacto | 115 | 117 | +2 |
| Perfiles canónicos de administrador | 95 | 95 | 0 |
| Despachos en el registro canónico | 86 | 86 | 0 |
| Identidades de rehabilitación | 131 | 144 | +13 |
| Rehabilitadores con algún canal | 105 | 117 | +12 |
| Rehabilitadores sin canal | 26 | 27 | +1 |
| Perfiles canónicos de rehabilitador | 63 | 63 | 0 |
| Comunidades canónicas con NIF H | 3.383 | 3.383 | 0 |
| Concesiones BDNS canónicas | 2.428 | 2.428 | 0 |
| Observaciones de oficina | 677 | 723 | +46 |
| Pares de posible duplicado sin resolver | 412 | 412 | 0 |
| Referencias ambiguas pendientes | 295 | 296 | +1 |

Las 424 y 144 son identidades distintas tras aplicar reglas reproducibles (CIF, dominio corporativo, referencia explícita o nombre completo con dirección y municipio). **No son un censo certificado de empresas únicas:** siguen pendientes 412 pares candidatos a duplicado por nombre, 384 de administradores y 28 de rehabilitadores. No se fusionaron por similitud débil. Los 95/63 son los perfiles canónicos previos y no se promovieron candidatos a canónicos.

## Adquisición comercial S62

### Administradores

- **19 identidades netas nuevas:** 16 organizaciones/despachos y 3 profesionales individuales.
- **17 tienen algún canal publicado**; en 10 la evidencia del canal está en nivel A/B y en las otras 7 la evidencia comercial queda en nivel inferior o pendiente. Dos nuevas referencias no tienen canal.
- Las búsquedas de municipios metropolitanos examinaron 15 municipios: Aranjuez, Navalcarnero, Torrejón de Ardoz, Rivas-Vaciamadrid, Valdemoro, Tres Cantos, Colmenar Viejo, Arganda del Rey, Móstoles, Alcalá de Henares, Getafe, Leganés, Coslada, Alcorcón y Fuenlabrada. Hubo 20 observaciones, de las que 11 reobservaron identidades previas.
- La búsqueda de Madrid capital añadió 12 referencias distinguibles; tras deduplicar con el lote metropolitano y los históricos, 10 cuentan como nuevas y 2 enriquecen registros ya existentes. Ocho tienen algún canal; dos se conservan sin canal.
- Los dos lotes aportaron 32 observaciones y 19 identidades nuevas en conjunto. La fuente y evidencia de cada registro permanecen en `new_entities.csv` y `unique_administrators.csv`.

### Rehabilitadores

- **13 identidades netas nuevas**, 12 con al menos un canal publicado; 7 tienen contacto con evidencia A/B y 5 quedan como prospectos/contactos de menor evidencia. Una identidad no tiene canal.
- Se incorporaron 16 observaciones de los dos lotes; 3 observaciones adicionales se reconciliaron con identidades descubiertas en el otro lote, sin contarlas otra vez.
- Cuatro observaciones de proyecto se añadieron en S62: tres de actividad residencial declarada y una instalación fotovoltaica que no se clasifica como rehabilitación residencial. Entre las residenciales hay una obra que la empresa informa como ejecutada en 2019/2020, una actuación indicada como pendiente de inicio y otra con fase no clara. No se verificó independientemente la finalización.
- No se añadió una relación confirmada rehabilitador–comunidad; los proyectos se conservan como observaciones con fuente.

## Comunidades, concesiones y ayudas

- El canon conserva **3.383 comunidades NIF H**. S62 añade en carril separado **123 observaciones documentales**, sin alterar el canon: 99 observaciones de concesión ERRP/SNPSAP, 17 filas de beneficiarios ARRUR y 7 referencias de solicitudes excluidas.
- Hay **109 NIF H distintos nuevos respecto a S61** en las observaciones (incluidos solicitantes excluidos); 108 aparecen en evidencia de concesión/beneficiario y uno solo en una lista de excluidos. El total acumulado de identidades H distintas entre canon y referencias S61/S62 es **3.529**. Esta cifra no equivale a 3.529 comunidades beneficiarias ni a 3.529 comunidades canónicas.
- Las 99 concesiones ERRP tienen identificadores distintos que no estaban en los 2.428 IDs canónicos S61 según las tres comprobaciones de formato realizadas. Las 17 filas ARRUR corresponden a 16 NIF H distintos; no se incorporan como 17 comunidades distintas.
- Se encontraron 116 observaciones de ayuda/beneficiario en el archivo de salida (99 ERRP + 17 ARRUR). Las 7 exclusiones se mantienen como referencias, no como concesiones. Los estados de pago y obras siguen como **no confirmados**. No se agregaron importes entre programas ni se atribuyeron parcelas.
- Los 318 expedientes del listado de accesibilidad 2025 y las 55 filas ARRUR de Alcorcón fueron reconciliados como ya representados en S61 y no se volvieron a importar.
- Los documentos SNPSAP se conservan con restricción de análisis interno y revisión legal pendiente antes de redistribución; el BOCM ARRUR también requiere revisar condiciones para reutilización pública.

## Cobertura territorial

- Hay observaciones de sede/oficina para **55 municipios**. La lista completa de 179 municipios está en `municipality_coverage_cumulative.csv`; que una fila no tenga entidad no demuestra ausencia de profesionales.
- El estado acumulado de S61 registra alguna exploración para 56 de los 179 municipios y 123 como aún no examinados; S62 añade lotes de búsqueda para 15 municipios metropolitanos y Madrid. Son estados de planificación y no una cobertura exhaustiva de cada municipio.
- El inventario de barrios marca 33 con exploración parcial previa y 98 sin investigación registrada a escala de barrio. Madrid capital tuvo ocho búsquedas por distrito/zona (Carabanchel, Ciudad Lineal, Latina, Puente de Vallecas, Tetuán, Usera, Villaverde y una búsqueda amplia de Madrid/servicios). **No se hizo una búsqueda dedicada nueva en los 131 barrios**; la tabla conserva este límite y no deriva actividad de la proximidad de oficina.
- Las sedes, los servicios declarados y las obras documentadas son tipos de evidencia distintos. Los recuentos municipales de oficinas no representan cartera de comunidades gestionadas ni cobertura de servicio.
- Entre los municipios con más entidades de oficina observadas figuran Madrid, Alcalá de Henares, Alcorcón, Getafe, Tres Cantos, Fuenlabrada, Navalcarnero, Parla, Arganda del Rey y Torrejón de Ardoz. Los recuentos completos y las definiciones están en `commercial_universe_before_after.json`.

## Consolidación histórica y modelo

El inventario en `historical_source_inventory.csv` enumera las tablas históricas S61 y los archivos de adquisición de sesiones previas que se conservaron. Se reconciliaron las tablas profesionales, prospectos y observaciones de S61 con los artefactos históricos S45–S60 disponibles; la presencia de un fichero no se contó por sí sola como entidad. La capa nueva conserva 974 vínculos entidad–fuente, 723 observaciones de oficina, 296 referencias pendientes y 412 pares para revisión.

Las tablas nuevas `commercial_entity*`, `commercial_identity_candidate` y `commercial_reference_pending` están separadas del canon anterior. Se preservan valores y contactos alternativos con su procedencia; las personas individuales no se fusionan por compartir la web de un despacho. Las ayudas nuevas viven en `session62_community_reference` y `session62_award_observation`, separadas de `community` y `grant_event`.

## Fuentes y limitaciones

- **Más productivas en altas profesionales:** webs empresariales de primera parte y búsquedas por territorio; las búsquedas metropolitanas y capital aportaron 19 administradores netos. El detalle por fuente aparece en `source_productivity.csv`.
- **Comunidades/ayudas:** anexos ERRP enlazados por la Comunidad de Madrid y el BOCM ARRUR de Fuenlabrada aportaron identidades y expedientes nuevos. El CSV municipal de accesibilidad 2025 y el ARRUR de Alcorcón no aportaron altas netas.
- **Bloqueos/manuales:** CAFMadrid, PresidenteDeLaComunidad, Brekiadata, ANERR y ANETVA permanecen en `manual_source_backlog.csv`; no se hizo extracción masiva, compra, registro ni contacto. ADMIFIN se usó solo como pista puntual y no como descarga masiva, al no estar confirmado el permiso de reutilización.
- No se solicitaron accesos, no se compraron datos, no se contactó con terceros y no se eludieron restricciones. La base y los informes contienen información comercial privada.

## Validación y archivos

- Ruff: correcto para los módulos y pruebas S62.
- Pruebas focalizadas del catálogo: 6 correctas.
- La prueba de idempotencia confirma IDs estables para la misma observación.
- La validación SQLite S61/S62 confirma integridad y claves foráneas; los conteos y esquemas de las 79 tablas originales S61 permanecen idénticos en S62.
- `reports/session_62/commercial_universe_before_after.json` contiene métricas antes/después, lotes y cobertura. Los demás CSV enumeran entidades, oficinas, referencias, observaciones de ayudas, fuentes y territorios.
- La base S62 y la carpeta de reportes permanecen ignoradas por Git. No se modificó Streamlit ni se generó una publicación.

### Próxima continuidad

Resolver por prioridad los pares de posible duplicado con identificadores fuertes; obtener permiso antes de explotar directorios profesionales restringidos; seguir el barrido dedicado por barrios de Madrid (los 131, comenzando por los barrios aún no investigados específicamente); y procesar nuevos anexos oficiales de rehabilitación en municipios fuera de Madrid, registrando cada lote para evitar repetir fuentes ya reconciliadas.
