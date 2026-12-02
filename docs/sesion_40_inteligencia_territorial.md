# Sesión 40 · Piloto de inteligencia territorial

El 30 de noviembre de 2026, cuatro consultas por NIF al SNPSAP devolvieron **7 concesiones por 544.449,67 €**. Las cinco convocatorias permiten documentar el ámbito de impacto de las siete concesiones. La evidencia reunida llega al nivel D. La muestra contiene **0 direcciones, códigos postales o parcelas de actuación verificados**. Los importes corresponden al nominal publicado como concedido. Para medir pagos, obras ejecutadas o concentración por barrios hace falta otra evidencia.

## Auditoría del repositorio

- `official_sources.py` ya inventariaba y descargaba el OpenAPI de SNPSAP. No había cliente de concesiones por NIF ni tabla de comunidades. El cliente nuevo reutiliza la referencia al esquema.
- `plan_rehabilita.py` conserva registros de origen, expedientes, actuaciones, finanzas y vínculos en Parquet. El identificador operativo es `case_id` y el importe revisado está en `SUB_AYTO_R_cents`; las publicaciones BOAM/BOCM y la fecha de actualización tienen campos propios. La instantánea S23 contiene 7.990 filas de origen y 2.085 expedientes de 2020–2025. Los vínculos S23 son 1.977 A, 103 B y 5 C según el contrato de esa sesión, independiente de los niveles S40.
- `grants.py` importa PRTR con un `expediente_id` y tablas separadas de vínculos. S11 aporta 7.532 expedientes y 7.561 filas de vínculo parcelario. `territorial_prtr.py` y `public_prtr.py` reutilizan sus contratos territoriales y de publicación. Los identificadores canónicos de los dos conjuntos revisados carecen de una clave compartida con BDNS.
- `address_search.py` conserva un índice SQLite de versiones postales. `cadastral_identity.py` distingue parcelas de unidades de construcción. `plan_rehabilita.py` ya implementa la verificación municipal por alias, número y acceso a CP. Se podrá reutilizar cuando exista una dirección de actuación acreditada o un expediente municipal reconciliado.
- La captura y el análisis se ejecutaron como CLI independiente. La comprobación SHA-256 del archivo v1.04 coincidió con su suma registrada.

## Fuentes verificadas

### BDNS / SNPSAP

