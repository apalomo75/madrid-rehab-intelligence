# Sesión 42 · Equipo de inteligencia territorial

El primer ciclo reunió tres revisiones especializadas en paralelo. El Product Lead del hilo principal esperó sus entregas y las reunió en una propuesta de prototipo local. El primer producto será una vista histórica agregada, con una sección independiente para convocatorias y presupuestos documentados. Los directorios profesionales y las relaciones entre entidades quedan pendientes de cobertura, permisos y evidencia.

## Configuración y uso

Se comprobó Codex CLI **0.169.0**, con el proyecto marcado como de confianza y sin personalización global de roles. La CLI lista `multi_agent` como obsoleto y activo y `multi_agent_v2` como estable y desactivado. La configuración comprobada usa `agents.enabled=true`, `agents.max_concurrent_threads_per_session=3` y declaraciones `agents.<rol>.config_file`. El límite de tres excluye al hilo principal. No se editó la configuración global ni se activó una bandera experimental. [Subagentes de Codex](https://learn.chatgpt.com/docs/agent-configuration/subagents) · [Referencia de configuración](https://learn.chatgpt.com/docs/config-file/config-reference)

`.codex/` es de solo lectura en el entorno gestionado. Las definiciones TOML y el lanzador se guardaron en [config/codex-territorial](../config/codex-territorial). El lanzador usa configuración efímera por invocación con rutas absolutas y aplica el límite en el cliente local. `--check` valida la configuración de arranque en modo estricto y termina sin iniciar un servidor. En el primer ciclo se usaron los subagentes nativos del hilo gestionado, instruidos con esas mismas definiciones. Se verificó la delegación de ese ciclo y la aceptación de los parámetros por la CLI. Queda pendiente probar el lanzamiento interactivo de los roles personalizados en la CLI. [Precedencia de configuración](https://learn.chatgpt.com/docs/config-file/config-basic#configuration-precedence)

```bash
bash config/codex-territorial/run.sh --check
bash config/codex-territorial/run.sh --discover
bash config/codex-territorial/run.sh --implement
```

| Rol | Responsabilidad y entrega |
| --- | --- |
| Product Lead, hilo principal | Acordar entregables y prioridades, asignar dependencias y archivos, cerrar el ciclo tras recibir las tres revisiones y decidir qué pasa a implementación local. |
| `data_source_researcher` | Inventario verificable de fuentes, formatos, cobertura, coste, actualización, permisos, utilidad y bloqueos. Fuentes prioritarias BDNS, boletines, ERRP/P1, convocatorias 2027, comunidades y registros profesionales. |
| `data_engineer` | Contratos de adquisición y replay, validaciones, identidad, deduplicación, conciliación geográfica, tablas y métricas. |
| `product_developer` | Diseño y pruebas del prototipo Streamlit, ES/EN, mapa, tabla, accesibilidad, móvil y escritorio. Consume agregados validados. |

En CLI, `--discover` inicia el hilo padre en modo de solo lectura y `--implement` solicita escritura en el espacio de trabajo, siempre sujeta a la política efectiva. Los subagentes heredan el sandbox, política de aprobación, proveedor y MCP del padre. En el ciclo gestionado los tres encargos prohibieron la escritura por instrucción de tarea. Se usaron búsqueda web para fuentes oficiales y shell de lectura para documentos y datos locales. El acceso existente al repositorio, al navegador o a un conector no da permiso de compra, contacto, extracción masiva o publicación. No se añadieron servicios, conectores ni procesos persistentes. [Permisos de subagentes](https://learn.chatgpt.com/docs/agent-configuration/subagents)

Para una sesión nueva, pedir explícitamente «coordina el objetivo como Product Lead, delega las tres tareas por rol y espera sus entregas». El investigador entrega primero condiciones y alcance. El ingeniero valida el contrato antes de que el desarrollador utilice los datos. El hilo principal puede anticipar el diseño, pero debe esperar la evidencia para autorizar una integración. En implementación se asigna un responsable por archivo. Cuando se necesite aislamiento, usar **Worktree** en el cliente que lo ofrezca o Git worktrees si los metadatos son escribibles. El árbol `.git` es de solo lectura aquí y no se creó un worktree. El indicador legacy `worktrees` del binario no valida esa capacidad en el entorno. [Worktrees de Codex](https://learn.chatgpt.com/docs/environments/git-worktrees)

El coste se controla con una ronda inicial de hasta tres especialistas, tareas sin solapamiento, reutilización de snapshots, consultas pequeñas y cierre de subtareas al entregar. El límite regula concurrencia, no tokens ni facturación. Las compras, contrataciones, fuentes de pago, envíos externos y publicación requieren autorización explícita.

## Inventario de fuentes

| Fuente y responsable | Cobertura, campos, actualización y formato | Acceso, reutilización y utilidad |
| --- | --- | --- |
| BDNS / IGAE y boletines BOE, BOCM y BOAM | Concesiones, convocatorias, importes, identificadores y anexos según publicación. API JSON y boletines HTML/PDF, por evento administrativo. | Consulta oficial gratuita. Revisar condiciones por producto y tratamiento de datos individuales. BDNS sirve para descubrir y verificar concesiones. El boletín aporta la dirección de actuación cuando figura en la resolución. [BDNS OpenAPI](https://www.infosubvenciones.es/bdnstrans/estaticos/doc/snpsap-api.json) · [BOAM](https://sede.madrid.es/portal/site/tramites/) · [BOCM](https://www.bocm.es/) · [BOE](https://www.boe.es/) |
| Plan Rehabilita / Ayuntamiento de Madrid | Expediente, dirección de actuación, ámbito e importe revisado. Geoportal ArcGIS, ZIP y publicaciones por convocatoria. S23 conserva ediciones 2020–2025. | Consulta gratuita. Revisar términos de cada capa o anexo. Es la vía para el histórico parcelario de Madrid con enlaces documentados. [Geoportal](https://geoportal.madrid.es/IDEAM_WBGEOPORTAL/dataset.iam?id=00000009-b145-11ea-a01e-ecb1d753f6e8) · [Cotejo S41](sesion_41_vinculacion_bdns_rehabilita.md) |
| ERRP/P1 / Comunidad de Madrid y ayuntamientos | Órdenes, convenios, adendas, visores, perímetros y actuaciones. HTML/PDF y cartografía, actualizaciones por acto y capa. | Consulta gratuita. Revisar licencias de capas y registros de beneficiarios. Útil para delimitar ámbitos y distinguir rehabilitación edificatoria de urbanización. [Catálogo ERRP](https://www.comunidad.madrid/vivienda/entornos-residenciales-rehabilitacion-programada-errp-programa-1) |
| Transforma tu Barrio / Ayuntamiento de Madrid | Convocatoria 2026, perímetros y presupuesto por ámbito declarados. BOAM/BOCM en PDF, actualización por convocatoria y resolución. | Consulta gratuita. Sirve para enlazar áreas y financiación convocada, sin deducir cobertura de todo un barrio. [Extracto 2026](https://bocm.es/boletin/CM_Orden_BOCM/2026/06/15/BOCM-20260615-44.PDF) |
| Proyecto de Presupuesto Madrid 2027 / Ayuntamiento de Madrid | Tomos PDF y conjunto de datos municipal. Proyecto inicial de 05/11/2026. El Tomo 5 prevé 56.824.381 € para conservación y rehabilitación, principalmente Rehabilita y Adapta. | Acceso gratuito. No se verificó aprobación definitiva ni reparto general por barrios. El Tomo 4 prevé fase de concesión en 2027 para **Plan Rehabilita 2026** y unos 0,37 M€ para culminar urbanización ERRP en Poblado/Meseta de Orcasitas. [Catálogo municipal](https://datos.madrid.es/dataset/128004-0-proyecto-presupuesto-general) · [Tomo 4](https://www.madrid.es/UnidadesDescentralizadas/Presupuestos/PresupuestosAnuales/Ppto2027/Proyecto2027/FicherosProyecto2027/Tomo_4_proyecto_2027.pdf) · [Tomo 5](https://www.madrid.es/UnidadesDescentralizadas/Presupuestos/PresupuestosAnuales/Ppto2027/Proyecto2027/FicherosProyecto2027/Tomo_5_proyecto_2027.pdf) |
| CAFMadrid / Colegio Profesional | Verificador de colegiación en HTML con nombre, número y filtros territoriales. Frecuencia, API y cesión masiva no acreditadas. | Consulta manual gratuita. El aviso limita el uso comercial/publicitario de datos personales. Úsese como enlace de verificación con revisión previa de términos. Domicilio colegial y cartera territorial son evidencias distintas. [Verificador CAFMadrid](https://cafmadrid.es/su-administrador-esta-colegiado/) |
| ANERR / Asociación empresarial | Listado parcial de asociados, perfiles, servicios y ubicaciones declaradas. HTML, frecuencia/API sin verificar. | Consulta gratuita. Reutilización en un directorio pendiente de acuerdo o consentimiento. La dirección empresarial no acredita obras en la zona. [Empresas asociadas](https://www.anerr.es/empresas-asociadas/) |
| REA / Comunidad de Madrid y Ministerio de Trabajo | Consulta HTML del registro para empresas conocidas, inscripción y vigencia. Ciclo registral, sin exportación contrastada. | Consulta gratuita. Útil para verificar habilitación registral cuando proceda. Sin evidencia de actuaciones o clientes. [REA Madrid](https://gestiona.comunidad.madrid/srea_pub/html/web/EmpresaConsultar.icm) · [REA estatal](https://expinterweb.mites.gob.es/rea/pub/consultains.htm) |
| PLACSP / Dirección General del Patrimonio del Estado | Datos abiertos de expedientes, adjudicación, CPV, adjudicatario, fecha y lugar según pliegos. Atom/CODICE, actualizaciones por publicación. | Acceso abierto, con condiciones del feed por revisar antes de incorporarlo. Evidencia de adjudicación pública útil cuando el pliego confirma la ubicación. No acredita ejecución ni relación privada. [Guía OpenPLACSP](https://contrataciondelestado.es/datosabiertos/DGPE_PLACSP_OpenPLACSP_v.2.1.pdf) |
| EmpresasCIF / proveedor privado | Listados HTML con cobertura declarada y catálogos CSV/Excel de pago. API anunciada sin condiciones verificadas en S40. | Sin adquisición. Sólo considerar subconjunto con contrato, actualización y derechos explícitos. No usarlo como censo ni como evidencia inmueble–comunidad. [Auditoría S40](sesion_40_inteligencia_territorial.md) |

**Lectura territorial.** Puerto Chico es un ámbito dentro de Aluche. Orcasitas exige conservar las delimitaciones propias de Poblado y Meseta. Transforma tu Barrio 2026 incluye esos tres ámbitos con 500.000 € por ámbito dentro de 2,5 M€ plurianuales. No se verificó un ERRP específico para Campamento. Operación Campamento pertenece a urbanización y vivienda nueva. Parla tiene una ordenanza de fomento y quedan por verificar convocatorias vigentes y cobertura P1 concreta. Las convocatorias P1 revisadas de Puerto Chico y Orcasitas tienen plazo finalizado. [Puerto Chico, Ayuntamiento de Madrid](https://diario.madrid.es/blog/notas-de-prensa/el-ayuntamiento-comienza-las-obras-de-regeneracion-urbana-en-la-colonia-de-puerto-chico-en-latina/) · [Delimitación Orcasitas](https://www.bocm.es/boletin/CM_Orden_BOCM/2022/03/25/BOCM-20220325-27.PDF) · [Ordenanza de Parla](https://sede.ayuntamientoparla.es/portal/sede/RecursosWeb/DOCUMENTOS/1/2_759_1.pdf)

Para 2027 se verificó además el marco estatal 2026–2030, que contempla rehabilitación integral y cofinanciación estatal y autonómica. El proyecto autonómico 2027 anuncia **112 M€** para Rehabilitar Madrid, incluidos **30 M€** para ascensores. El marco normativo y las partidas en proyecto tienen estados distintos. Ninguno de los documentos revisados acredita una nueva convocatoria de 2027 con reparto en las cuatro zonas. [Real Decreto 326/2026](https://www.boe.es/diario_boe/txt.php?id=BOE-A-2026-8872) · [Proyecto autonómico](https://www.comunidad.madrid/presupuestos/proyecto-presupuestos-generales-comunidad-madrid-2027) · [Resumen autonómico](https://www.comunidad.madrid/docs/2026-11/folleto-presupuestos-generales-2027.pdf)

## Cobertura local medida

| Zona oficial | Plan Rehabilita S23, expedientes con CP | PRTR, expedientes únicos | Precisión disponible |
| --- | ---: | ---: | --- |
| Aluche, barrio 104 de Madrid | 145 | 69 | Barrio S35 |
| Campamento, barrio 105 de Madrid | 33 | 27 | Barrio S35 |
| Orcasitas, barrio 121 de Madrid | 110 | 123 | Barrio S35 |
| Parla, municipio 28106 | Fuera de cobertura S23 | 60 | Municipio, nivel B territorial de S12.1 |

S23 preserva 2.085 expedientes únicos, con 1.977 A asignables a barrio, 103 B y 5 C. PRTR en el candidato local v1.04 contiene 5.072 relaciones confirmadas de 5.046 expedientes en seis municipios. En Madrid hay 3.809 relaciones de 3.805 expedientes, con barrio S35. El producto revisado carece de fechas de concesión o pago informadas. Mantener año desconocido y mostrar la etapa de la fuente. Las 60 concesiones de Parla proceden de una clasificación local distinta, con municipio espacial unívoco, sin correspondencia parcelaria o de barrio acreditada.

S41 conserva siete ID BDNS y un puente A a parcela en Madrid. Ese puente confirma una duplicidad con Plan Rehabilita. Las seis restantes tienen ámbito de convocatoria como máximo. No sirven para medir densidad por barrio. Existe solapamiento de CP entre Plan y PRTR, lo que por sí solo no prueba duplicidad. [S40](sesion_40_inteligencia_territorial.md) · [S41](sesion_41_vinculacion_bdns_rehabilita.md)

Para reproducir los conteos, cruzar `plan_rehabilita/session_23_01/{cases,locations}.parquet` por `case_id`, conservar `identity_usable` y `link_class=A`, y unir por `parcel_ref14` a `geography/session_35_01/assignments.parquet` con `status=assigned`. Para PRTR Madrid, filtrar `municipality_code=28079` en `data/deployment/madrid_rehab_v1_04_candidate_01/prtr/confirmed.parquet`, aplicar el mismo cruce S35 y contar `expediente_id` distintos por barrio y programa. Las demás rutas citadas parten de `data/processed/`. Para Parla, filtrar `28106` en `grants/regional/session_12_1_final_02/municipal_products.parquet` y revisar `grant_municipality_links.parquet` del mismo directorio. La tabla `addresses` de `addresses/session_20_01/addresses.sqlite` carece de columna de código postal.

| PRTR, expedientes distintos | P1 | P3 | P4 | P5 |
| --- | ---: | ---: | ---: | ---: |
| Aluche | 4 | 22 | 42 | 1 |
| Campamento | 0 | 16 | 10 | 1 |
| Orcasitas | 87 | 1 | 14 | 21 |
| Parla, cobertura municipal | 0 | 26 | 32 | 2 |

En Parla, 0 P1 es un resultado del snapshot municipal observado. La revisión de convocatorias y ámbitos P1 se mantiene abierta.

## Modelo de datos propuesto

- **Concesión canónica.** Fuente e ID original, convocatoria, programa, fecha y precisión temporal, estado administrativo, importe en céntimos, semántica del importe y versión. Puentes entre fuentes con evidencia, revisor y estado. Sólo un puente confirmado cambia el recuento.
- **Localización de actuación.** ID de expediente con municipio INE, barrio oficial S35 y CP postal de actuación, cada uno nullable y con evidencia y versión. Conservar la referencia catastral internamente cuando esté acreditada. «CP postal» y «parcela catastral» tienen columnas distintas.
- **Agregado.** Clave por tipo de zona, código oficial, programa, periodo y precisión. Recalcular expedientes únicos desde identidades canónicas en cada nivel. Una concesión en varios ámbitos cuenta una vez en el total superior. Evitar sumar importes por relación, entre ámbitos solapados o entre semánticas incompatibles.
- **Convocatoria y presupuesto.** Identificador de documento, promotor, estado de tramitación, periodo, importe publicado, modalidad y ámbito explícito. Un proyecto presupuestario conserva ese estado. El calendario y el presupuesto de convocatorias no se mezclan con concesiones históricas.
- **Manifiesto.** Versiones, hashes, cobertura por zona y fuente, incidencias, exclusiones, precisión, avisos de reutilización y fecha de extracción. Diferenciar cero observado, cobertura ausente y fecha desconocida. Preparar reglas para celdas pequeñas antes de cualquier publicación.

## Primera funcionalidad

Crear una entrada **Streamlit local independiente**. Consumirá Parquet agregado y su manifiesto. El mapa y una tabla accesible mostrarán límites oficiales, selección persistente por tipo y código, filtros por programa, periodo y precisión, expedientes únicos, procedencia y semántica del importe. Mantener Aluche, Campamento y Orcasitas como barrios de Madrid y Parla sólo como municipio. Mostrar la falta de datos a escala más fina, en particular códigos postales sin evidencia. El detalle de convocatoria mostrará fuente, territorio y estado. Una propuesta de presupuesto se puede mostrar como tal si está verificada. Cuando no se haya verificado una convocatoria de 2027 para una zona, usar «Sin convocatorias verificadas en las fuentes revisadas».

Reutilizar `i18n.py` y códigos canónicos estables, con estado persistente al alternar ES/EN. En móvil, filtros plegables, mapa seguido de tabla y navegación por teclado. La entrada normal de `city_app.py` y `navigation.py` queda fuera del prototipo inicial. El contrato sólo admite agregados sin NIF, direcciones individuales ni directorios profesionales. El mapa histórico ayuda a seleccionar zonas para investigación comercial. Una señal histórica no prueba oportunidad futura ni vínculo entre proveedores y comunidades.

## Riesgos y dependencias

- La cobertura local varía por escala, fuente y periodo. Se necesita evidencia de código postal de actuación y equivalencias documentales adicionales para comparar totales entre fuentes.
- Las resoluciones íntegras siguen siendo una dependencia del cotejo S41. Los importes no asignados a un ámbito por evidencia documental deben permanecer sin reparto. Para áreas superpuestas, deduplicar antes de obtener totales.
- El uso de directorios y adjudicaciones exige revisar permiso de reutilización, vigencia y semántica de la ubicación. Mantener separadas adscripción a un colegio, inscripción registral, adjudicación y ejecución.
- El paquete v1.04 pasó la comprobación SHA-256 local. La revisión de esta sesión fue de datos, código y configuración. El prototipo, su validación visual y cualquier habilitación pública corresponden a etapas posteriores.

## Próxima sesión

1. **Fuentes.** Autenticar los anexos íntegros de S41 por canal oficial, revisar los dos B de 2021 y completar un inventario versionado de los perímetros Puerto Chico, Poblado y Meseta. Registrar aparte la situación de Campamento, Parla y los actos presupuestarios 2027.
2. **Datos.** Generar un snapshot agregado privado para las cuatro zonas. Entregar manifiesto y pruebas de no doble recuento, ausencia de identificadores, diferenciado por fuente y escala. Aceptar barrios sólo con asignación S35 y Parla sólo con evidencia municipal.
3. **Producto.** Implementar el prototipo local cuando el orquestador haya revisado el contrato. Pruebas unitarias y AppTest de filtros, ES/EN, estados vacíos y compatibilidad de datos. Playwright en escritorio y móvil para WebGL, teclado y desbordamiento. Si falla el navegador, registrar el bloqueo. Verificar regresiones de navegación y el SHA-256 de v1.04.
4. **Orquestación.** Revisar trazabilidad, costes y criterios de cobertura. Evaluar directorios sólo con términos verificables y evidencia de actividad territorial. La autorización de publicación o despliegue queda como decisión separada del propietario.
