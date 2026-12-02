# Sesión 58 — Expansión estructurada y vinculación inmobiliaria

**Fecha:** 2 de diciembre de 2026  
**Base de origen:** `data/private/session_57/master_session57.sqlite`  
**Nueva base privada:** `data/private/session_58/master_session58.sqlite`

## Resultado cuantitativo

| Indicador | S57 | Variación S58 | Total S58 |
|---|---:|---:|---:|
| Administradores canónicos | 94 | +1 | 95 |
| Perfiles de administrador consultables | 235 | +1 | 236 |
| Perfiles de administrador con algún contacto | 164 | +1 | 165 |
| Rehabilitadores canónicos | 63 | 0 | 63 |
| Prospectos de rehabilitación por encima de S57 | — | +7 C | 7 nuevas observaciones |
| Perfiles de rehabilitador consultables | 89 | +7 | 96 |
| Perfiles de rehabilitador con algún contacto | 89 | +1 | 90 |
| Comunidades con NIF H | 2.686 | 0 | 2.686 |
| Comunidades H observadas en fuentes de ayudas residenciales S57 | 588 | 0 | 588 |
| Concesiones BDNS canónicas | 2.428 | 0 | 2.428 |
| Filas de fuentes de ayudas residenciales S57 | 874 | 0 | 874 |
| Observaciones contextuales de activos públicos | 0 | +35 | 35 |
| Referencias de contratos de reparación de vivienda pública | 0 | +89 | 89 |

Los perfiles consultables son el resultado de las consultas comerciales flexibles de S56 aplicadas a S57/S58; incluyen referencias incompletas antiguas y no son un censo oficial. Las cifras de contactos cuentan al menos un teléfono, email o web profesional publicado y no indican permiso de publicación. Los siete candidatos C no se suman a las 63 empresas contratistas canónicas.

## Adquisiciones integradas

### Administradores

Se revisaron 920 registros del RAIN de la Comunidad de Madrid. Es un registro de agentes inmobiliarios, no un censo de administradores de fincas, y no contiene datos de contacto u oficina. Una fila (RAIN `001155/25`, CIF `B82317009`) se validó aparte en el sitio y aviso legal de EXPIMAD FINCAS, que publica administración de comunidades, teléfono, correo y oficina en Las Rozas de Madrid. Se incorporó como nuevo administrador A, con una oficina. No se asignó ningún municipio de servicio ni comunidad gestionada.

La oficina de Las Rozas ya estaba representada en la cobertura S57 por otros registros; la nueva oficina no elevó el número de municipios con oficina o servicio registrado. El teléfono y correo quedan en el almacenamiento privado; revisar condiciones de uso y finalidad antes de mostrarlos o redistribuirlos.

### Rehabilitadores y contratistas

Se revisaron 2.856 filas del conjunto de contratos abiertos del Ayuntamiento de Madrid, edición 2026. Se retuvieron siete contraparte(s) únicas por NIF, vinculadas a 89 referencias de reparación de viviendas públicas. Son prospectos C de contratación pública: la atribución contractual no demuestra especialización en comunidades privadas ni inicio o finalización física de las obras. Una de las siete fichas tiene contacto profesional publicado; las otras seis quedan pendientes de enriquecimiento. Dos entidades son UTE y se mantienen como contrapartes contractuales, sin descomponer sus miembros.

El portal de Contratación Pública de la Comunidad de Madrid ofrece un canal estructurado independiente (ATOM y CSV avanzado) con más potencial. La muestra acotada del feed no produjo adjudicaciones residenciales adecuadas; no se clasificó ningún contratista nuevo desde esa muestra. La búsqueda avanzada CSV queda como adquisición prioritaria para la siguiente sesión.

### Comunidades, subvenciones y actuaciones

