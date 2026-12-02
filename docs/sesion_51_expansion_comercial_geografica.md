# Sesión 51 — Expansión comercial y vinculación territorial

**Fecha de corte:** 2026-12-01. **Alcance:** adquisición dirigida y consolidación privada. No se modificó Streamlit, no se consultó la BDNS, no se regeneró cartografía y no se tocó UCI. La base autorizada de esta sesión es `data/private/session_51/master_06.sqlite`; las bases S47–S50 permanecen intactas.

## Crecimiento S50 → S51

| Indicador | S50 observado en SQLite/checkpoint | S51 | Variación S51 |
|---|---:|---:|---:|
| Administradores únicos | 63 | 70 | +7 |
| Candidatos municipales de administrador revisados | 101 | 92 siguen sin verificar | 2 verificados, 7 duplicados, 92 pendientes |
| Rehabilitadores | 42 | 57 | +15 |
| Comunidades/NIF H de la base maestra | 1.888 | 2.633 | +745 |
| NIF consultados en BDNS (checkpoint) | 1.886 | 1.886 | 0 |
| Concesiones BDNS canónicas | 2.364 | 2.364 | 0 |
| Eventos administrativos canónicos | 4.990 | 4.990 | 0 |
| Eventos canónicos con dirección | 1.747 | 1.747 | 0 |
| Eventos canónicos con parcela confirmada | 933 | 933 | 0 |
| Municipios con oficinas de administradores | 30 | 30 | 0 |
| Municipios con oficinas de rehabilitadores | 21 | 21 | 0 |

**Diferencia de línea base:** el encargo de S51 indicaba 1.886 comunidades con NIF acreditado. La tabla `community` de S50 contiene 1.888 NIF H distintos; el checkpoint BDNS contiene exactamente 1.886 NIF completados y cero fallos. Para la comparación de la base se usa el valor reproducible de SQLite (1.888); no se confunde con el número consultado por BDNS.

### Administradores

- Se verificaron 2 entidades de los 101 rótulos del censo municipal: MAFYC y Alba 98. MAFYC tiene oficina acreditada; la dirección candidata de Alba 98 no se promovió como oficina confirmada.
- Se confirmaron 7 duplicados; 92 perfiles siguen pendientes de evidencia suficiente.
- Se incorporaron 5 despachos nuevos verificados en Colmenar Viejo y Tres Cantos, con 6 oficinas publicadas: UNAVOCE, Kuros 2000, Marcal Asesores, Saiz Asesores y López Colmenarejo.
- Total: **7 administradores nuevos**, 8 ubicaciones observadas (7 respaldadas por evidencia de primera parte/directorio municipal y 1 candidata), 7 teléfonos, 6 correos y 7 webs añadidos a la base. El total consolidado tiene 69 teléfonos, 62 correos y 70 webs.
- Las nuevas oficinas están en Madrid, Colmenar Viejo y Tres Cantos; esos municipios ya existían en las relaciones de oficina S50, por eso el total no crece. Se documentan 3 afirmaciones de área de servicio; ninguna acredita una comunidad concreta.
- No se obtuvo una descarga estructurada o API provincial. Las cinco altas provinciales proceden de revisión individual de webs oficiales y su cotejo municipal.

### Rehabilitadores

- Se revisaron 12 candidatos existentes: 11 con evidencia de actividad residencial se incorporaron; Incidencias Madrid queda en espera por falta de identidad/actividad verificable suficiente.
- Se añadieron 4 contratistas: Envoltermia, Rehbilita, SERYMA y Proliser. Rehbilita conserva una posible similitud nominal con “Rehabilita Madrid” como candidato de cotejo; no se fusionó automáticamente.
- Total: **15 nuevos perfiles de contratista**. AIRE Urbano se conserva en las observaciones privadas como agente de rehabilitación y no se cuenta como empresa ejecutora.
- Se conservaron 18 relaciones a proyectos publicados entre candidatos y altas nuevas; son referencias de webs empresariales/asociaciones y no prueban por sí solas adjudicación, fecha de ejecución o finalización independiente.
- Los nuevos perfiles aportan 9 teléfonos, 8 correos y 15 webs; hay 11 afirmaciones/áreas declaradas de servicio en el lote. El total de contratistas con contacto es 49 teléfonos, 43 correos y 57 webs.

