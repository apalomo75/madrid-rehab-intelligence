# Sesión 70 · Arquitectura analítica

SQLite mantiene el catálogo y las relaciones de procedencia. Los Parquet se guardan bajo `data/private/session_70/datasets/` por familia. Mover la base requiere mover también ese árbol, conservando las rutas relativas de `s70_dataset`.

## Consulta reproducible

```bash
.venv/bin/python - <<'PY'
from contextlib import closing
from pathlib import Path
import sqlite3

import pyarrow.parquet as pq

root = Path("data/private/session_70").resolve()
with closing(sqlite3.connect((root / "master_session70.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
    for unit, name in db.execute(
        "SELECT unit,file FROM s70_dataset WHERE family='energy_aggregate' ORDER BY unit"
    ):
        f = pq.ParquetFile(root / name)
        print(unit, f.metadata.num_rows)
        if "pisos_letra_A" in f.schema_arrow.names:
            print(next(f.iter_batches(
                batch_size=3, columns=["_source_locator", "codigo_ine", "rc14", "pisos_letra_A"]
            )).to_pylist())
PY
```

Los tipos físicos de columnas y el hash de cada Parquet están en el catálogo. Las geometrías procedentes de GeoJSON se conservan como WKB con coordenadas de la fuente y el recurso preserva cualquier metadato geográfico original. Los campos mixtos o sin contrato numérico permanecen como texto para evitar alterar códigos, unidades o importes. La contabilidad sigue por ocurrencia y conserva las capas alternativas para auditoría. Los análisis por entidades deben usar la clave y la unidad del modelo con el ámbito indicado.
