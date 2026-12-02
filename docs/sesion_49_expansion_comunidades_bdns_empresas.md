# Sesión 49 — ampliación de comunidades, BDNS y empresas

**Comprobación:** 1 de diciembre de 2026  
**Ámbito:** adquisición privada, consolidación y auditoría; sin cambios de Streamlit.

## Resultado S48 → S49

| Indicador | S48 | S49 | Variación / criterio |
|---|---:|---:|---|
| Administradores canónicos | 62 | 62 | 0 nuevos verificados |
| Candidatos de establecimientos de administración | 0 integrados como candidatos | 102 | Tabla separada; no son administradores confirmados |
| Rehabilitadores | 39 | 42 | +3 únicos, verificados con webs empresariales |
| Comunidades con NIF H acreditado por fuentes oficiales | 1.603 recalculado | 1.603 | +0 comunidades; la unión S46/S47 corrige el 1.602 del resumen S48 |
| Filas de comunidad en SQLite | 1.605 | 1.605 | +0; dos NIF H no corroborados por el conjunto oficial siguen sin resolver |
| NIF consultados en BDNS, nuevos en S49 | — | 400 | 400 completados; sin fallos |
| NIF completados, checkpoint acumulado | 150 antes de S49 | 550 | 150 heredados + 400 nuevos |
| Identificadores canónicos de concesión BDNS | 189 | 705 | +516 únicos frente al maestro S48 |
| Eventos administrativos canónicos | 2.977 | 3.331 | +354 netos; no equivale al número de concesiones |
| Concesiones BDNS con dirección acreditada | 124 estimadas por diferencia | 286 | +162 cruces exactos al anexo Ascensores |
| Concesiones con parcela confirmada | 57 estimadas por diferencia | 115 | +58 relaciones parcelarias nuevas confirmadas |

**Reconciliación de comunidades y consultas.** El informe S48 indicaba 1.602 comunidades y 149 NIF consultados. La unión reproducible de los 344 NIF del anexo oficial de Ascensores y los 1.303 del inventario oficial S47, menos 44 solapamientos, da **1.603 NIF H distintos**. La base S48 contiene 1.605 filas; dos NIF H no se corroboran en esas fuentes y siguen sin resolver. El checkpoint BDNS S47 conserva 150 NIF completados; se mantuvo como línea base y no se repitieron. Por ello, el acumulado de 550 usa el checkpoint, y no la cifra resumida de 149.

**Concesiones y eventos no son la misma unidad.** Las 516 concesiones nuevas quedaron vinculadas por NIF a comunidades verificadas mediante 516 relaciones comunidad–concesión. De ellas, 162 tuvieron además cruce exacto con expedientes del anexo Ascensores por convocatoria, importe y fecha. Esos 162 eventos ya existían como observaciones administrativas: se canonizaron bajo el ID BDNS en lugar de contarlos una segunda vez. Por eso se incorporan 516 IDs de concesión, pero los eventos canónicos crecen en 354. La consulta recuperó 516 filas únicas para 392 NIF con resultados; ocho de los 400 NIF completados no devolvieron concesiones.

Las 516 concesiones superaron un filtro textual explícito de rehabilitación residencial, accesibilidad, ascensores, vivienda o eficiencia. Todas son concesiones históricas anteriores a 2027: **no representan convocatorias futuras ni nuevas oportunidades de solicitud**. Los 162 vínculos con dirección y 58 con parcela proceden exclusivamente del cruce exacto revisado con Ascensores; no se asignó ubicación por proximidad ni por nombre parecido. Queda pendiente comparar IDs y evidencias con PRTR y Plan Rehabilita para detectar posibles relaciones entre fuentes.

## Fuentes y rendimiento