### Comunidades, ayudas y relaciones geográficas

- Se integraron **791 observaciones de listas oficiales**: 196 de 2019 conservación/accesibilidad, 138 de 2019 eficiencia, 382 de 2020 conservación/accesibilidad, 74 de 2020 eficiencia y 1 fila visible del ARRU Sierra Norte.
- Representan 789 NIF H únicos: 745 nuevos y 44 ya existentes en S50. Dos NIF aparecen en expedientes/programas distintos y se conservaron ambos registros. No hubo duplicados de expediente en los cuatro PDF CAM.
- Las 791 filas incluyen dirección e importe publicado. La fecha “documentación completa” o “entrada” no se trató como fecha de concesión; el pago no está verificado. Se excluyeron 87 filas con identificador no H/no estricto y no se integraron otros 113 beneficiarios del ARRU cuya identidad no quedó disponible.
- Se crearon 1.106 relaciones comunidad–dirección documentadas (791 de las nuevas listas y 315 filas CAM 2021 ya presentes en S50), que resuelven a 1.104 direcciones normalizadas distintas en estas relaciones, distribuidas en 19 códigos municipales oficiales. Esas direcciones no se presentan como 1.104 inmuebles físicos únicos. Las 23 etiquetas de municipio del archivo de adquisición incluyen grafías duplicadas/abreviadas y no equivalen a 23 municipios distintos.
- Una dirección CAM 2021 coincide exactamente con una dirección existente que tiene parcela asociada. Se dejó **1 candidato de revisión**; no se confirmó ninguna parcela nueva.
- Las nuevas listas no se añadieron como concesiones BDNS ni eventos canónicos. No hubo nuevos eventos, concesiones BDNS ni vínculos parcelarios confirmados.

## Fuentes incorporadas y rendimiento

| Fuente | Registros revisados/observados | Únicos/nuevos incorporados | Contacto/evidencia | Límite |
|---|---:|---:|---|---|
| Censo municipal de establecimientos, Madrid | 101 candidatos | 2 administradores verificados; 7 duplicados; 92 pendientes | Dos webs; oficina confirmada para uno | Un rótulo no acredita empresa ni servicio |
| Directorios municipales Tres Cantos/Colmenar + webs de despachos | 5 fichas verificadas | 5 administradores; 6 oficinas | 5 teléfonos, 5 emails y 5 webs | Consulta manual; sin exportación/API ni permiso de reutilización masiva identificado |
| Candidatos de rehabilitadores S50 | 12 | 11 incorporados; 1 en espera | Evidencia propia/asociativa | Actividad y obras con distintos niveles de auto-reporte |
| Webs empresariales/ANERR/ANETVA | 5 hallazgos adicionales | 4 contratistas; 1 agente excluido del cómputo | 8 obras/proyectos en este sublote | Sin licencia general de redistribución; proyectos no equivalen a obras públicas terminadas |
| Listas CAM 2019–2020 | 877 filas brutas de los cuatro PDF | 790 filas H estrictas de esos PDF | NIF, expediente, dirección e importe | Sin licencia abierta expresa verificada; análisis privado |
| ARRU Sierra Norte, resolución oficial | 114 beneficiarios declarados; 1 fila H visible | 1 comunidad | NIF, dirección e importe observados | Descarga directa devolvió 404; otras 113 identidades no se reconstruyeron |
| CAM 2021, datos de adjudicatarios ya importados en S50 | 315 filas revisitadas | 315 relaciones de dirección | Dirección oficial, municipio y NIF existente | No son eventos BDNS nuevos; 1 candidato parcela sin confirmar |

