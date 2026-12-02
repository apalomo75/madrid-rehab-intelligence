# Sesión 55B — Auditoría retrospectiva y admisión flexible

## Resultado

Se revisaron las colas de candidatos y observaciones locales heredadas de S45–S54, sin búsquedas nuevas ni consultas BDNS. Se creó una base S55B privada a partir de una copia verificada de S54. La vía de admisión flexible conserva registros parciales sin alterar el censo canónico ni las definiciones de concesión, obra y parcela.

La tabla de S54 ya contenía 94 perfiles con rol de administrador (85 despachos normalizados) y 63 perfiles con rol de contratista. Se usan esos recuentos SQL como línea base de esta consolidación, aunque informes de sesiones anteriores publicaron cifras con definiciones y fechas distintas.

| Categoría | Antes (S54) | Recuperado en S55B | Después / resultado |
|---|---:|---:|---:|
| Perfiles administrador canónicos | 94 | 0 nuevos | 94 |
| Despachos administrador normalizados | 85 | 0 nuevos | 85 |
| Referencias administrativas recuperadas | — | 92 nivel D | 92 en el carril de prospectos; no son despachos verificados |
| Contactos administrativos recuperados | — | 0 con teléfono/correo/web | 0 contactos nuevos |
| Rehabilitadores canónicos | 63 | 0 nuevos | 63 |
| Prospectos rehabilitadores | — | 7, nivel B | 7; contacto publicado, actividad residencial aún desigual |
| Comunidades NIF H acreditadas | 2.634 | 0 nuevas | 2.634 |
| Filas oficiales identificadas como comunidad, identificador no H | — | 21, nivel C | 21 observaciones; no equivalen a 21 comunidades únicas ya reconciliadas |
| Referencias de beneficiario sin tipo de entidad confirmado | — | 87, nivel D | 87; no se cuentan como comunidades |
| Concesiones BDNS canónicas | 2.364 | 0 nuevas | 2.364 |
| Eventos administrativos consolidados | 4.990 | 0 nuevos | 4.990 |
| Observaciones parciales de ayudas en el carril S55B | 0 en esta tabla nueva | 108 | 108, separadas de concesiones canónicas |
| Observaciones S54 en `grant_observation` | 5.302 | 0 añadidas a esa tabla | 5.302 |

La importación procesó **315 filas de evidencia**: 92 referencias de administradores, 7 prospectos rehabilitadores, 21 filas que identifican expresamente comunidades, 87 referencias de beneficiarios con tipo de entidad sin confirmar y 108 observaciones de ayudas. La base guarda **207 prospectos/referencias** y **108 observaciones de ayuda** en tablas S55B separadas. No hubo crecimiento de entidades canónicas, NIF H ni concesiones BDNS. Los 4.990 `grant_event` son eventos administrativos, no 4.990 concesiones; la base contiene 2.364 identificadores BDNS canónicos.

## Profesionales recuperados

### Administradores

De las 102 filas del censo municipal ya revisadas en S50/S51, 3 estaban integradas en S54, 7 eran duplicados confirmados y **92 permanecían como referencias sin verificar**. Se recuperaron esas 92 en nivel D gracias al rótulo/local y la fuente municipal trazable. Ninguna tiene canal telefónico, correo o web en el lote; no se presentan como contactos ni despachos confirmados.

En las 92 referencias hay **30 coincidencias débiles de nombre** pendientes de revisión manual y 62 sin coincidencia fuerte anotada. Se conservan sin fusionar. Las 102 filas S50 y el lote S51 son la misma población de origen, no 204 establecimientos. Las 7 referencias duplicadas continúan en la evidencia histórica y en el registro de auditoría, pero no se reingresan como entidades.

### Rehabilitadores

Se conservaron **7 prospectos contactables** en nivel B conforme a la nueva regla nombre distinguible + teléfono/correo/web profesional publicado: 6 tienen teléfono y correo publicados, y 3 tienen web; existe solapamiento entre canales. Ninguno se añadió a los 63 contratistas canónicos.

La revisión anterior clasificaba 5 como C y 2 como D. S55B los mueve al carril B de contacto, sin certificar por ello especialización residencial: cinco tienen servicios residenciales relevantes declarados; Navacon requiere evidencia de trabajo residencial en comunidades e Incidencias Madrid no aporta contactos visibles ni obras nombradas. Se mantienen **3 observaciones de obra sin confirmar**. Dos empresas identificadas en contratación pública se conservaron solo como contexto y no se promovieron a rehabilitadoras residenciales privadas.

## Comunidades, beneficiarios y ayudas

