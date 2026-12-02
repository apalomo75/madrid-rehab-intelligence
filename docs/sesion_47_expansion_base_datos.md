# Sesión 47 · Cierre y auditoría de crecimiento

## Resultado consolidado

Se integraron las capturas locales de S46 y S47 en la base privada [`master_01.sqlite`](../data/private/session_47/master_01.sqlite). El informe reproducible de métricas, fuentes y huellas SHA-256 está en [`quality_01.json`](../reports/session_47/quality_01.json); la comparación antes/después y la auditoría de profesionales están en [`audit_growth.json`](../reports/session_47/audit_growth.json). La base tiene permisos de archivo `0600`; las capturas S47, `0700` en directorios y `0600` en archivos.

| Indicador | Sesión 46 | Cierre S47 | Variación / lectura |
|---|---:|---:|---|
| Administradores únicos | 40 | **52** | **+12**, sin duplicados confirmados en el lote nuevo |
| Rehabilitadores únicos | 32 | **39** | **+7**, sin duplicados confirmados en el lote nuevo |
| Comunidades identificadas con NIF H en fuentes verificadas | 344 | **1.602** | **+1.258**; se conservan además 3 beneficiarios H de BDNS cuyo tipo de entidad no está confirmado |
| Entidades H en la tabla maestra | 344 | 1.605 | Incluye esas 3 entidades pendientes de clasificación; no deben anunciarse como comunidades confirmadas |
| NIF consultados en BDNS | 10 | **149 únicos acumulados** | 139 NIF nuevos; 150 intentos acumulados por una repetición histórica; quedan 194 del anexo pendientes |
| Concesiones BDNS únicas | 11 nuevas en S46 | **189 IDs canónicos acumulados** | **171 nuevas** respecto del conjunto S40+S46; dos IDs del lote se repiten con S40 |
| Eventos administrativos consolidados | 361 reconstruidos para S46 | **2.977** | +2.616 IDs canónicos. No equivale a concesiones nuevas |
| Observaciones de concesiones/eventos en fuentes | No reconstruido como total comparable | **3.125** | 148 observaciones comparten un ID canónico por coincidencias documentales o repetición; ver desglose abajo |
| Eventos con dirección documentada | 9 enlaces BDNS/anexo en S46 | **1.747** en toda la base | Incluye concesiones autonómicas con dirección, anexos y BDNS |
| Eventos con parcela confirmada | 4 en S46 | **933** en toda la base | El lote BDNS aporta 56 en total, 52 más que S46 |
| Municipios con administradores | 36 | **36** | 26 con oficina, 31 con servicio declarado; 22 barrios con alguna evidencia |
| Municipios con rehabilitadores | 35 | **36** | 21 con oficina, 29 con servicio declarado; 9 barrios con alguna evidencia |

Las cifras territoriales son cobertura observada, no un censo provincial. La oficina acredita ubicación del despacho; los municipios de servicio proceden de declaraciones con fuente. Ninguna relación administrador–comunidad se inventó.

## Administradores: auditoría prioritaria

El directorio pasa de 40 a **52 despachos únicos**. Los 12 perfiles nuevos tienen web propia; 11 publican teléfono, 9 correo profesional y 12 una ubicación de oficina. Solo **1 de los 12** declara un área de servicio verificable en el registro; los otros **11 son oficinas localizadas sin cobertura de servicio acreditada**. El lote nuevo cubre cinco municipios y un barrio según sus evidencias, ya incluidos en la cobertura acumulada. No se hallaron duplicados confirmados ni perfiles rechazados.

En el total de 52 administradores, 51 tienen teléfono, 45 correo, 51 dirección profesional y 6 NIF empresarial publicado. Hay evidencia de oficina en 26 municipios y declaraciones de servicio en 31, con unión de 36 municipios y 22 barrios. Veinte despachos tienen algún servicio territorial declarado; la oficina no se usa como sustituto de esa evidencia.

### Fuentes para preparar S48

