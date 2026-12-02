# Sesión 57 — Expansión comercial y territorial

**Fecha de adquisición:** 2 de diciembre de 2026. **Base anterior:** `data/private/session_56/master_session56_final_04.sqlite`. **Nueva base privada:** `data/private/session_57/master_session57.sqlite`.

## Resultado

Se incorporaron adquisiciones reales de profesionales, comunidades, concesiones y datos censales municipales. Los prospectos comerciales se guardan como observaciones privadas separadas del censo canónico; solo se promueven identidades comunitarias H cuando el NIF figura en la resolución oficial.

| Indicador | S56 | Altas netas / enriquecimientos S57 | Total S57 |
|---|---:|---:|---:|
| Administradores canónicos | 94 | 0 | 94 |
| Administradores comerciales con contacto | 119 | +44 nuevos A–C; 1 ficha S56 enriquecida | 163 estimados |
| Administradores de S57 en revisión | — | 1 referencia D y 1 coincidencia nominal débil | separadas |
| Rehabilitadores canónicos | 63 | 0 | 63 |
| Prospectos rehabilitadores nuevos A–C con canal | — | +18 | 18 |
| Comunidades con NIF H | 2.634 | +52 | 2.686 |
| Comunidades H con concesión en fuentes residenciales S57 | — | 588 distintas | 588 observadas |
| Concesiones BDNS canónicas | 2.364 | +64 | 2.428 |
| Identificadores de evento (`grant_event`) | 4.990 | +64 | 5.054 |
| Observaciones de concesión del Ayuntamiento de Madrid | — | 818 IDs únicos de su dataset | no sumar como BDNS adicionales |
| Filas de certificados de concesión de Torrejón | — | 56; 54 no constan como misma concesión por convocatoria/fecha/importe en S56 | observaciones separadas |

Las 588 comunidades con evidencia de concesiones en las dos fuentes residenciales son 533 beneficiarias H distintas del Plan Rehabilita de Madrid y 55 beneficiarias H de Torrejón. No hay solapamiento de NIF entre ambos conjuntos. Las 52 altas comunitarias netas corresponden a Torrejón; los 533 NIF de Madrid ya estaban en la tabla de comunidades S56. Esta cifra representa concesiones publicadas, no pagos ni obras finalizadas. Tampoco equivale a las 1.694 comunidades S56 con cualquier relación BDNS: esa cifra no es específica de rehabilitación residencial.

## Administradores y rehabilitadores

### Administradores

Se captaron 46 observaciones en Madrid capital y municipios metropolitanos. Tras deduplicar por dominio frente al directorio comercial completo S56, quedan **44 prospectos nuevos A–C con al menos un canal profesional** y una ficha S56 enriquecida por coincidencia exacta de dominio (`administracionyabogados.com`). Se conservan además una referencia D con identidad o actividad pendiente y una coincidencia nominal débil sin fusión automática.

Los 44 prospectos nuevos aportan 40 teléfonos, 34 correos y 43 webs; los canales se solapan. Sumados a las métricas de consulta comercial S56 con deduplicación fuerte, el directorio queda en aproximadamente 163 fichas con algún canal (antes 119), 157 con teléfono, 128 con correo y 151 con web. Son fichas de prospección, no un censo oficial de colegiados.

La evidencia de los 46 registros fuente se distribuye en 34 A, 5 B, 6 C y 1 D. A y B no implican una cartera de comunidades verificada. Se mantuvieron separados oficina, servicio declarado y comunidad gestionada; no se confirmó ninguna relación administrador–comunidad.

### Rehabilitadores

Se incorporaron 18 prospectos A–C con canal (17 teléfonos, 16 correos y 18 webs) y se retuvo una referencia D en una tabla de revisión. No hay coincidencias exactas de dominio con las fichas comerciales S56. Siete empresas publican ejemplos de proyectos o servicios ejecutados; no se comprobó independientemente la finalización de ninguna obra nominada. Las especialidades declaradas y los conflictos de contacto/CIF quedan atribuidos a sus fuentes.

El directorio comercial estimado pasa de 70 a 88 fichas contactables. El censo canónico de contratistas continúa en 63: los prospectos no se reclasificaron automáticamente como contratistas residenciales verificados.

