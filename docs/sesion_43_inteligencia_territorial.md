# Sesión 43 · Inteligencia territorial

Primera vista local de histórico de ayudas, integrada en la navegación existente. Su activación requiere `MADRID_REHAB_TERRITORIAL=1`, modo privado y un snapshot territorial válido. En ese caso la portada muestra una cuarta tarjeta. El modo público conserva las rutas previas. El módulo usa agregados y límites administrativos precalculados; la portada no materializa el mapa ni el catálogo de parcelas.

## Equipo y fuentes

El investigador revisó con alcance acotado las fuentes de la sesión 42. El ingeniero preparó el contrato de agregación y los controles de calidad antes de que el desarrollador conectara las métricas. El hilo principal integró las rutas, revisó los cambios y realizó las comprobaciones de navegador y compatibilidad. El lanzador de Codex 0.169.0 aceptó el perfil de tres agentes en modo estricto y el ciclo se ejecutó con los subagentes nativos del hilo gestionado.

- **2027.** El BOAM de 30/11/2026 da cuenta de la aprobación por la Junta de Gobierno del *proyecto definitivo* de Presupuesto General 2027 el 26/11. Sigue pendiente verificar la aprobación plenaria y una convocatoria territorial nueva. Puerto Chico y Poblado/Meseta de Orcasitas figuran como ámbitos solicitados al Plan Estatal 2026–2030. Los 0,37 M€ previstos en Orcasitas se refieren al cierre de urbanización. El proyecto autonómico anuncia 112 M€ para Rehabilitar Madrid, incluidos 30 M€ de ascensores, sin reparto acreditado para estas zonas. [BOAM](https://sede.madrid.es/portal/site/tramites/menuitem.b4c91589e7f6a5d829da39e5a8a409a0/?numPagina=1&target=texto&vgnextchannel=741d814231ede410VgnVCM1000000b205a0aRCRD&vgnextoid=4938767540c12a10VgnVCM1000001d4a900aRCRD) · [Tomo 4](https://www.madrid.es/UnidadesDescentralizadas/Presupuestos/PresupuestosAnuales/Ppto2027/Proyecto2027/FicherosProyecto2027/Tomo_4_proyecto_2027.pdf) · [Proyecto autonómico](https://www.comunidad.madrid/presupuestos/proyecto-presupuestos-generales-2027-politicas-publicas)
- **Convocatorias verificadas.** Transforma tu Barrio 2026 identifica ámbitos de Puerto Chico en Aluche (912424), Poblado Dirigido de Orcasitas (912402) y Meseta de Orcasitas (912406). La revisión acotada no verificó una convocatoria ERRP específica de Campamento o Parla. [BOCM 15/06/2026](https://bocm.es/boletin/CM_Orden_BOCM/2026/06/15/BOCM-20260615-44.PDF)
- **Profesionales.** CAFMadrid ofrece verificación manual por código postal o población y limita el uso comercial de datos personales. El contrato municipal 300/2023/00279-50 documenta asistencia de seguridad y salud en zonas verdes de Orcasitas. EMVS 069/2024 es un anuncio de licitación de pavimentación y el expediente de Parla examinado corresponde a un edificio público. Estas evidencias no permiten atribuir obras residenciales a una comunidad ni establecer relaciones administrador–rehabilitador. Los términos de reutilización de anexos y feeds específicos quedan pendientes. El producto no importa directorios ni datos individuales. [CAFMadrid](https://cafmadrid.es/su-administrador-esta-colegiado/) · [Contratación municipal](https://contratacion.madrid.es/ultimos-resultados/) · [EMVS](https://www4.emvs.es/licitacion/descargaAdjuntoPub?idAdjunto=75143) · [Pliego de Parla](https://contrataciondelestado.es/wps/wcm/connect/PLACE_es/Site/area/docAccCmpnt?DocumentIdParam=4e3414a0-54e2-4496-8826-7a940b2e3b9f&cmpntname=GetDocumentsById&source=library&srv=cmpnt)

## Modelo, trazabilidad y resultados

El generador `territorial_summary.py` usa casos y vínculos Plan Rehabilita S23, asignaciones S35, PRTR confirmado del candidato local v1.04 y decisiones municipales S12.1 cotejadas con expedientes S11. Verifica las huellas de entrada. Los datos de referencia están en `data/processed/territorial_summary/session_43_01/`, un directorio ignorado por Git.

- `summary.json` contiene `territories`, `sources` y filas por `territory_id`, `territory_name`, `territory_level`, `municipality_code`, `district_code`, `source`, `programme`, `year`, `year_kind`, `location_quality` y `source_updated_at`. `aggregation` distingue total de fuente, total de programa y corte por periodo. Las métricas son `confirmed_cases`, `confirmed_parcels`, `granted_amount`, `granted_amount_cents`, `amount_coverage` y los recuentos de casos cubiertos y no asignados a un área única. `source_state` y `amount_kind` describen la semántica original.
- `geometry.geojson` contiene límites oficiales de municipios, distritos y barrios. La proyección a EPSG:4326 y la simplificación de visualización de 5 m sólo afectan al dibujo. Las asignaciones de S35 y la clasificación territorial original deciden los recuentos.
- `manifest.json` fija esquema, cobertura, hashes de los datos de entrada y hashes y tamaños de los productos. El paquete local contiene 2.047 filas agregadas y 154 identidades territoriales. La aplicación verifica integridad antes de ofrecer la ruta. Sólo deserializa el mapa al abrir la vista.

| Zona | Plan, expedientes / parcelas | Plan, ayuda revisada | PRTR, expedientes / parcelas | PRTR, importe concedido |
| --- | ---: | ---: | ---: | ---: |
| Madrid | 1.977 / 1.919 | 219.400.614,19 € | 3.805 / 3.300 | 126.328.673,63 € |
| Aluche | 145 / 145 | 20.774.716,54 € | 69 / 66 | 5.206.591,56 € |
| Campamento | 33 / 32 | 2.884.056,66 € | 27 / 23 | 1.154.073,53 € |
| Orcasitas | 110 / 108 | 12.922.079,94 € | 123 / 102 | 8.403.901,11 € |
| Parla | Fuera de cobertura | — | 60 / — | 2.022.076,66 € |

| Expedientes PRTR distintos | P1 | P3 | P4 | P5 |
| --- | ---: | ---: | ---: | ---: |
| Madrid | 116 | 489 | 2.677 | 523 |
| Aluche | 4 | 22 | 42 | 1 |
| Campamento | 0 | 16 | 10 | 1 |
| Orcasitas | 87 | 1 | 14 | 21 |
| Parla | 0 | 26 | 32 | 2 |

Se excluyeron de Plan Rehabilita 108 de los 2.085 expedientes S23 por carecer de vínculo parcelario A. Los 1.977 restantes y los 3.805 casos PRTR de Madrid tienen asignación oficial a barrio. Las adjudicaciones PRTR de Parla cuentan como expediente concedido en la fuente y conservan precisión geográfica municipal espacial B. No se acredita parcela, barrio ni código postal de actuación. Los ceros de programa reflejan el corte observado del snapshot. Los importes y el recuento de parcelas desconocidos se muestran como «—».

Los importes se calculan en céntimos una vez por expediente en cada nivel. Si un expediente pertenece a varias áreas en la misma escala, se conserva en los recuentos pertinentes y su importe se retiene en ese nivel hasta acreditar un reparto. Los importes de los totales de la tabla tienen cobertura del 100 % dentro de sus universos seleccionados. La suma de barrios puede contar los mismos expedientes varias veces y no reconstruye el total municipal. Plan usa **edición de convocatoria** 2020–2025 y **ayuda municipal revisada**. PRTR utiliza **concesión aprobada**, con año individual desconocido en los snapshots revisados. La fecha de actualización describe la fuente. El módulo permite comparar estas familias por separado y no produce un total interfuente. El puente único S41 queda como evidencia documental del proyecto y BDNS no se incorpora como tercera fuente de conteo.

En Madrid, las ediciones Plan Rehabilita de 2020 a 2025 contienen respectivamente **174, 521, 520, 325, 298 y 139** expedientes del universo integrado. Para PRTR, el filtro P1/P3/P4/P5 cambia el mapa y la tabla, con el periodo rotulado «Fecha de concesión no informada». Los barrios se comparan por número de expedientes y la leyenda indica la escala. El resaltado identifica el barrio que se está consultando. En Parla el mapa usa un único límite municipal. No hay cartografía externa de fondo ni peticiones a las fuentes al abrir la vista.

## Uso local y reproducción

Desde la raíz del proyecto, usar el entorno Python existente y el snapshot de referencia.

```bash
MADRID_REHAB_TERRITORIAL=1 MADRID_REHAB_OFFLINE=1 MADRID_REHAB_PUBLIC=0 \
MADRID_REHAB_DEV=0 MADRID_REHAB_DEMO=0 MADRID_REHAB_PILOT=0 PYTHONPATH=src \
  .venv/bin/python -m streamlit run src/madrid_rehab/app.py \
  --server.address 127.0.0.1 --server.port 8516 --server.headless true
```

Abrir `http://127.0.0.1:8516` y elegir **Inteligencia territorial**. El selector ES/EN conserva territorio y corte. La opción `MADRID_REHAB_TERRITORIAL_DIR` permite apuntar a otro snapshot validado sin copiarlo ni modificar el de referencia. Generar siempre en una ruta nueva.

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.territorial_summary \
  --output-dir data/processed/territorial_summary/replay_nuevo

.venv/bin/ruff check src tests
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_territorial_*.py' -v
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p test_session43_navigation.py -v
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p test_session39.py -v

PLAYWRIGHT_BROWSERS_PATH=/tmp/madrid-rehab-browser PYTHONPATH=src \
  .venv/bin/python tests/browser_session43.py --url http://127.0.0.1:8516 \
  --output-dir reports/session_43_territorial/browser_nuevo
(cd data/deployment && sha256sum -c madrid_rehab_v1_04.sha256)
```

## Siguiente sesión

Construir una segunda vista local de convocatorias y presupuestos documentados con estado administrativo explícito. Empezar por Puerto Chico y Poblado/Meseta de Orcasitas usando sus perímetros oficiales y distinguir ámbito de actuación, barrio y municipio. Completar el cotejo de los dos B de S41 antes de extender BDNS al histórico. Mantener pendientes la cobertura postal y las relaciones con profesionales hasta disponer de evidencia individual y términos de reutilización aplicables.
