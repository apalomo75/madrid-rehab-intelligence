# Sesión 67 · Auditoría de conservación del ZIP BOTDOT

Se verificó el SHA-256 del ZIP original, los 131 miembros y los 281.047.193 bytes del inventario recursivo. Los seis lotes y el CSV de planificación coinciden con las siete entradas del manifiesto. El motor ZIP inspeccionó además los bytes del archivo, validó el CRC durante la lectura y reprodujo el inventario de miembros. S64, S65 y S66 se abrieron para lectura. No se repitió la fusión.

## Resultado fila a fila

| Estado principal | Filas |
| --- | ---: |
| A · Alta de identidad documentada | 1.126 |
| B · Enriquecimiento de una identidad existente | 1.513 |
| C · Evidencia documental recuperable | 313.741 |
| D · Duplicado o coincidencia histórica con ocurrencia conservada | 768 |
| E · Referencia ambigua o incompleta recuperable | 6.772 |
| F · Dato agregado o representación alternativa | 311.871 |
| G · Exclusión por restricciones de reutilización | 0 |
| H · Error de lectura o procesamiento | 0 |
| I · Sin correspondencia demostrable | 0 |
| J · Fila estructurada conservada solo en origen | 0 |
| **Total** | **635.791** |

El total suma ocurrencias de formatos y vistas materializadas del proveedor. Una fila CSV y su representación en una tabla SQLite pueden contar dos veces como ocurrencias del ZIP. Se cotejaron 340.771 ocurrencias estructuradas directas con su localizador y contenido en S65. Todas conservan la misma observación en S66. Otras 295.020 filas de tablas SQLite tienen una ocurrencia CSV de destino demostrada. Los 16.851 registros F restantes son selecciones, agregados o estadísticas con ocurrencia directa.

La prueba alternativa limita la búsqueda a pares CSV/tabla del mismo lote detectados en el inventario histórico, compara el conjunto completo de columnas y valores y consume una ocurrencia por cada fila equivalente. El control de 97 filas que diferían en representación serializada confirmó igualdad decimal exacta exclusivamente en columnas con sufijo `_eur`. No se redondearon importes. La comparación también permite el nulo SQLite frente a un campo CSV vacío y conserva ambos originales. Los localizadores SQLite son ordinales del original fijado por SHA-256. Las 17 vistas SQLite se inventariaron y quedaron sin ejecutar. Los 10 documentos se contabilizaron aparte de las filas tabulares. Los nueve ZIP se contabilizaron como contenedores.

No se demostró pérdida de filas estructuradas en el universo auditado ni se encontraron altas pendientes por una omisión de importación. Los campos conservados como evidencia siguen accesibles aunque carezcan de entidad o enlace físico. El estado E preserva 6.772 referencias para revisión. El cero en G significa que no se identificó una **exclusión de filas completas** por licencia en este inventario. La procedencia de BOTDOT tampoco otorga por sí sola permiso para redistribuir. Los campos sujetos a las salvaguardas de S65 siguen en el carril privado.

## Categorías, enriquecimientos y transición

- `zip_row_reconciliation.csv` presenta el balance exclusivo por recurso y tabla. `zip_row_ledger.csv.gz` contiene el localizador y la evidencia de destino de cada ocurrencia. `zip_unaccounted_rows.csv`, `zip_excluded_records.csv` y `zip_recovery_candidates.csv` conservan sus encabezados aunque no haya incidencias tras el cotejo. `zip_pending_references.csv` conserva la cola E.
- `zip_category_preservation.csv` desglosa las categorías del registro fila a fila. `zip_category_transition.csv` compara unidades compatibles entre S64, S65 y S66. `zip_extended_categories.csv` comprueba las 18 definiciones de S65 sin sumar categorías que se solapan.
- Se cotejaron las 109 tablas de S65 en S66 por claves y valores. Se conservaron también las decisiones comerciales, las referencias comunitarias, las relaciones y los enriquecimientos. Las 80 concesiones canónicas nuevas de S66 proceden de su propia adquisición y permanecen fuera del recuento de altas históricas de BOTDOT.
- Los 3.871 registros brutos de ayudas se mantienen como observaciones con sus fases de origen. Las menciones comunitarias con NIF y sin NIF tienen sus propios recuentos en la matriz. ITE/IEE, licencias, actuaciones, CP/RC14, portales y CEEE mantienen sus unidades y ámbito de evidencia. Un NIF válido, una coincidencia por código y una actuación ejecutada exigen pruebas distintas.

## Reproducción

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.acquisition.audit_botdot
PYTHONPATH=src .venv/bin/python -m madrid_rehab.acquisition.audit_metrics
```

La primera orden coteja hashes, filas, localizadores e integridad SQLite. La segunda genera las matrices derivadas sin reimportar. Los resultados detallados son privados. El motor registra un estado de admisión por ocurrencia, exige SHA-256 para los originales y mantiene las referencias ambiguas y las categorías no mapeadas. El balance permite detectar omisiones antes de usar una nueva base de trabajo.