## Comunidades, concesiones y BDNS

### Certificados de Torrejón

Se preservaron 56 filas de dos acuerdos de la Junta de Gobierno Local: 55 con NIF H y una con NIF E. Hay 52 nuevas comunidades H frente a S56; tres NIF H ya existían. Dos filas de concesión coinciden con registros S56 por beneficiario, convocatoria, fecha e importe; las 54 filas restantes no están representadas con esa misma combinación. Las filas son concesiones aprobadas/propuestas según los certificados, no acreditan pago o finalización. No se asignaron edificios, administradores ni empresas ejecutoras.

Los NIF H nuevos se consultaron en el cliente oficial BDNS existente. Se excluyeron los tres NIF que ya aparecían en checkpoints previos. **52 consultas completadas, 0 errores, 0 NIF pendientes y 64 IDs canónicos nuevos**, ahora almacenados en `grant_event`, `observation` y `grant_observation` con fuente `bdns_s57`. Las consultas devolvieron 44 concesiones cuyo programa menciona rehabilitación de edificios residenciales, 15 de libro del edificio, 4 de accesibilidad y 1 de renovación de mancomunidades residenciales. El estado registrado es concesión BDNS; no se infieren pago, dirección de actuación ni parcela.

### Plan Rehabilita Madrid

El dataset municipal CC BY 4.0 se consultó mediante su API oficial, con paginación y filtro previo a guardar. De 1.696 filas devueltas por la búsqueda se normalizaron 818 IDs únicos publicables, marcados como comunidad de propietarios y Plan Rehabilita; 323 filas repetidas del resultado de búsqueda se suprimieron. Hay 533 NIF H distintos, todos ya existentes en S56. El texto de proyecto contiene referencias con aspecto de dirección en 709 filas, pero no se geocodificó.

La comparación local con las concesiones BDNS existentes deja 527 candidatos uno-a-uno basados en NIF H + importe + fecha y 1 ambiguo. **Ninguno se declaró vínculo confirmado**: no hay correspondencia exacta de ID de concesión entre ambos datasets. Se conservan asimismo 12 candidatos por coincidencia exacta de texto de dirección con una dirección comunitaria ya documentada; no son relaciones a parcela.

## Cobertura territorial

El nuevo lote de administradores contiene oficinas en 11 municipios con etiqueta municipal no ambigua: Madrid (17 prospectos netos), Getafe (4), Alcorcón (3), Arganda del Rey (3), Alcalá de Henares (2), Móstoles (2), Parla (2), Coslada (1), Leganés (1), San Fernando de Henares (1) y Torrejón de Ardoz (1). Hay otras ubicaciones en texto compuesto o desconocidas; no se repartieron entre municipios. Estas son ubicaciones de oficina del lote S57, no municipios de servicio ni el total acumulado de S56. **168 municipios no recibieron una nueva observación de oficina A–C en este lote; eso no significa que carezcan de administradores.**

Los 18 rehabilitadores con prospecto A–C registran oficina en cinco municipios: Madrid (8), Alcobendas (2), Alcorcón (2), Tielmes (1) y Valdemoro (1); cuatro no tienen municipio de oficina usable. La oficina no prueba actividad en la zona.

Se integraron 4.654 observaciones censales por municipio y periodo:

- **Censo 2001 de edificios principalmente residenciales:** 2.506 filas de 179 municipios. Aporta datos contextuales a los 173 municipios sin observación local de antigüedad en S52. Cinco categorías son totales/resúmenes que se solapan con periodos; no deben sumarse con las nueve categorías disjuntas.
- **Censo 2021 de viviendas familiares por año de construcción:** 2.148 filas. Hay valores numéricos en 151 municipios; 28 municipios están suprimidos y sus celdas vacías no se interpretan como cero. Los valores son viviendas familiares, redondeados estadísticamente a múltiplos de tres, no edificios.

Ambas tablas son evidencia agregada municipal, no fichas de edificios, diagnóstico de conservación, necesidad pendiente ni elegibilidad.

## Fuentes, restricciones y calidad