La interfaz ofrece un filtro Beneficiario. El micrositio A13 utiliza el mismo contrato documentado y `vpd` identifica el portal. El piloto usó exclusivamente el portal general `GE` en el servidor de producción `https://www.infosubvenciones.es/bdnstrans/api`. [Consulta general](https://www.infosubvenciones.es/bdnstrans/GE/es/concesiones/consulta) · [Consulta A13](https://www.subvenciones.gob.es/bdnstrans/A13/es/concesiones/consulta) · [Swagger](https://www.infosubvenciones.es/bdnstrans/doc/swagger) · [OpenAPI 1.1.0](https://www.infosubvenciones.es/bdnstrans/estaticos/doc/snpsap-api.json)

| GET relativo a la base | Parámetros usados | Resultado observado |
| --- | --- | --- |
| `/regiones` | `vpd=GE` | HTTP 200. ES3 = 25, ES30 = 26 y ES300 = 27 en el árbol oficial. ES300 corresponde al ámbito NUTS de Madrid, de escala provincial. |
| `/concesiones/busqueda` | `vpd=GE`, `regiones=26,27`, `descripcion=Plan Rehabilita`, `descripcionTipoBusqueda=1`, `page=0`, `pageSize=5`, `order=codConcesion`, `direccion=desc` | HTTP 200, 5 filas en la página, 1.872 coincidencias y 375 páginas declaradas. Se examinó exclusivamente la primera página. |
| `/concesiones/busqueda` | `vpd=GE`, `nifCif` completo, `page=0` inicial, `pageSize=25`, `order=codConcesion`, `direccion=asc` | Cuatro HTTP 200. Todas las respuestas terminaron en la primera página. |
| `/convocatorias` | `vpd=GE`, `numConv` | Cinco HTTP 200. El campo `regiones` documenta los ámbitos de impacto de estas convocatorias. |

El filtro territorial permite descubrir concesiones sin censo inicial de NIF. Cuenta coincidencias con los parámetros y la cobertura del portal en ese momento. No convierte resultados en un censo de comunidades, ni el filtro de impacto en geolocalización de un inmueble. El contrato también permite fechas de concesión y de registro, órgano, finalidad, instrumento y número de convocatoria. Las fechas de filtro se expresan como `dd/mm/aaaa`. El paginador usa `content`, `number`, `last` y `totalElements`.

Se observaron ID interno de concesión, código concesión, código público BDNS de convocatoria, título, niveles de administración, fecha de concesión/alta, beneficiario, importe, instrumento y ayuda equivalente. En esta muestra el NIF vino en el primer campo de la cadena de beneficiario y pudo cotejarse con la consulta. Las respuestas no aportaron la localización individual de la actuación. El título de convocatoria sirve como descripción de programa publicada y se conserva el código para agrupar de forma estable.

La guía oficial indica hasta **10 GET por IP y segundo** y hasta **10.000 filas por página**. El piloto espera dos segundos entre inicios de solicitud, limita a cinco NIF, cuatro páginas de 25 por NIF, 20 segundos por solicitud y 2 MiB por respuesta. Rechaza redirecciones, interrumpe los lotes ante 403, 429 o 503 y descarta las páginas incompletas de una consulta. No aplica reintentos automáticos. [Buenas prácticas de la IGAE](https://www.infosubvenciones.es/bdnstrans/estaticos/ayuda/Buenas%20pr%C3%A1cticas%20API%20SNPSAP.pdf)

La API advierte que los datos son dinámicos y su reutilización está sujeta al aviso del portal. El art. 7.7 del RD 130/2019 limita la finalidad y exige anonimización previa cuando la información incluye datos personales. El art. 7.8 establece la ventana ordinaria hasta los cuatro años naturales siguientes para concesiones, reducida al año siguiente en el caso de personas físicas, salvo plazos europeos aplicables. Una respuesta vacía sólo informa sobre el filtro y la publicación observable. El piloto conservó datos normalizados de entidades para uso local y descartó el cuerpo bruto de las respuestas. Falta verificar los términos específicos para una publicación o explotación comercial. [Aviso SNPSAP](https://www.infosubvenciones.es/bdnstrans/GE/es/avisolegal) · [RD 130/2019, art. 7](https://www.boe.es/eli/es/rd/2019/03/08/130/con#a7)

### EmpresasCIF

La ficha de ejemplo muestra NIF, denominación, municipio, provincia, código postal, forma jurídica y una dirección asociada a la ficha. El listado declara **36.259** registros de la categoría en Madrid con fecha **27/09/2022** y describe la selección por prefijo H. Es cobertura declarada por el proveedor. No se ha validado la vigencia de cada ficha ni el significado del domicilio. La tienda anuncia CSV/Excel, venta por provincia y campos de domicilio, municipio, CP y forma jurídica. El enlace anunciado para la API devolvió 404 en la revisión, y quedan por verificar documentación vigente, condiciones, cuotas y venta de un subconjunto de comunidades de Madrid. Sería necesario un presupuesto y condiciones escritas del subconjunto y de la reutilización prevista. No se adquirieron datos ni se consultó en BDNS el NIF de esa ficha. [Listado de Madrid](https://www.empresascif.com/formas-juridicas/comunidades-de-propietarios/madrid/) · [Ficha de ejemplo](https://www.empresascif.com/empresa/0dad-prop-cl-niquel-n-23-madrid/) · [Catálogo comercial](https://www.empresascif.com/comprar-base-de-datos-cif/) · [Enlace anunciado a la API](https://www.empresascif.com/api-empresas-cif/)

### Geoportal y boletines de Madrid

Se leyeron los metadatos del [Geoportal](https://geoportal.madrid.es/IDEAM_WBGEOPORTAL/dataset.iam?id=00000009-b145-11ea-a01e-ecb1d753f6e8) y se obtuvo HTTP 200 en el [MapServer](https://sigma.madrid.es/hosted/rest/services/VIVIENDA/VIV_PLAN_REHABILITA_MADRID/MapServer?f=pjson) y [su inventario de capas](https://sigma.madrid.es/hosted/rest/services/VIVIENDA/VIV_PLAN_REHABILITA_MADRID/MapServer/layers?f=pjson). El servicio declara 123 capas de entidades y 19 grupos. Hay ediciones 2020–2024, un acumulado, dos rangos de escala y capas APIRU/ARRU. Una misma ayuda puede estar en la edición, el acumulado y varias capas temáticas. Las capas de total a escala de detalle (11, 34, 57, 108, 131 y 80) ofrecen número de expediente, vial, distrito, zona, convocatoria, presupuesto protegible, subvención revisada, referencias de publicación y fecha de actualización. No incluyen NIF o código BDNS. La auditoría de esquemas no demuestra altas adicionales frente al ZIP ya integrado, que además incluye 2025. Las capas de ámbitos son potencialmente adicionales, pero en esta sesión se examinó su esquema sin capturar entidades.

La fecha de datos que muestra la ficha del Geoportal es **12/12/2022**. La comprobación histórica de S29 constató igualdad SHA del ZIP oficial y el local, con cabecera `Last-Modified` del **19/10/2026**. Son fechas de metadatos y del recurso respectivamente. No se determinó la actualización de la última entidad del servicio. El Geoportal remite a la política municipal de reutilización. Para el ZIP ya rige la evaluación específica documentada en S29. Una extensión a capas nuevas o anexos debe verificar las condiciones aplicables a esos productos. [Política del Geoportal](https://wpgeoportal.madrid.es/que-es-el-geoportal-del-ayuntamiento-de-madrid/) · [Condiciones municipales](https://datos.madrid.es/pages/condiciones-generales-ayuntamiento-de-madrid) · [Auditoría S29](sesion_29_paquete_produccion.md)

El anexo público del **BOAM 9.515/3377** muestra el puente más prometedor para Plan Rehabilita: una concesión definitiva con expediente, vial y número, beneficiario, NIF, importe concedido y fecha de decreto. Se verificó el esquema publicado. La descarga directa desde el entorno devolvió 403 para tres documentos municipales y no se cotejaron filas del piloto con esos anexos. La propuesta definitiva y la resolución publicada tienen alcances distintos. [Anexo BOAM](https://sede.madrid.es/UnidadesDescentralizadas/UrbanismoyVivienda/Vivienda/PLAN%20REHABILITA%20MADRID%202022/Ficheros/boam9515_3377_RH_2022.pdf)

## Resultado real

La selección usó cuatro NIF distintos publicados por el SNPSAP con denominación explícita de comunidad de propietarios y NIF H con control válido. Se dejó fuera la quinta fila de descubrimiento, cuya denominación usaba una abreviatura. Ningún NIF se generó o dedujo de un portal. La estrategia favorece comunidades ya beneficiarias de Plan Rehabilita y no permite extrapolar a Madrid ni estimar probabilidad de concesión.

| Indicador | Resultado |
| --- | ---: |
| Comunidades identificadas / NIF consultados correctamente | 4 / 4 |
| Concesiones publicadas / nominal | 7 / 544.449,67 € |
| 2023 | 6 / 491.012,09 € |
| 2024 | 1 / 53.437,58 € |
| D por ámbito de convocatoria ES300 Madrid | 4 |
| D por ámbito de convocatoria ES3 Comunidad de Madrid | 3 |
| A, B, C y E | 0 cada uno |
| Ámbito de convocatoria verificable / ubicación individual verificable | 100 % / 0 % |
| Filas observadas con ID BDNS repetido o contradictorio | 0 |
| Pares candidatos Plan Rehabilita por edición e importe revisado | 3 |
| Pares candidatos PRTR por fecha de concesión e importe | 0 |
| Duplicados interfuente confirmados | 0 |

| Convocatoria BDNS | Programa | Concesiones | Nominal observado |
| --- | --- | ---: | ---: |
| 566922 | Plan Rehabilita Madrid 2021 | 3 | 244.869,06 € |
| 634401 | Plan Rehabilita Madrid 2022 | 1 | 116.032,85 € |
| 654742 | PEAV 2022–2025, mejora de accesibilidad 2022 | 1 | 40.110,18 € |
| 698177 | Plan Regional de Ascensores 2023 | 1 | 90.000,00 € |
| 722972 | PEAV 2022–2025, mejora de accesibilidad 2023 | 1 | 53.437,58 € |

Los tres pares candidatos siguen pendientes de cotejo documental. El importe revisado del Geoportal puede diferir del nominal de BDNS. Un resultado sin coincidencia por importe o fecha permite poca inferencia sobre duplicados. El total se calcula sobre los ID únicos de BDNS. Los expedientes de Plan y PRTR quedan fuera de ese total. Las agrupaciones ES300 y ES3 se refieren a etiquetas de convocatorias y no representan áreas disjuntas. [Plan Rehabilita 2021](https://www.bocm.es/boletin/CM_Orden_BOCM/2021/06/08/BOCM-20210608-37.PDF) · [Plan Rehabilita 2022](https://www.bocm.es/boletin/CM_Orden_BOCM/2022/06/23/BOCM-20220623-49.PDF) · [PEAV 2022](https://www.comunidad.madrid/sites/default/files/doc/vivienda/rehab2022_convocatoria_bocm-20221024-22.pdf) · [Ascensores](https://www.comunidad.madrid/sites/default/files/doc/vivienda/ascensores2023_conv_bocm-20230526-14.pdf) · [PEAV 2023](https://www.bocm.es/boletin/CM_Orden_BOCM/2023/10/26/BOCM-20231026-23.PDF)

## Contrato y ejecución

`bdns.py` gestiona el acceso y la paginación. `territorial_pilot.py` valida semillas revisadas, normaliza concesiones, clasifica evidencia y calcula métricas. Mantiene por separado comunidades, concesiones normalizadas, concesiones vinculadas y métricas. Se reutilizan PyArrow y la validación de forma de referencia catastral de PRTR. Los importes se almacenan como enteros en céntimos y las fechas de concesión como fechas ISO. En los registros de comunidad, `direccion_documentada`, `codigo_postal` y `municipio` describen a la entidad según su fuente. El piloto no rellena esos campos por inferencia de la denominación. Se consolidan filas de identificación idénticas y se conservan conflictos como ambiguos. La clave H y su control son parte de la validación, junto con denominación, tipo de entidad revisado y procedencia. [Composición del NIF de entidades](https://www.boe.es/eli/es/o/2008/02/20/eha451/con)

| Nivel | Evidencia admitida |
| --- | --- |
| A | Referencia parcelaria de formato válido y confirmación documental revisada vinculada al ID de concesión. |
| B | Dirección de actuación documentada para la concesión. |
| C | Código postal documentado para la actuación. |
| D | Municipio o ámbito documentado. Si procede de la convocatoria, queda identificado como tal y el campo municipio de actuación sigue vacío. |
| E | Ubicación y ámbito sin acreditar. Incluye los casos con sólo domicilio fiscal. |

La entrada privada contiene una lista `comunidades` con `nif`, `denominacion`, `tipo_entidad`, `fuente_identificacion`, `fecha_consulta`, `condiciones_reutilizacion` y, cuando proceda, `municipio`, `codigo_postal`, `direccion_documentada`. `actuaciones` recibe evidencia revisada con `id_concesion`, `ambito` igual a `actuacion`, `fuente` HTTPS y los campos geográficos documentados. `ambitos_convocatoria` recibe `id_convocatoria`, `fuente` y `ambito_territorial`. La evidencia de actuación requiere revisión humana previa, incluida la comprobación de parcela para A. La CLI no geocodifica ni verifica la afirmación del documento de entrada por sí sola.

Los datos del piloto están en `data/raw/territorial_pilot/` y `data/processed/territorial_pilot/`, ignorados por Git. El resultado de referencia es `s40_final_01/metricas.json`, derivado de la captura `s40_captura_01` con un replay sin peticiones. Los códigos de convocatoria y las métricas del informe pueden compartirse como resultados metodológicos. La preparación de una capa pública queda pendiente de revisión y de agregados que eviten la identificación por celdas pequeñas.

```bash
# Replay exacto de las concesiones capturadas con la evidencia revisada local.
PYTHONPATH=src .venv/bin/python -m madrid_rehab.territorial_pilot \
  --input data/raw/territorial_pilot/s40_entrada_revisada.json \
  --replay data/processed/territorial_pilot/s40_captura_01 \
  --run s40_replay_nuevo

# Captura nueva. Usar otro nombre y retirar --replay para consultar los NIF
# revisados en el JSON local. Una captura nueva puede cambiar con el portal.
.venv/bin/ruff check src tests
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p test_territorial_pilot.py -v
(cd data/deployment && sha256sum -c madrid_rehab_v1_04.sha256)
```

## Viabilidad y sesión 41

BDNS permite construir una capa de concesiones por convocatoria y ámbito de impacto, y Plan Rehabilita aporta direcciones ya contrastadas para muchos expedientes locales. El enlace entre ambos es el paso pendiente para estimar concentración por barrio. La sesión 41 debería acotar el cotejo a **hasta 20 concesiones de una sola edición de Plan Rehabilita**. Obtener el anexo definitivo por un canal municipal permitido, cotejar NIF, fecha, importe concedido y convocatoria con BDNS, y verificar el número de expediente resultante contra una fila exacta de S23. Mantener discrepancias, modificaciones y los expedientes con varias actuaciones en revisión. Si el puente es inequívoco, usar la dirección de la actuación y reutilizar el vínculo catastral S23 únicamente cuando cumpla su propio contrato. Medir cobertura de cada paso, pares confirmados, conflictos y causas de pérdida. Para PRTR, buscar un puente documental equivalente antes de sumar fuentes. Los datos de S40 son insuficientes para un ranking comercial por zona o predicciones de 2027.
