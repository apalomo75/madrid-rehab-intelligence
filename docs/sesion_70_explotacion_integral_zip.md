# Sesión 70 · Explotación del ZIP BOTDOT

La sesión amplía S69 en una copia coherente. Los registros canónicos de S69 se conservan y los nuevos modelos consultables quedan catalogados en S70. Los conjuntos se versionan por hash y conjunto lógico. El inventario original y la documentación consultada distinguen los lotes principales, las evidencias, los directorios, las capas geográficas de enlace y los históricos.

La auditoría usa las mismas 2.727.356 ocurrencias y los mismos 645 miembros que S69. El numerador complementario de S70 incluye observaciones, candidatos, agregados y representaciones alternativas consultables según su unidad. El informe conserva el numerador original de S69 para mostrar el efecto del cambio de alcance. Las ocurrencias estructuradas pueden contener varias representaciones de un hecho. Las cifras de conservación, cobertura y altas canónicas se leen por separado.

## Resultado de integración

| Unidad | Resultado |
|---|---:|
| Miembros con original verificado por hash | 645 |
| Miembros con todas sus ocurrencias consultables | 285 |
| Miembros estructurados con cobertura parcial | 12 |
| Documentos, código no ejecutado, contenedores y otros miembros sin filas | 106 |
| Recursos del registro de 344 pendientes S69 resueltos | 186 |
| Ocurrencias semánticamente consultables | 2.721.075 |
| Ocurrencias pendientes | 6.281 |
| Ocurrencias agregadas consultables | 106.733 |

El **99,77 %** de cobertura por ocurrencia corresponde a 297 conjuntos tipados y a los enlaces verificados con representaciones históricas. Quedan 254 miembros estructurados con alguna parte pendiente, incluidos los 12 parcialmente representados. El inventario los reporta por localizador, con las variantes y el motivo disponible. Las clasificaciones funcionales de recursos pendientes son propuestas de revisión.

El archivo provincial tiene 11 tablas con 1.184.741 ocurrencias. Sus observaciones cubren certificados, edificios, actos urbanísticos, contratación, programas, profesionales y fuentes. Las filas históricas de certificados con códigos previamente conocidos se pueden consultar en la capa histórica con su versión, y no incrementan el censo canónico. Las 293.960 correspondencias de S67 reutilizan el destino tipado de una representación equivalente.

La tabla `s70_event_portal_evidence` contiene 24.723 puentes con identificadores de evento presentes en el paquete y portales cotejados con S69. Otras 3.504 asociaciones permanecen candidatas. Estos puentes permiten consultar la cronología de observaciones del ZIP por portal y mantienen separado el enlace con un expediente canónico o un edificio físico.

## Archivos de control

- `resource_semantic_coverage.csv` clasifica cada miembro y enlaza las capas consultables.
- `row_semantic_coverage.csv` registra el balance de estados por recurso. Los localizadores viven en las capas o en los registros de S69 y S67.
- `remaining_semantic_gaps.csv` identifica recursos parciales y pendientes y conserva los errores observados.
- `integration_validation.json` registra los controles críticos. `checkpoint_status.json` indica el estado y la orden de reanudación.
- `data_relationships.csv` distingue tipos de enlace y métodos del proveedor. Los recuentos se expresan en ocurrencias o pares distintos dentro de cada conjunto.

## Validación

`PRAGMA integrity_check` devolvió `ok` y la comprobación de claves foráneas dio cero incidencias. Las 126 tablas de S69 se preservaron y el SHA-256 de S69 coincide con el medido al inicio. Se verificaron los hashes y recuentos de los Parquet. La segunda ejecución escribió cero recursos, equivalencias históricas y puentes territoriales. Pasaron 19 pruebas focalizadas y Ruff.

El control agregado cotejó el CSV y el Parquet de 91.699 filas por parcela. Las sumas originales y derivadas de la muestra de viviendas y de las siete letras coinciden. El informe conserva los totales por columna para reproducir el control sin sumar capas heterogéneas.

## Reanudación local

Desde la raíz del repositorio y con el directorio privado S70 preservado:

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session70 --validate
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session70_reporting --gaps
```

El primer comando reutiliza los checkpoints confirmados. Para ampliar la integración, incorporar un contrato al catálogo de adaptadores y ejecutar los mismos comandos. Las lecturas que fallen se conservan en el informe y podrán reintentarse. Los archivos de prueba, el catálogo y los Parquet son locales. El ZIP de Windows y las bases históricas se abren en lectura. El proceso no ejecuta el código ni las vistas SQL suministradas por el proveedor.