Las métricas detalladas y hashes de entrada están en [`final_metrics.json`](../reports/session_51/final_metrics.json). Las observaciones con condiciones de reutilización no verificadas y todos los registros individuales permanecen en almacenamiento privado.

## BDNS y subvenciones

El checkpoint S50 registra 1.886 NIF consultados, cero errores y cero pendientes. En S51 no se hicieron consultas nuevas. La base mantiene 2.364 identificadores canónicos de concesión y 4.990 eventos. Los anexos CAM de S51 se guardan como observaciones documentales independientes, evitando atribuirles identificadores BDNS, pagos o fechas no publicados.

## Calidad, deduplicación y cobertura

- Duplicación profesional: deduplicación automática solo por CIF, dominio web o nombre normalizado exacto; las similitudes débiles se conservan para revisión. No quedaron CIF duplicados en los contratistas.
- Administradores: los 7 nuevos registros no duplican las identidades canónicas S50 por CIF, dominio o nombre exactos. Los duplicados candidatos del censo municipal quedan trazados aparte.
- Cobertura de oficinas documentada después de integrar S51: 30 municipios para administradores y 21 para contratistas; ambos totales son los mismos que S50. Cobertura de servicio declarada se mantiene separada de ubicación de oficina.
- Cobertura de ayudas S51: 19 códigos municipales oficiales con una relación nueva comunidad–dirección; no implica que todas las comunidades, edificios o concesiones de esos municipios estén cubiertos.
- Fuentes de empresas: no se afirma censo completo. Los portales municipales revisados solo aportaron búsquedas/fichas HTML; no se encontró acceso masivo autorizado.

## Validación

- `quick_check` SQLite: `ok`; `foreign_key_check`: cero filas.
- Unicidad comprobada para NIF H y CIF no nulos dentro de cada rol.
- Test focalizado: 7 pruebas de normalización, identificadores fuertes, candidatas débiles y claves territoriales; todas pasan.
- Ruff sobre módulos y pruebas S51: pasa.
- Base S50 original conserva SHA-256 `e03903f286393de2d6c9cbf0b5fff825e4d0c92d90fbecee6b7603b85c83629c`.
- El master S51 final tiene permiso local `0600`; su directorio y los lotes individuales están fuera del control de versiones.
- No se inició Streamlit ni Playwright.

## Archivos

- Nuevo consolidador: `src/madrid_rehab/session51_master.py`.
- Preparador de candidatos geográficos: `src/madrid_rehab/session51_geolinks.py`.
- Pruebas focalizadas: `tests/test_session51_master.py`, `tests/test_session51_geolinks.py`.
- Base final privada: `data/private/session_51/master_06.sqlite`.
- Métricas agregadas privadas: `reports/session_51/final_metrics.json`.
- Lotes y documentos fuente: `data/private/session_51/`.
- Inventario manual: [`sesion_51_fuentes_pendientes_usuario.md`](sesion_51_fuentes_pendientes_usuario.md) y `reports/session_51/source_access_register.json`.

## Prioridad de continuación

1. Solicitar a CAFMadrid y PresidenteDeLaComunidad exportación/API licenciada, modelo de entidad (colegiado/despacho/oficina), procedencia y permiso de uso interno.
2. Pedir exportación y permiso a los editores de directorios municipales; empezar por Torrejón, Alcalá y portales de Tres Cantos/Colmenar/Las Rozas.
3. Revisar la descarga abierta de empresas de Alcobendas como fuente estructurada acotada; verificar actividad antes de promover registros.
4. Resolver por vía documental el candidato Rehbilita/Rehabilita Madrid y la parcela candidata Juan Montalvo 24.
5. Si se obtiene copia accesible del PDF ARRU Sierra Norte, comprobar si hay otros NIF H legibles; no reconstruir los beneficiarios restantes desde una tabla agregada.
