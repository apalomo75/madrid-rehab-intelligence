# Sesión 71 · Cierre semántico del ZIP BOTDOT

Se alcanzó el 100 % del universo estructurado contabilizado en S69 y S70. Los 645 miembros comprenden 539 recursos con sus filas semánticamente consultables y 106 miembros sin ocurrencias estructuradas en el inventario. Se cerraron los 254 recursos pendientes de S70 y sus 6.281 ocurrencias. El saldo es 2.727.356 consultables y cero pendientes.

La unidad de balance es la ocurrencia de origen. Dos rutas de recursos idénticos comparten destino y conservan sus apariciones en el balance. Los indicadores desglosados de un documento JSON tienen su propio localizador anidado y cuentan como una sola ocurrencia de origen por registro inventariado. Por eso el volumen físico de las capas analíticas difiere del balance de entradas.

Los adaptadores cubren los restos de cinco SQLite históricos mediante la exclusión de localizadores ya conciliados en S70, los extractos CSV y TSV, las geometrías GeoJSON de huellas y ámbitos y los controles JSON de cobertura y validación. Entre las incorporaciones hay referencias de contratación, programas, padrones, roles, alias profesionales, muestras energéticas y notas de procedencia. Aparecieron dos familias con acceso específico, indicadores de auditoría y ejemplos de validación del proveedor. Los ejemplos se conservan como tales. Se mantienen los estados documentales, los candidatos y la vigencia literal. Los 24.723 puentes evento–portal cotejados y las 3.504 asociaciones candidatas de S70 se conservaron. La sesión no añadió enlaces verificados ni amplió censos canónicos.

La validación de SQLite devolvió `ok`, sin infracciones de claves foráneas. Se cotejaron las 130 tablas de S70, se verificó el SHA-256 del ZIP y el replay añadió cero recursos. El catálogo consultó las 47 familias heredadas y las dos nuevas. Los años y ámbitos mostrados en el catálogo corresponden a muestras de consulta y se interpretan con el esquema y el alcance de cada fuente.

## Entregables y reanudación

El balance está en `reports/session_71/final_semantic_coverage.csv`. El detalle de los 254 recursos está en `resource_resolution.csv`, sus rutas y hashes enlazan con `s71_dataset` y `s71_disposition`. El estado de validación y el punto de reanudación están en `integration_validation.json` y `checkpoint_status.json`.

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session71 --validate
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session71_reporting
```

Para regenerar únicamente los informes sobre una base ya validada basta el segundo comando. Los Parquet heredados conservan su ubicación en S70. Los nuevos están bajo `data/private/session_71/datasets/`.
