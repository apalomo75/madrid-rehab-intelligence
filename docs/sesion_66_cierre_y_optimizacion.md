# Sesión 66 · Cierre y adquisición incremental

La base privada se guarda en `data/private/session_66/master_session66.sqlite`. Los resultados y controles reproducibles están en `reports/session_66/`.

## Recuperación

La principal del corte preliminar contenía 3.843 claves documentales. La candidata contenía la copia SQLite de S65 con 2.097 identidades comerciales, 5.685 comunidades H y 5.792 eventos de ayuda. Ambas pasaron `quick_check` y el control de claves foráneas antes de la reanudación. No había escritores ni ficheros WAL/journal activos al retomar. La candidata permitió usar las versiones finales de los lotes corregidos sin otra copia de la base ni reimportar la fusión BOTDOT. La principal preliminar se conserva como respaldo.

Se reutilizaron los manifiestos y los registros finales de la adquisición ya iniciada. INSPIRE AD tenía un par completo para 172 recursos municipales. Se recuperaron 1.073.574 filas transformadas del primer recurso CEEE usando el manifiesto ya escrito, el hash del ZIP y el límite entre fuentes del archivo interrumpido. Se acabaron los otros tres recursos con los originales locales. El lector conserva los campos y su localizador y trata las codificaciones por recurso. Los bytes originales siguen disponibles en caso de texto ilegible. Los ficheros parciales de PLACSP quedan fuera de la ingesta.

BORME Madrid 2021 dejó 365 checkpoints y 133 observaciones normalizadas de 246 documentos. Los 84 XML productivos no estaban conservados en el área local. Queda pendiente su cotejo por SHA-256. Los lotes 2022–2023 sí disponen de capturas verificables para todas las observaciones admitidas. La recuperación no ejecutó agentes, descargas ni búsquedas externas.

## Resultados

| Indicador | S65 | S66 | Aumento |
| --- | ---: | ---: | ---: |
| Administradores identificados | 930 | 1.025 | +95 |
| Rehabilitadores identificados | 791 | 909 | +118 |
| Auxiliares y proveedores identificados | 376 | 651 | +275 |
| Comunidades NIF H | 5.685 | 5.848 | +163 |
| Eventos canónicos de ayuda | 5.792 | 5.872 | +80 |
| Concesiones BDNS canónicas (subconjunto) | 2.428 | 2.508 | +80 |
| Proyectos canónicos | 47 | 47 | +0 |

- **Profesionales.** 488 altas privadas distinguibles, 228 con canal publicado y 260 sin canal. Se añadieron evidencias a 79 identidades preexistentes y 277 combinaciones nuevas de identidad, tipo y valor de canal. RITE, ECU y los registros regionales conservan la habilitación concreta. Los actos BORME conservan su fecha y su carácter histórico.
- **Comunidades.** 18 referencias literales nuevas sin NIF y 15 fichas con literal incompleto. Otras 5 contienen un identificador que requiere revisión. El cotejo de 5.796 claves S65 produjo 174 candidatos basados en municipio, vía y número. Ninguno se fusionó por ese criterio.
- **Ayudas y actuaciones.** 443 observaciones de concesiones, incluidas las evidencias SNPSAP y el registro municipal. Las 80 altas canónicas se apoyan en el identificador SB publicado. Se conservaron 2 actos del programa Renove. Los cortes de licencias y declaraciones fueron idénticos a S65. Entraron 1.021 autorizaciones demaniales, 2.007 observaciones contractuales y 3 actuaciones de obra pública en curso. El estado conserva el tipo de acto original. Ninguna autorización por sí sola acredita ejecución.
- **ITE/IEE.** 1.241 obligaciones de Colmenar Viejo, Alcobendas, Rivas-Vaciamadrid y Pozuelo de Alarcón. Conservan período, alcance y localizador. Las órdenes estructurales municipales de Madrid cotejadas ya estaban representadas en S10/S65.
- **Territorio.** 595.965 identificadores AD distintos de las capturas oficiales, con 101.454 claves S65 cotejadas exactamente. Se conservaron 863.089 códigos CEEE distintos, con 3.546 cotejos adicionales sobre claves S65. La reconciliación RC14 acredita el código publicado en su ámbito. Los códigos de registro, parcelas, direcciones y edificios conservan identidades propias.
- **Relaciones.** 109.088 enlaces verificados en su alcance documental, 2.345 afirmaciones documentadas, 7 declaradas y 207 candidatas. La mayoría de los enlaces verificados son comparaciones de identificadores territoriales, con los enlaces de beneficiario, roles de contrato e identificadores municipales desglosados en el CSV.
- **Productividad.** 514 recursos, 30 lotes, 1.830.569 ocurrencias de fuente y 1.464.501 claves documentales. La diferencia entre ocurrencias y claves conserva las múltiples apariciones de un mismo identificador. Los volúmenes examinados y las altas netas por fuente están en el CSV de productividad.

