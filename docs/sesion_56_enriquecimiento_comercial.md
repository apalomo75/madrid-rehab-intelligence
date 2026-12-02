# Sesión 56 — Enriquecimiento comercial flexible

## Alcance y protección de datos

Se compararon S54 y S55B antes de consolidar. Ambas bases pasan `integrity_check`, no presentan errores de claves foráneas y las tablas comunes contienen los mismos esquemas y registros; S55B añade sus tablas de admisión flexible. No se encontró una base SQLite separada de S55. La base S55B no se modificó. La política de admisión flexible ya consta en `AGENTS.md` y se aplica aquí sin rebajar la veracidad de los niveles A–D ni las restricciones de fuente.

La copia final privada es `data/private/session_56/master_session56_final_04.sqlite`. Se construyó desde `data/private/session_55b/master_session55b_final_06.sqlite`; las versiones anteriores de las bases y los primeros artefactos de construcción se conservaron. La base maestra conserva los registros canónicos y añade tablas de observaciones de enriquecimiento, reconciliación comunitaria y enriquecimiento de ayudas. No se añadieron datos personales privados de UCI, no se contactó a empresas y no se intentó acceso restringido.

Los datos de contacto y los derivados de directorios de terceros se mantienen en el área privada. La consulta pública segura excluye registros sin autorización de reutilización pública explícita. Los campos ausentes permanecen vacíos; ubicación de oficina, servicio declarado y actuación documentada son relaciones distintas.

## Crecimiento y cifras

La consulta S56 deduplica por identificador canónico o dominio web exacto, no por parecido del nombre. Así, `administrator_directory_rows` es el número de fichas de consulta tras deduplicación fuerte, no un censo exhaustivo de empresas únicas. Persisten posibles duplicados que requieren revisión manual.

| Indicador | Base S55B | Consulta S56 | Variación / lectura |
|---|---:|---:|---|
| Perfiles canónicos de administrador | 94 | 94 | 0 entidades nuevas en la tabla canónica |
| Despachos canónicos | 85 | 85 | 0 |
| Administradores verificados A en consulta | 94 | 99 | +5 prospectos con evidencia A; la tabla canónica sigue en 94 perfiles |
| Administradores con algún canal | 100 | 119 | +19 fichas con teléfono, email o web |
| Administradores con canal y nivel A/B | 95 | 113 | +18 netos; el crecimiento total de canales incluye el tratamiento de candidatos y duplicados fuertes |
| Teléfono / email / web de administrador | 98 / 88 / 99 | 117 / 94 / 108 | +19 / +6 / +9 observaciones en resultados deduplicados |
| Fichas de administrador en consulta | 195 | 190 | −5 tras deduplicación fuerte; no son entidades empresariales todas verificadas |
| Rehabilitadores canónicos | 63 | 63 | 0 nuevos contratistas canónicos |
| Rehabilitadores con contacto en consulta | 70 | 70 | 63 canónicos y 7 prospectos; los siete fueron reexaminados, sin crecimiento neto del recuento |
| Comunidades con NIF H | 2.634 | 2.634 | 0 nuevas |
| Comunidades sin NIF en el carril comercial | 21 | 21 | 21 referencias retenidas; ninguna reconciliación confirmada en S56 |
| Concesiones BDNS canónicas | 2.364 | 2.364 | 0 nuevas |
| Observaciones parciales de ayudas | 108 | 108 | Las 108 se cotejaron con observaciones previas; ninguna entidad nueva |

La suma de canales no equivale a empresas únicas. Las 19 fichas adicionales con algún canal incluyen prospectos A/B y se mantienen separadas cuando no existe identificador fuerte suficiente para fusionarlas. No se reclasifica como administrador verificado una coincidencia de rótulo, domicilio o directorio por sí sola.

## Administradores

Se conservaron las 92 referencias iniciales del censo municipal. Se revisaron individualmente 74 identificadores distintos: 14 en la primera revisión y 60 en tres lotes adicionales; quedan 18 sin revisión individual. Los lotes añadidos están en `data/private/session_56/admins/` y sus cifras y evidencia quedan incorporadas en el registro privado de fuentes.

En los resultados de consulta hay 99 fichas de nivel A, 14 B, 24 C y 53 D. Nivel B significa canal profesional utilizable, pero no necesariamente verificación independiente del vínculo al rótulo o de actividad vigente. De las fichas C/D, 71 siguen sin ningún canal y seis contienen un canal débil/candidato que no eleva su clasificación. Los niveles C y D permanecen visibles como prospectos/referencias. No se confirmó ninguna relación administrador–comunidad ni se derivó área de servicio por proximidad. Tres enlaces fuertes a entidades canónicas se conservaron como enriquecimientos y no como altas.