| Fuente | Cobertura y campos conocidos | Acceso y límites | Potencial de ampliación |
|---|---|---|---|
| [CAFMadrid](https://cafmadrid.es/su-administrador-esta-colegiado/) / CGCAFE | Buscador provincial por nombre, colegiado, CP, población y provincia; consulta individual con datos colegiales/localidad. No se verificó un censo descargable. | En S46–47 no se encontró API/exportación pública documentada; el aviso del directorio limita usos comerciales/publicitarios de datos personales. Proponer licencia o entrega estructurada autorizada. | **Alto si se acuerda acceso legítimo**; actualmente no se incorporó ningún registro del buscador.
| PresidenteDeLaComunidad | Fuente sugerida para evaluación. Cobertura, campos, cantidad y condiciones **no comprobados** en el expediente de S47. | No se consultó ni extrajo en este cierre. Evaluar términos, API/exportación y cobertura antes de usarla. | Desconocido; posible fuente de descubrimiento, pendiente de comprobar.
| Brekiadata | Fuente sugerida para evaluación. Cobertura, campos, cantidad y condiciones **no comprobados** en el expediente de S47. | No se consultó ni extrajo en este cierre. Solicitar modalidad licenciada/estructurada; no automatizar captura sin autorización. | Desconocido; posible proveedor/directorio, pendiente de comprobar.
| [Censo de locales de Madrid](https://datos.madrid.es/dataset/200085-0-censo-locales) | 225.975 filas de actividad examinadas; 120 locales candidatos únicos y 4 perfiles de administrador contrastados. | CSV estructurado CC BY 4.0, solo Madrid capital; rótulo o actividad no demuestra identidad societaria ni cartera. | Útil para candidatos locales; rendimiento observado bajo y sin cobertura regional.
| Webs oficiales de despachos | Contacto, oficina, servicios y municipios declarados, variable por empresa. | Revisión individual de primera parte, conservar URL y fecha. No ofrece marco exhaustivo. | Útil para enriquecer contactos y áreas de servicio; no para estimar el universo.
| [EmpresasCIF](https://www.empresascif.com/comprar-base-de-datos-cif/) | El proveedor declara 36.259 NIF H en Madrid (27-09-2022), dirigidos a comunidades, no a administradores; desglose municipal no verificado. | API anunciada devolvió 404; campos, vigencia, licencia y reutilización no quedaron validados. No se compró ni importó. | Potencial para comunidades, no para ampliar directamente el directorio de administradores.

La estrategia concreta de S48 es priorizar una adquisición estructurada autorizada de CAFMadrid/CGCAFE y evaluar con una muestra/licencia PresidenteDeLaComunidad y Brekiadata. Después, deduplicar por identidad y dominio, completar municipios y contactos desde webs oficiales y clasificar oficina frente a servicio declarado. S47 no demuestra que esas dos últimas fuentes tengan cobertura amplia; primero hay que comprobarlo.

## Rehabilitadores

El directorio crece de 32 a **39 empresas** (+7). Las siete tienen web y teléfono profesional; cinco correo; siete ubicación de oficina. Una declara municipios de servicio; las otras seis solo acreditan oficina. El total cuenta 36 municipios con oficina o servicio y 9 barrios con evidencia de proyecto. Se conservan 11 proyectos/obras como observaciones diferenciadas: 3 proyectos documentados, 7 trabajos autodeclarados como ejecutados y 1 adjudicación. Adjudicación no significa ejecución y una obra no identifica por sí sola a una comunidad.

## Fuentes de comunidades y ayudas integradas

| Fuente | Filas brutas | Registros incorporables | Aporte y cautelas |
|---|---:|---:|---|
| Anexo CAM Ascensores 2023 | 374 | 352 actuaciones; 344 NIF H distintos | 22 filas excluidas por NIF/clasificación insuficiente; 8 filas adicionales para NIF repetidos. Suma a la base existente como observaciones de actuación, no como 352 comunidades nuevas. 123 cruces exactos convocatoria–NIF–importe–fecha con BDNS en el snapshot S47. |
| Ayudas CAM accesibilidad 2022 | 403 | 403 resoluciones con dirección y municipio | Sin NIF individual publicado; se mantienen a nivel de resolución/actuación. |
| Ayudas CAM accesibilidad 2023 | 673 | 673 resoluciones; 615 NIF H distintos observados | El identificador de convocatoria no es inequívoco para cruzar con BDNS; no se fusionó. Cinco correspondencias candidatas quedan sin confirmar automáticamente. |
| Ayudas CAM accesibilidad 2025 | 318 | 318 resoluciones con dirección y municipio | Sin NIF publicado. |
| Subvenciones abiertas Ayuntamiento de Madrid | 65.073 filas CSV | 1.187 observaciones admisibles; 835 NIF H distintos | 1.290 registros excluidos por restricciones de publicación, 39 por tipo de receptor y 347 sin NIF H. 22 cruces BDNS exactos. El fichero no aporta dirección de actuación; código del órgano convocante no se trata como municipio del inmueble. |
| Estadística autonómica de rehabilitación protegida | 2.349 filas | 2.349 observaciones agregadas | Series Comunidad de Madrid/España, 2011–2026; no son beneficiarios, comunidades ni ayudas individuales. |

Entre las filas BDNS consultadas y fuentes locales se capturaron 184 IDs de concesión en el lote S47; 173 no aparecían en el checkpoint S46, pero 2 coinciden con S40. Por tanto, el incremento de concesiones únicas frente al universo histórico S40+S46 es 171. El total canónico BDNS consolidado es 189 IDs: S40, S46 y S47 con repeticiones eliminadas. Se hicieron 140 consultas nuevas al servicio sobre NIF, una consulta repetía un NIF histórico, sin reintentos ni errores; quedaron 194 NIF del anexo por consultar.

La tabla maestra conserva 3.125 observaciones de eventos y 2.977 IDs canónicos. Las 148 observaciones que no crean un ID canónico adicional corresponden a 123 cruces BDNS–Ascensores, 22 cruces exactos con registros oficiales, dos repeticiones de IDs BDNS de S40 y una relación Plan Rehabilita documental ya conocida. Los cruces no exactos se dejan como candidatos. La relación Plan Rehabilita–BDNS conocida no suma una concesión nueva.

El anexo y las búsquedas por dirección aportan 123 concesiones BDNS con dirección acreditada y 56 con parcela confirmada. En toda la tabla, 1.747 IDs de evento tienen dirección documental y 933 parcela confirmada, incluidas las resoluciones autonómicas. Son cruces de dirección/parcela, no prueba de ejecución material.

## Fuentes, almacenamiento y calidad

- BDNS reutiliza el cliente S40/S46, checkpoints y resultados en `data/private/session_47/bdns/`; no se repitieron llamadas durante este cierre.
- Las fuentes oficiales de subvenciones, CSV y PDFs están en `data/private/session_47/official/`. Censo, RERA, verificaciones y directorios profesionales están en `data/private/session_47/professionals/`.
- La maestra separa comunidades/entidades, profesionales, observaciones de ayudas, proyectos, parcelas/direcciones, relaciones y candidatos de revisión. Cada observación conserva fuente, URL, fecha, campos originales y alcance privado. Los importes de fuentes distintas no se suman.
- El reporte contiene las huellas SHA-256 de los archivos usados y las métricas por fuente. Se preservan filas de actuación repetidas y resoluciones que no se pueden vincular a un beneficiario por NIF.
- El anexo de Ascensores se validó contra el PDF ya archivado; no se volvió a descargar. Los artefactos anteriores permanecen intactos.

Pendientes relevantes: 194 NIF de Ascensores sin consulta BDNS; cinco posibles cruces CAM-2023 sin identificador inequívoco; seis candidatos de revisión de identidad/ayuda sin fusión; tres entidades H adicionales cuya naturaleza de comunidad requiere confirmar; CAFMadrid sin autorización/exportación y los leads Brekiadata/PresidenteDeLaComunidad sin evaluación documentada.

## Pruebas y ejecución reproducible

Validado: Ruff sobre los tres módulos S47 y sus pruebas; nueve pruebas focalizadas S47 pasaron; SQLite `quick_check=ok`, cero violaciones de claves foráneas; cero filas repetidas/conflictivas en respuestas BDNS; base privada con modo `0600`. Se comprobó que los datos S47 están ignorados por Git. No se inició Streamlit/Playwright y no se reconstruyó el paquete público v1.04.

Reconstrucción a rutas nuevas (sin consultas de red):

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session47_master \
  --output data/private/session_47/master_replay_02.sqlite \
  --report reports/session_47/quality_replay_02.json \
  --bdns-dir data/private/session_47/bdns/rounds/150
```

Pruebas focalizadas:

```bash
.venv/bin/ruff check src/madrid_rehab/session47_master.py src/madrid_rehab/session47_bdns.py src/madrid_rehab/session47_official.py tests/test_session47_master.py tests/test_session47_bdns.py tests/test_session47_official.py
PYTHONPATH=src .venv/bin/python -m unittest tests.test_session47_master tests.test_session47_bdns tests.test_session47_official -v
```

Se corrigió el nombre de entrada de la base maestra: los datos normalizados existentes se llaman `normalized.json`; el código esperaba un `handoff.json` inexistente. No se reconstruyó el handoff ni se repitieron adquisiciones.
