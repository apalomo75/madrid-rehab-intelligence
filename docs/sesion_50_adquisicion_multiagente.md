# Sesión 50 — Adquisición multiagente y auditoría de accesos

**Fecha de corte:** 2026-12-01. **Alcance:** consolidación privada y revisión de fuentes. No se modificó Streamlit ni la interfaz pública. Las bases anteriores no se sobrescriben.

## Método

Cinco líneas independientes trabajaron sobre carpetas privadas separadas: administradores, rehabilitadores, beneficiarios/comunidades, consultas BDNS y accesos a fuentes. La integración SQLite corresponde únicamente al proceso principal y deriva de `data/private/session_49/master_08.sqlite`. Los listados y candidatos con licencia incierta se conservan en almacenamiento privado; no se ejecutaron compras, registros de cuenta ni contactos externos.

El detalle de fuentes bloqueadas, acceso manual, campos, volúmenes declarados, condiciones y prioridades se encuentra en [`sesion_50_fuentes_pendientes_acceso.md`](sesion_50_fuentes_pendientes_acceso.md) y [`source_access_register.json`](../reports/session_50/source_access_register.json).

## Resultados de adquisición

La base maestra consolidada y sus informes reproducibles se generaron en `data/private/session_50/master_01.sqlite`, `reports/session_50/quality_01.json` y `reports/session_50/final_metrics.json`. El checkpoint BDNS terminó con estado `complete`.

| Entidad / actividad | S49 | S50 | Cambio acreditado |
|---|---:|---:|---:|
| Administradores canónicos verificados | 62 | 63 | +1 despacho verificado en web de primera parte |
| Candidatos de establecimientos | 102 | 102 revisados; 101 pendientes | 1 se promovió; candidatos no se cuentan como empresas |
| Rehabilitadores canónicos | 42 | 42 | +0; 12 candidatos sin resolver identidad legal/deduplicación |
| NIF H acreditados por fuentes oficiales | 1.603 | 1.886 | +283 NIF nuevos del listado CAM 2021 |
| Filas de comunidades en SQLite | 1.605 | 1.888 | +283; el valor incluye dos NIF heredados que no forman parte del total oficial verificado |
| Filas de beneficiarios CAM 2021 | 0 S50 | 315 | Observaciones separadas de concesiones BDNS |
| NIF BDNS consultados acumulados | 550 | 1.886 | +1.053 pendientes originales y +283 nuevos de CAM |
| Concesiones BDNS canónicas | 705 | 2.364 | +1.659 netas; 1.661 IDs únicos devueltos, dos ya estaban en S49 |
| Eventos administrativos canónicos | 3.331 | 4.990 | +1.659; eventos no equivalen a concesiones |
| Concesiones con dirección documentada | 1.747 | 1.747 | +0 |
| Concesiones con parcela confirmada | 933 | 933 | +0; BDNS no aportó dirección/parcela directa ni cruce exacto |

S49 reportaba 1.602 comunidades en su resumen, mientras su conjunto de NIF oficiales contiene 1.603; se mantiene como denominador el recuento de identificadores verificados, no el total de filas de la tabla. El listado CAM 2021 ofrece dirección de intervención, expediente e importe, pero no nombre de comunidad ni fecha de concesión; su fecha «documento completo» no se interpreta como concesión. Las 315 filas se almacenan aparte y no se añaden como nuevas concesiones BDNS ni se presumen pagos.

## Administradores y rehabilitadores