| Fuente | Registros obtenidos | Entidades únicas | Nuevos incorporados | Contactos | Restricciones y calidad |
|---|---:|---:|---:|---|---|
| [API oficial BDNS](https://www.infosubvenciones.es/bdnstrans/GE/es/concesiones/consulta) | 400 NIF completados en S49 | 516 IDs de concesión nuevos | 516 concesiones; 162 cruces exactos | No aplica | Lotes limitados a 100; paginación, checkpoint por NIF y parada ante anomalías. 0 fallos, duplicados o conflictos. Quedan 1.053 NIF oficiales pendientes; los 194 pendientes de Ascensores se completaron. |
| [Censo de locales y actividades del Ayuntamiento de Madrid](https://datos.madrid.es/dataset/200085-0-censo-locales/resource/200085-1-censo-locales) | 122 filas API | 111 locales; 102 locales activos con rótulos explícitos de administración/gestión de fincas | 102 candidatos de oficina; **0 administradores verificados** | 0 teléfonos, emails o webs | Licencia CC BY 4.0. Solo Madrid capital; rótulo y actividad no prueban sociedad, profesional colegiado, servicios vigentes ni comunidades gestionadas. Dos candidatos tienen coincidencia nominal que requiere revisión. |
| [ANERR, empresas asociadas](https://www.anerr.es/empresas-asociadas/) y webs de empresa | 23 entradas revisadas | 3 nuevas empresas rehabilitadoras verificadas | 3 rehabilitadores | 3 teléfonos, 2 emails, 3 webs | ANERR sirvió para descubrir; se cotejaron campos en [AR Rehabilitación](https://arrehabilitacion.com/), [INACON](https://inaconingenieria.es/) y [Refordomus](https://refordomus.es/). No es un censo. Un proyecto residencial autodeclarado se acredita solo a nivel municipal. |
| [Facilita Madrid, hoja Excel](https://facilitamad.es/profesionales-2/quien-me-puede-ayudar/) | 82 nodos de fila / 77 organizaciones | No se clasifican como contratistas residenciales | 0 | No integrados | Hoja orientada a rehabilitación de edificios públicos; no se verificó licencia de reutilización. Captura guardada en almacenamiento privado. |
| [Contratación pública de la Comunidad de Madrid](https://contratos-publicos.comunidad.madrid/perfil-contratante/datos-abiertos) | 0 | 0 | 0 | No aplica | La fuente anuncia XML/ATOM y exportación CSV de hasta 50.000 filas; no se descargó un extracto filtrado. La adjudicación de obra pública no acredita por sí sola rehabilitación de comunidades residenciales. |
| [Directorio estadístico de empresas de la Comunidad de Madrid](https://iestadis.edatos.io/statistical-operations-external/operations/268) | 0 | 0 | 0 | No aplica | La ficha describe variables regionales de empresas y establecimientos, pero el recurso solicitó inicio de sesión; no se verificó descarga de microdatos ni licencia para un directorio empresarial. |
| [Proveedor de bases de datos inmobiliarias](https://basesdedatosdeempresas.es/base-de-datos/inmobiliarias/) | Muestra pública: 10 registros nacionales | No demuestra administradores de fincas | 0 | No integrados | La página anuncia 2.212 filas de Madrid en una categoría mixta inmobiliaria/administración; la muestra revisada no incluye Madrid. CSV/XLSX de pago y condiciones dependientes de fuentes subyacentes. No se compró ni se creó cuenta. |

El conjunto municipal oficial contiene 407.686 locales y 225.975 filas de actividad en la consulta del 1 de diciembre de 2026. La selección por cuatro términos produjo 122 filas; la deduplicación por `id_local` dejó 111 establecimientos. Se excluyeron los inactivos y las etiquetas sin mención explícita suficiente; quedaron 102 candidatos distribuidos en 20 distritos y 57 barrios. No se promovieron a la tabla de profesionales. La fuente lista dirección y actividad, pero no contacto.

## Integración y calidad

- La nueva base privada parte de `data/private/session_48/master_03.sqlite` y queda en `data/private/session_49/master_08.sqlite`. La copia anterior S48 y las capturas S47 no se sustituyeron. Los ficheros `master_01`–`master_07` son derivados intermedios de esta sesión; usar `master_08`.
- Las concesiones BDNS se incorporan como observaciones con beneficiario/NIF y convocatoria, fecha e importe originales. Las relaciones geográficas se añaden solo si el cruce oficial exacto lo acredita.
- Los 102 establecimientos se conservan en `session49_admin_candidate`, separados de `professional`. Dos coincidencias nominales quedan en `session49_duplicate_candidate` como candidatas de revisión, no fusiones.
- Los tres rehabilitadores tienen web; los tres tienen teléfono profesional y dos email publicado. Dos nuevas oficinas se ubican en Madrid capital. Una empresa declara cobertura regional; otra publica trabajo terminado en Majadahonda, autodeclarado y sin portal/comunidad exactos.
- Cobertura heredada de administradores: 26 municipios con oficina y 31 con servicio declarado. S49 no aumenta esos valores. La cobertura de candidatos del censo municipal es exclusivamente Madrid capital.
- Cobertura heredada de rehabilitadores tras integrar S49: 21 municipios con oficina y 29 con servicio municipal declarado; estas cifras no equivalen a municipios con obras documentadas.
- El checkpoint conserva 550 NIF completados acumulados, no contiene fallos y deja 1.053 NIF verificados sin consultar. Los 400 completados en S49 están dentro de la unión oficial; el lote cubrió 194 NIF de Ascensores y 206 de otros anexos.
- No se confirmó ningún duplicado empresarial. Hay dos posibles duplicados de nombres de candidatos de oficina pendientes. Los dos NIF comunitarios no corroborados por los anexos siguen sin promoverse.
- Todas las concesiones nuevas son históricas. La búsqueda de homólogos en Plan Rehabilita y PRTR queda pendiente; no se declara ausencia de duplicados entre fuentes.

## Pruebas y reproducibilidad

Ejecutado:

- `.venv/bin/ruff check src/madrid_rehab/session49_expansion.py tests/test_session49_expansion.py` — correcto.
- `.venv/bin/ruff format src/madrid_rehab/session49_expansion.py tests/test_session49_expansion.py` — correcto.
- `PYTHONPATH=src .venv/bin/python -m unittest tests.test_session49_expansion -v` — 5 pruebas correctas: unión y prioridad de NIF, integridad/solo-lectura del checkpoint S47, screening temporal/relevancia, deduplicación de filas de locales y registro como candidato, e importación/evidencias de rehabilitadores.
- Construcción de maestro y reproducción: `master_07.sqlite` y `master_08.sqlite` tienen el mismo SHA-256; `quality_07.json` y `quality_08.json` también coinciden byte a byte.
- `PRAGMA quick_check=ok`, cero violaciones de claves foráneas; 62 administradores, 42 rehabilitadores, 102 candidatos, 3.331 eventos y 705 IDs BDNS en el maestro S49.
- Archivos privados y checkpoint con permisos `0600`; el directorio S49 con `0700`. `git check-ignore` confirma que `data/private/` y `reports/` están fuera de Git.
- No se inició Streamlit/Playwright, no se regeneraron capas geográficas, no se consultaron datos internos de UCI, ni se investigaron las interfaces técnicas de CAFMadrid, PresidenteDeLaComunidad o Brekiadata.

La tabla de métricas reproducible está en [`reports/session_49/quality_08.json`](../reports/session_49/quality_08.json); la auditoría de fuentes en [`reports/session_49/source_audit.json`](../reports/session_49/source_audit.json). La base SQLite y los datos fila a fila permanecen ignorados por Git en `data/private/session_49/`.

## Próximas ampliaciones con mayor rendimiento

1. Continuar el checkpoint BDNS con lotes de hasta 100: quedan 1.053 NIF H oficiales verificados. El siguiente comando reanuda y excluye lo ya consultado: `PYTHONPATH=src .venv/bin/python -m madrid_rehab.session49_expansion query --limit 100`.
2. Verificar los 102 candidatos municipales frente a razón social/web, completar contactos publicados y deduplicar solo con identificadores fuertes; el conjunto del Ayuntamiento solo cubre Madrid capital.
3. Buscar fuentes equivalentes en ayuntamientos de los otros 178 municipios, priorizando sus CSV/API y conservando la misma separación entre establecimiento y empresa.
4. Auditar cruces BDNS–PRTR–Plan Rehabilita por identificadores oficiales, manteniendo separados concesión, evento, expediente y parcela.
5. Explorar el directorio estadístico empresarial únicamente si la Comunidad habilita una exportación autorizada; no eludir el inicio de sesión.
6. Evaluar la contratación autonómica con un extracto acotado por adjudicaciones residenciales concretas y evidencia de ejecución, no solo el objeto genérico del contrato.

## Artefactos

- Código y pruebas: `src/madrid_rehab/session49_expansion.py`, `tests/test_session49_expansion.py`.
- Maestro privado final: `data/private/session_49/master_08.sqlite`.
- Checkpoint BDNS reanudable: `data/private/session_49/bdns/checkpoint.json`.
- Respuesta filtrada del censo municipal y webs/captura de fuentes: `data/private/session_49/`.
- Métricas: `reports/session_49/quality_08.json`, `reports/session_49/source_audit.json`, `reports/session_49/final_validation.json`.

No se modificaron pantallas, paquete público, datos originales S47/S48 ni snapshots geográficos. No se hicieron compras, commit, push ni despliegue.