- La resolución oficial de accesibilidad 2025 aportó 318 expedientes en 19 localidades, pero todos coincidían por ID con las observaciones S57. No se reincorporaron duplicados ni se crearon comunidades: el anexo no publica NIF ni identifica inequívocamente el tipo jurídico del beneficiario.
- La noticia municipal de Getafe Rehabilita 2026 ofrece resultados agregados (175 ventanas, 38 aislamientos/trasdosados y 16 familias con actuaciones de accesibilidad), sin identificadores o domicilios individuales. Se conserva como contexto, no como 229 comunidades.
- El CSV municipal de Fondos Europeos (157 filas, snapshot marzo de 2026) permitió conservar 35 observaciones contextuales: 33 actuaciones sobre activos públicos y 2 de transporte. No son ayudas a comunidades privadas, no aportan NIF comunitarios ni referencias catastrales y no aumentan el total de concesiones BDNS.
- No se ejecutaron nuevas consultas BDNS ni se crearon relaciones comunidad–ayuda nuevas.

## Universo inmobiliario y relaciones

La unidad geográfica de la aplicación actual no es un edificio: el catálogo comercial activo cubre seis municipios mediante **194.820 parcelas catastrales (CP)**, de las que 153.929 pasan la regla de visibilidad y cuentan con coordenadas. El mapa carga páginas de hasta 500 parcelas. En esas parcelas se asocian 171.275 objetos INSPIRE `Building` y 266.656 `BuildingPart`; las partes no son edificios físicos independientes, y el total de objetos tampoco equivale a viviendas rehabilitables únicas.

El snapshot CEEE contiene 236.134 IDs de contenido de certificado: 192.202 de vivienda individual, 30.929 de edificio completo, 12.659 de local/comercial y 344 de alcance desconocido. Son certificados, no edificios únicos. El join estricto de referencias exactas tipo A, municipio y CP vincula 136.735 certificados a 62.588 parcelas visibles. Esto no significa que las 62.588 parcelas tengan un certificado de edificio completo.

En S57 se preservan 486 filas de relación comunidad–parcela confirmada en el cruce al catálogo, equivalentes a 479 pares únicos y 478 comunidades en 473 parcelas. También se preservan 930 IDs de concesión vinculados a parcelas en 903 CP. Los vínculos de concesión no se clasifican por ese hecho como rehabilitación residencial. Las cadenas por dirección producen pares ya coincidentes y no se suman de nuevo. S58 no añadió relaciones nuevas a edificio, comunidad o concesión.

**Denominador de edificios únicos:** no existe una cifra defendible de edificios físicos únicos que corresponda a lo que el mapa presenta actualmente. La app representa CP; los objetos INSPIRE y certificados son unidades distintas. Para uso comercial, la ficha debe seguir mostrando explícitamente esas unidades y sus niveles de relación.

## Cobertura territorial

La cobertura S57, medida contra las 179 geometrías municipales validadas, registra:

- Administradores con oficina: 26 municipios; servicios declarados: 31.
- Rehabilitadores con oficina: 4; prospectos rehabilitadores con ubicación de oficina: 5.
- Al menos una oficina o zona declarada de administrador/rehabilitador: 39 municipios.
- Sin una relación registrada de oficina o servicio: 140 municipios. Esto es falta de dato, no evidencia de ausencia de profesionales.
- Indicadores censales de edificios de 2001: filas para 179 municipios; viviendas censales de 2021 con valor no suprimido: 151.
- Fuentes de ayudas residenciales observadas: Madrid (818 filas, 533 NIF H) y Torrejón de Ardoz (56 filas, 55 NIF H). No se extrapola cobertura a los municipios restantes.

S58 añadió una oficina en Las Rozas de Madrid (municipio que ya tenía registros) y contratos localizados en Madrid capital. La cobertura profesional territorial sigue siendo 39/179 bajo las relaciones explícitas disponibles.

Por oficinas de administradores, el mayor recuento en S57 es Madrid (25 despachos canónicos y 17 oficinas de prospectos contactables), seguido de Leganés (4 + 1), Torrejón de Ardoz (3 + 1), Rivas-Vaciamadrid (3 + 0), Getafe (2 + 4) y Móstoles (2 + 2). Los municipios sin ningún registro suman 140; no es una clasificación de potencial de mercado. En servicios declarados, los mayores recuentos son Alcobendas (5 despachos), Madrid (4), Majadahonda, Pozuelo y Tres Cantos (3 cada uno). La oficina nueva de Las Rozas no se cuenta como servicio declarado.

## Fuentes de mayor productividad y restricciones