- **21 filas PRA 2023** nombran expresamente una comunidad de propietarios y contienen identificador fiscal publicado no-H, dirección y expediente. Se admiten como observaciones nivel C; no se convierten en NIF H.
- **87 filas de listados oficiales de 2019** contienen un identificador no H, expediente, dirección, cuantía y fecha de «documentación completa». Se recuperan como referencias de beneficiario nivel D porque la fila fiscal por sí sola no acredita que el beneficiario sea una comunidad de propietarios.
- Los 108 registros anteriores se conservan también como **observaciones de ayuda**: 21 del listado PRA 2023 y 87 de los listados autonómicos 2019. Las 108 tienen una dirección textual publicada; ninguna tiene parcela confirmada en esta sesión.
- Para los 87 expedientes de 2019 se comprobó el cruce con observaciones S54 por identificador + importe en céntimos: cero coincidencias exactas. Esto no descarta modificaciones de NIF o cuantía en otra fuente.
- Las listas no acreditan pago ni finalización de obras. La fecha «documentación completa» no se interpreta como fecha de concesión. Las 21 filas PRA se conservan como presencia en listado de beneficiarios, no como pago ejecutado.
- No se añadió ninguna concesión BDNS canónica ni se consultó la BDNS.

## Política aplicada y límites de admisión

Los niveles miden evidencia y disponibilidad para el análisis, no probabilidad de compra:

- **A:** hecho/entidad verificado por fuente oficial o de primera parte.
- **B:** entidad distinguible con canal profesional publicado; puede quedar pendiente confirmar el alcance de su actividad.
- **C:** prospecto o comunidad con evidencia trazable y campos relevantes pendientes.
- **D:** referencia rastreable que requiere comprobar identidad o naturaleza.
- **X:** información inventada, sin fuente, duplicado exacto sin nuevo valor, uso prohibido o dato personal innecesario.

La admisión flexible vive en tablas privadas `session55b_prospect` y `session55b_aid_observation`. No cambia las entidades profesionales verificadas, la tabla comunitaria NIF H, `grant_event`, `grant_observation` ni las relaciones edificio/paquete existentes. Ubicación de oficina, servicio declarado, obra y gestión de una comunidad siguen siendo relaciones distintas.

### Datos pendientes o no recuperables

- Se detectaron **113 filas agregadas ARRU/Sierra Norte** mencionadas en un artefacto anterior, pero no hay evidencia individual fila por fila en los archivos locales. No se fabricaron registros.
- Un issue de los 22 reportados en la extracción del anexo de ascensores no pudo reconciliarse con una fila recuperada.
- Los derechos de redistribución de varios PDF oficiales y de páginas empresariales no están acreditados. Se conservan solo para análisis local privado; no se incorporan a un paquete público.
- Las 30 posibles coincidencias débiles del censo y la relación de los dos prospectos rehabilitadores más inciertos requieren revisión; no se fusionaron ni se promocionaron a especialistas verificados.
- Los 127 prospectos S53, 14 candidatos S54 y las tablas de revisión anteriores permanecen intactos dentro de la copia S55B; las cifras de S55B no los vuelven a sumar como nuevas entidades.

## Validación

- Copia inicial de S54: `data/private/session_55b/backups/master_session54_baseline.sqlite`; verificación previa `quick_check=ok`, cero violaciones FK.
- Nueva base autoritativa: `data/private/session_55b/master_session55b_final_06.sqlite`; `PRAGMA integrity_check=ok`, `PRAGMA foreign_key_check` sin filas. Los intentos de construcción intermedios se conservaron en `data/private/session_55b/backups/intermediate_builds/`, no se borraron.
- Unicidad comprobada de IDs de origen en las tablas nuevas; 0 IDs duplicados en las 108 observaciones de ayuda.
- Ruff sobre módulos y prueba nuevos: correcto.
- 7 pruebas S55B y 5 pruebas de regresión S54: **12 correctas**.
- Comprobación de `.gitignore`: `data/private/` y `reports/` están excluidos de Git; los ficheros con registros/contactos quedaron con permisos locales `0600`. No se inició Streamlit ni Playwright.

## Archivos

- Código: `src/madrid_rehab/session55b_admission.py`, `src/madrid_rehab/session55b_master.py`.
- Pruebas: `tests/test_session55b_admission.py`.
- Informe y métricas: `reports/session_55b/recovered_records.csv`, `admission_policy_audit.json`, `before_after_metrics.json`.
- Datos privados: `data/private/session_55b/recovered_prospects.json`, base SQLite y subdirectorios de auditoría A–E.
- Política permanente agregada al final de `AGENTS.md`; se preservó el texto previo y se hizo copia de seguridad.

Ejecución reproducible con una ruta de salida nueva:

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session55b_master \
  --destination data/private/session_55b/master_replay_NUEVO.sqlite \
  --reports reports/session_55b/replay_NUEVO
```