- **Integradas:** webs empresariales de primera parte para profesionales; API oficial de subvenciones del Ayuntamiento de Madrid; certificados municipales de Torrejón; API oficial BDNS para 52 NIF; censos municipales 2001/2021 de la Comunidad de Madrid/INE. Los detalles y licencias están en `reports/session_57/acquisition_by_source.csv`, `source_access_register.json` y los registros privados por fuente.
- **Acceso manual pendiente:** CAFMadrid (solicitar exportación/licencia), PresidenteDeLaComunidad (solicitar exportación autorizada; sus 3.432 entradas declaradas en 98 municipios no equivalen a despachos únicos), Brekiadata (pedir muestra, campos, licencia y precio; no se compró nada), ANERR (pedir lista o autorización), ANETVA (revisar permiso del catálogo) y certificados de Torrejón (pedir copia accesible/condiciones de reutilización si se necesita reproducir el lote). En RERA existe una fuente descargable, pero solo permite hallar empresas de riesgo de amianto y no acredita especialidad residencial.
- Los datos de contactos profesionales y los certificados de Torrejón siguen siendo privados hasta resolver los términos aplicables. La fuente municipal de Madrid lleva atribución CC BY 4.0. No se crearon cuentas, no se pagó y no se contactó a terceros.

## Reproducibilidad y comprobaciones

La nueva base se construyó como copia de S56; SHA-256 de origen: `eeab4c7e6282c34ca14937b0236a90a7baeccdeda0573b8b425b6a0f08c07a3f`. Las anteriores se preservaron. Directorios privados y archivos con datos comerciales están limitados localmente; `data/private/` y `reports/` están excluidos de Git.

Validaciones ejecutadas:

- Ruff sobre `session57_master.py`, `session57_reports.py`, `session57_bdns_targeted.py`, `session57_madrid_grants.py` y las pruebas focalizadas.
- `tests.test_session57_master` y `tests.test_session57_madrid_grants`: 4 pruebas, correctas.
- `PRAGMA integrity_check`: `ok`; `PRAGMA foreign_key_check`: 0 errores.
- La base final contiene 2.686 comunidades H, 2.428 IDs BDNS canónicos y 5.054 IDs de evento. La base S56 conserva su hash de entrada.
- Los ficheros privados pasan `git check-ignore`; la vista Streamlit no se modificó ni se ejecutó.

Para reproducir el consolidado, usar un destino SQLite nuevo y el checkpoint existente (sin repetir consultas BDNS):

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session57_master \
  --destination data/private/session_57/master_replay_NUEVO.sqlite
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session57_reports \
  --master data/private/session_57/master_replay_NUEVO.sqlite \
  --output-dir reports/session_57/replay_NUEVO
```

El comando `session57_bdns_targeted` solo debe utilizarse cuando se autorice una nueva adquisición; conserva progreso por NIF y evita las tres consultas previas.

## Archivos principales

- `src/madrid_rehab/session57_madrid_grants.py`: consulta paginada y normalización de subvenciones municipales, con reparación local de la captura sin red.
- `src/madrid_rehab/session57_bdns_targeted.py`: lote BDNS acotado y con checkpoint.
- `src/madrid_rehab/session57_master.py`: consolidación sin sobrescribir bases previas.
- `src/madrid_rehab/session57_reports.py`: métricas, cobertura, contactos privados y registro de acceso manual.
- `data/private/session_57/master_session57.sqlite`: base S57.
- `reports/session_57/`: métricas JSON/CSV privadas.

## Siguiente paso de mayor rendimiento

Solicitar primero una exportación autorizada de **CAFMadrid** y una muestra con licencia/campos de **PresidenteDeLaComunidad**. Después solicitar una muestra y cotización de **Brekiadata** para decidir si su volumen aporta suficientes entidades únicas frente a los 44 nuevos prospectos A–C. En paralelo, pedir a ANERR una lista licenciada de rehabilitadores y revisar el catálogo ANETVA solo para empresas de fachadas/cubiertas. En la adquisición municipal, priorizar nuevas resoluciones con listados nominativos de accesibilidad/rehabilitación fuera de Madrid y Torrejón, porque los censos abiertos ya cubren contexto de edad a los 179 municipios, pero no identifican edificios intervenidos.
