# Sesión 71 · Catálogo funcional

La matriz privada `web_features_prioritized.csv` describe 18 funcionalidades, la pregunta que resuelven, sus fuentes, las relaciones y los requisitos de evidencia y reutilización. A indica construcción posible con las consultas existentes. B requiere una vista o normalización. C exige conciliación, D una fuente adicional y E restringe la salida pública.

## Funciones construibles con la evidencia actual

- Panel de cobertura por fuente, categoría y estado con el balance de ocurrencias.
- Mapa de referencias documentales por portal, con indicación del método y del estado de enlace.
- Observatorios de parque y energía con periodos, unidades y escalas identificables.
- Calendario de programas por ámbito, publicación y fase.
- Derivación institucional por municipio con procedencia y vigencia del canal.
- Auditoría de campañas que distingue las cifras reportadas por el proveedor de los controles propios.

Buscador postal, cronologías por expediente, observatorios de contratación y ayudas y directorio profesional requieren vistas o normalización adicional. La ficha física, el grafo y la interpretación de indicios requieren mejores relaciones y verificación independiente. El estado actual de ascensores requiere un inventario vigente. Las fichas privadas de beneficiarios y comunidades identificables quedan reservadas a revisión autorizada.

## Consulta reproducible de una familia

```bash
.venv/bin/python - <<'PY'
import csv
import pyarrow.parquet as pq

with open("reports/session_71/family_query_validation.csv", newline="") as stream:
    family = next(row for row in csv.DictReader(stream)
                  if row["family"] == "audit_indicator")
file = pq.ParquetFile(family["example_path"])
print(file.metadata.num_rows)
print(next(file.iter_batches(
    columns=["document_locator", "metric_path", "count_value"], batch_size=3
)).to_pylist())
PY
```

Las 49 familias disponen de una comprobación equivalente con esquema, volumen, unidad, hash y localizador. Una fila de control, una evidencia y una entidad canónica se mantienen como unidades distintas en cualquier pantalla o exportación.