## Validación

SQLite devolvió `ok` en `integrity_check` y cero infracciones de claves foráneas. Se cotejaron las filas y el esquema de 109 tablas S65. El replay real produjo cero escrituras. Ruff focalizado, 11 pruebas S66 y 18 pruebas S65 pasaron. El texto de 1 ocurrencias CEEE contiene un carácter de sustitución por codificación. Los originales con hash se conservan.

Se reutilizó el resultado de la única suite general del trabajo anterior, que ejecutó 792 pruebas. Registró un error por ausencia del ZIP de Plan Rehabilita, un error del widget `postal_complement` y un fallo en `test_plan_permission_does_not_open_prtr`. La recuperación no volvió a ejecutar esa suite.

## Reproducción local

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session66_master
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session66_reports --validate
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_session66*.py' -v
.venv/bin/ruff check src/madrid_rehab/session66*.py tests/test_session66*.py
```

El importador verifica el SHA-256 de cada captura al darle de alta. Guarda cada original con URL, condiciones, fecha, localizador y ocurrencias. Cada lote y su checkpoint se confirman en la misma transacción de escritura. El checkpoint registra las huellas SHA-256 del manifiesto y del JSONL, las filas de entrada y las claves nuevas. Un reintento sin cambios verifica esas huellas y salta el lote sin volver a normalizar ni escribir. Una alteración de un lote ya incorporado exige un lote posterior explícito. Para un replay independiente, usar un destino nuevo con `--output` y los pares preservados. La transformación CEEE también salta recursos con pares completos. Al retomar una operación interrumpida, comprobar los totales y el hash de la captura antes de reutilizar un par.

## Motor local para las siguientes sesiones

El importador y los adaptadores S65/S66 forman el prototipo local de normalización e integración. Esta recuperación valida el tramo de staging a SQLite. La programación de revisiones remotas y la autorización por fuente se diseñan a continuación y no se ejecutaron.

| Componente | Diseño operativo |
| --- | --- |
| Registro | SQLite local con una fila por fuente estable y otra por versión. La fuente registra identificador, URL de catálogo, tipo, formato, periodicidad, última revisión, última descarga completa, último SHA-256, ETag, Last-Modified, estado, atribución, licencia/condiciones, permiso para descargar, nombre del parser y próxima revisión. Un registro de recursos permite varios archivos por catálogo. |
| Adquisición | Un CLI Python selecciona tareas vencidas de fuentes autorizadas. Comprueba catálogo, ETag y Last-Modified cuando existan. Un 304 o SHA-256 ya conocido actualiza estado sin reprocesar. Descarga a temporal, verifica formato y ZIP/CRC cuando aplique, conserva bytes por hash y registra URL efectiva, HTTP, fecha y tamaño. Un 401/403, un CAPTCHA o una condición de uso sin verificar pasan a cola. Un fallo transitorio conserva el último checkpoint y respeta Retry-After o el calendario de revisión. |
| Transformación | Un registro explícito de adaptadores invoca los parsers existentes. Usa clave fuente + hash + versión de parser. Valida encabezados, claves, estados y unidades. Produce los pares `*_sources.jsonl` y `*_records.jsonl` mediante un temporal y publicación atómica. Trabaja por recurso o período. |
| Integración | Un solo escritor ejecuta el importador S66 con bloqueo local. Identificador documental y ocurrencia conservan alcances distintos. NIF H, identificador de concesión SB, NDP y claves territoriales solo enlazan el objeto para el que hay evidencia. Un fallo transaccional deja el lote pendiente. |
| Cola de revisión | Guarda por regla y prioridad el identificador, dos o más candidatos, motivo, campos contradictorios, localizador y captura. Envía a Codex únicamente cambios de esquema, conflictos de identidad o estado, nuevas categorías y relaciones que exijan leer el documento. Los duplicados exactos y los resultados de reglas automáticas solo aparecen agregados. |
| Operación | CLI local en Ubuntu, bajo demanda al principio, sin API de modelos, servicios externos de cálculo ni costes de infraestructura nuevos. Registrar capturas nuevas/reusadas, bytes, claves añadidas, rechazos, lotes omitidos, tareas de revisión y tiempos. Una invocación con los mismos manifiestos debe producir cero escrituras. No ejecutar automáticamente fuentes pendientes. |

`automation_opportunities.csv` prioriza adaptadores que ya demostraron utilidad, sus claves y la decisión que debe quedar para revisión humana. Los documentos y bases privadas quedan en el repositorio local ignorado por Git.