| Fuente | Filas revisadas | Entidades únicas nuevas | Contactos | Resultado |
|---|---:|---:|---:|---|
| Contratos municipales de vivienda pública de Madrid 2026 | 2.856 | 7 candidatos C | 1 | 89 referencias de contrato; no obra terminada |
| RAIN + verificación de primera parte | 920 | 1 administrador A | 1 | RAIN es fuente de identidad, no directorio de administradores |
| Fondos Europeos Ayuntamiento de Madrid | 157 | 0 | 0 | 35 observaciones de activos públicos/transporte |
| Accesibilidad CM 2025 | 318 | 0 | 0 | 318 ya estaban en S57 |
| CSV de contratación autonómica | 17 páginas ATOM muestreadas | 0 | 0 | El CSV avanzado abierto ofrece mayor potencial de adquisición |

No se obtuvieron permisos ni ficheros de CAFMadrid, PresidenteDeLaComunidad, Brekiadata, ANERR o ANETVA. El primero requiere autorización para reutilización en lote; PresidenteDeLaComunidad, un export/licencia; Brekiadata, muestra, precio y licencia; ANERR y ANETVA restringen uso comercial sin autorización. Alcobendas publicó recursos catalogados, pero las peticiones normales de descarga del agente devolvieron HTTP 403; no se intentó eludir el control. Para Móstoles no se confirmó exportación/API autorizada. SREA sirve para comprobar empresas conocidas, no para descubrir rehabilitadores masivamente.

El registro práctico de acceso y acciones manuales está en `reports/session_58/source_access_register.json`.

## Base, consultas y validación

La base S58 es una copia nueva de S57. No se modificaron S47–S57 ni el paquete público. Incluye una tabla privada de observaciones de adquisición para conservar información incompleta, 89 relaciones contractuales, un registro de ejecución por fuente y una consulta reutilizable en `src/madrid_rehab/session58_commercial_queries.py`. La consulta combina entidades canónicas y prospectos, permite filtros exactos por municipio, contacto y nivel, y deja los registros sin ubicación visibles sin aplicar un filtro territorial. Los contactos privados nunca se consideran publicables por defecto.

Validaciones:

- S57 y S58: `PRAGMA integrity_check = ok`; 0 errores en `PRAGMA foreign_key_check`.
- Ruff para `session58_master.py`, `session58_reports.py`, `session58_commercial_queries.py` y las pruebas S58: correcto.
- 7 pruebas focalizadas S58: correctas.
- No se ejecutaron Streamlit ni Playwright; no se regeneraron capas ni snapshots.
- Los archivos de datos individuales están bajo `data/private/` ignorado por Git; no se hizo commit/push ni despliegue.

## Siguiente ampliación de mayor rendimiento

1. Ejecutar consultas por lotes en el CSV avanzado de contratación autonómica para rehabilitación de edificios, ascensores, fachadas, envolvente y vivienda pública; incorporar adjudicatarios por NIF y separar adjudicación/ejecución.
2. Obtener por vías humanas autorizadas una exportación con licencia de CAFMadrid y una muestra/cotización de PresidenteDeLaComunidad y Brekiadata; validar primero entidades únicas y campos de contacto.
3. Buscar resoluciones nominativas municipales de municipios con pocos datos, priorizando Getafe, Alcorcón, Móstoles, Leganés, Fuenlabrada, Parla, Valdemoro y el Corredor del Henares. La auditoría 2025 mostró que repetir el mismo PDF no añade entidades.
4. Mantener el cruce de edificio–comunidad–ayuda a nivel documental y exacto. No ampliar relaciones por proximidad ni convertir CP/BuildingPart/certificados en una cuenta de edificios físicos.

## Archivos

- `src/madrid_rehab/session58_master.py`
- `src/madrid_rehab/session58_commercial_queries.py`
- `src/madrid_rehab/session58_reports.py`
- `tests/test_session58_master.py`
- `tests/test_session58_commercial_queries.py`
- `data/private/session_58/master_session58.sqlite`
- `reports/session_58/before_after_metrics.json`
- `reports/session_58/source_productivity.csv`
- `reports/session_58/municipality_coverage.csv`
- `reports/session_58/building_linkage_coverage.json`
- `reports/session_58/new_entities.csv`
- `reports/session_58/source_access_register.json`