La primera pasada identificó siete prospectos de contacto nuevos fuera de coincidencias canónicas; los lotes sucesivos aportaron los contactos restantes. El crecimiento neto reproducible de fichas con algún canal frente a S55B es 19. Hay candidatos de directorios secundarios y domicilios coincidentes que requieren verificación telefónica/manual antes de tratar la identidad o contacto como confirmados.

## Rehabilitadores

Se revisaron siete prospectos existentes de S55B: los siete tienen teléfono y correo en la información consolidada, seis tienen web, seis muestran señales de adecuación residencial y uno mantiene actividad residencial por confirmar. El censo canónico permanece en 63. No se adjudica ninguna obra individual: el lote no aportó una obra residencial nominada con evidencia independiente suficiente.

## Comunidades y ayudas

Las 21 referencias oficiales comunitarias se conservaron. No hubo coincidencias exactas de NIF H, identificador o expediente ni altas nuevas de comunidades confirmadas. Una coincidencia de dirección `SAN ANDRES, 1` permanece como candidata sin fusionar por discrepancia de código postal; las otras 20 no se reconciliaron. No se imputaron municipio, barrio, parcela ni NIF.

Las 108 observaciones de ayudas coinciden con registros ya presentes en S55B: 0 concesiones nuevas. El lote tiene dirección textual en 108 casos y municipio documentado en 87; 21 conservan código postal/dirección sin municipio y ninguna obtiene barrio nuevo. No se equiparan estos registros con pago ni finalización. En el conjunto de consultas, 394 de las 2.472 ayudas/concesiones tienen municipio o dirección y 115 tienen relación de parcela confirmada; son cifras acumuladas, no crecimiento S56. El número de parcelas se toma de relaciones existentes con evidencia confirmada.

## Consultas comerciales preparadas

`src/madrid_rehab/session56_commercial_queries.py` ofrece `list_professionals`, `list_communities`, `list_aids` y `commercial_summary`. Admite filtros por tipo, municipio, barrio, nivel, contacto, especialidad y tipo de relación territorial. Una ficha sin localización sigue en el listado sin inventar coordenadas. Las ayudas sin parcela y las comunidades sin NIF son consultables en carriles separados.

Reproducir la consolidación en un destino privado nuevo (no reutilizar un archivo existente):

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session56_master \
  --destination data/private/session_56/master_replay_NUEVO.sqlite \
  --reports reports/session_56/replay_NUEVO
```

Para integrar más adelante en Streamlit, abrir la base con SQLite en modo solo lectura y consumir esas funciones desde la vista territorial existente. Exponer selectores de tipo, municipio/barrio, nivel y canal de contacto; conservar en la ficha el tipo de relación y su fuente. No mostrar teléfonos/emails en el paquete público hasta resolver licencia, finalidad y permisos de cada fuente. Esta sesión no modifica Streamlit.

## Validación reproducible

- `PYTHONPATH=src .venv/bin/python -m unittest tests.test_session56_commercial_queries -v` — 9 pruebas, correctas.
- `.venv/bin/ruff check src/madrid_rehab/session56_commercial_queries.py src/madrid_rehab/session56_master.py tests/test_session56_commercial_queries.py` — correcto.
- La construcción S56 conserva exactamente los recuentos canónicos S55B: 94 perfiles admin, 85 despachos, 63 rehabilitadores, 2.634 NIF H, 2.364 concesiones, 4.990 eventos administrativos y 5.302 observaciones.
- La base final pasa `PRAGMA integrity_check` y `PRAGMA foreign_key_check` (0 errores). La procedencia se registra con SHA-256 de S55B.
- El código y las pruebas no abren Streamlit ni Playwright. Datos privados y salidas con contactos tienen permisos locales `0600`; `data/private/` y `reports/` están excluidos de Git.

## Pendientes

Quedan 18 referencias de administrador sin revisión individual; 29 antiguas coincidencias nominales débiles de S55B siguen sin resolución; no se acreditaron carteras de comunidades para administradores ni zonas de servicio adicionales. La reconciliación exacta de las 21 comunidades dio cero coincidencias. Debe revisarse manualmente el contacto de fuentes secundarias y sus condiciones de reutilización antes de cualquier exposición fuera del entorno privado. Los siete prospectos rehabilitadores ya tenían contacto en la línea base, por lo que su revisión no elevó el total de contactos ni los 63 contratistas canónicos.