- **Administradores:** se revisaron los 102 candidatos municipales que ya estaban en S49. Uno se verificó en la [página empresarial de Administración de Fincas Vicente Rojo](https://www.vrojo.com/administracion-de-fincas-inmobiliaria-vicente-rojo-madrid.html), que describe el servicio y publica oficina, teléfono y email en Madrid; se incorporó como una entidad y una oficina. No se infiere que preste servicio en toda la Comunidad ni se asignan comunidades gestionadas. El maestro queda con 62/63 teléfonos, 56/63 emails y 63/63 webs.
- **Discrepancia de origen:** el archivo de métricas del agente A declara 121 registros/candidatos, mientras el JSON de registros contiene 102 IDs únicos. Se toma el JSON como conjunto de observaciones; no se suman los 19 registros no representados.
- **Rehabilitadores:** 12 candidatos con evidencias de primera parte/asociación se guardan en la tabla de candidatos. Cinco tienen teléfono y cinco email publicados; seis tienen oficina indicada. No se promovieron a entidades canónicas porque queda pendiente confirmar razón social/identificadores y resolver duplicados. Cuatro referencias de proyecto tienen evidencia individualizada; diez declaraciones de obra son autopublicadas y no se tratan como verificaciones independientes.
- No se crearon relaciones administrador–comunidad, obra–parcela ni área de servicio por proximidad.

## Comunidades y BDNS

La fuente CAM es el [listado oficial de beneficiarios](https://sede.comunidad.madrid/medias/listado-beneficiarios-2021106pdf/download) de ayudas de rehabilitación/conservación/accesibilidad 2021. Se extrajeron 363 filas originales, de las cuales 315 tenían NIF H estricto y único; 48 filas no H o con identificador no válido se excluyeron del conjunto integrado. De los 315 NIF H, 32 ya estaban en S49 y 283 son nuevas identidades. El listado contiene dirección, municipio, expediente/solicitud, importe, año de construcción y fecha documental. No contiene denominación de comunidad en los campos publicados.

El agente BDNS consultó en serie, con checkpoints, los 1.053 NIF pendientes de la cohorte original S49 y después los 283 NIF CAM 2021 nuevos frente al maestro S49. No se repitió ningún NIF entre cohortes. Las respuestas incluyeron 1.661 IDs únicos de concesión; dos ya estaban en S49, por lo que la canonización añade 1.659 y alcanza 2.364 IDs BDNS. Se registraron cero fallos, cero colisiones de ID y cero candidatos de cruce geográfico exacto. No se atribuye ubicación de parcela usando solo el NIF beneficiario o coincidencia aproximada de dirección.

La cobertura profesional presente en las relaciones del maestro pasó de 26 a 26 municipios con oficina de administradores y de 31 a 31 municipios con servicio declarado; en rehabilitadores, de 21 a 21 con oficina y 29 a 29 con servicio declarado. Son ámbitos documentados del conjunto del maestro, no una prueba de cobertura completa de la Comunidad. Hay 179 municipios en el catálogo, pero no se obtuvo un censo provincial exhaustivo.

## Fuentes de acceso manual priorizadas

1. CAFMadrid: autorización escrita y exportación con relación persona–despacho y permisos de almacenamiento/uso analítico.
2. PresidenteDeLaComunidad: solicitar exportación licenciada, modelo de registros y metodología de actualización; sus conteos son declaraciones del operador, no empresas únicas verificadas.
3. OpenMercantil: revisar procedencia/licencia por fuente y ejecutar únicamente un piloto acotado tras ese análisis; el límite anunciado no da derecho a enumerar el catálogo.
4. Brekiadata: solicitar muestra y licencia para análisis privado, retención y deduplicación; no comprar hasta resolver la diferencia entre conteos publicados y derechos.
5. Directorio abierto de Alcobendas: revisar metadatos/condiciones y descargar por la vía oficial; aportaría cobertura municipal estructurada, no provincial.
6. Accesibilidad CAM 2025 y Plan Rehabilita: inspeccionar anexos públicos y usar solo vínculos documentales; para expedientes completos, seguir el canal formal y solo si se está legitimado.

Las acciones concretas y las demás fuentes investigadas están en el registro JSON. No se crearon cuentas, no se contactó a proveedores ni se realizó compra.

## Validación

- `python -m py_compile src/madrid_rehab/session50_master.py`
- `.venv/bin/ruff check src/madrid_rehab/session50_master.py src/madrid_rehab/session50_audit.py tests/test_session50_master.py`
- `PYTHONPATH=src .venv/bin/python -m unittest tests.test_session50_master -v`
- `PYTHONPATH=src .venv/bin/python -m madrid_rehab.session50_audit --output reports/session_50/final_metrics_NUEVO.json`
- Se validan NIF H, IDs de fuente únicos, URLs HTTPS, presencia de evidencia para candidatos, integridad SQLite, claves foráneas y unicidad canónica al consolidar.
- El auditor compara S49/S50 con consultas SQL de solo lectura y guarda hashes de entradas para reproducir recuentos y deduplicación.
- No se ejecutaron Streamlit, Playwright, pruebas globales ni regeneración de capas geográficas.

## Limitaciones

1. No existe una fuente abierta que haya demostrado ser un censo completo y reutilizable de administradores de toda la región.
2. El listado municipal de locales identifica actividades, no necesariamente entidades mercantiles únicas ni colegiación.
3. Los 12 rehabilitadores son candidatos, no altas canónicas.
4. La licencia de reutilización del PDF CAM 2021 no quedó establecida; sus filas permanecen privadas.
5. La lista CAM no aporta denominación, y no se confirmaron parcelas ni se cruzaron los casos con concesiones BDNS en esta sesión.
6. Las cifras de recuento del agente A contienen una discrepancia documentada.

## Archivos de sesión

- `src/madrid_rehab/session50_master.py`
- `src/madrid_rehab/session50_audit.py`
- `tests/test_session50_master.py`
- `data/private/session_50/` (salidas privadas de agentes y nueva base)
- `reports/session_50/quality_01.json`
- `reports/session_50/final_metrics.json`
- `reports/session_50/source_access_register.json`
- `docs/sesion_50_fuentes_pendientes_acceso.md`

**Comando local de reproducción de consolidación privada:**

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session50_master --output data/private/session_50/master_NUEVO.sqlite --report reports/session_50/quality_NUEVO.json
```

El comando exige rutas nuevas porque las bases e informes S50 son inmutables.
