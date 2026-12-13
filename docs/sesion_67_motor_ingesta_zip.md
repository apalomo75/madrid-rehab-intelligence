# Sesión 67 · Motor local de ingesta ZIP

El motor conserva los bytes de cada paquete y miembro por SHA-256. El índice de paquetes y la caché SQLite de lectura viven en `data/private/acquisition/`. Copia la base origen mediante SQLite Backup cuando se indica un nuevo destino. La base anterior se abre para lectura. Una salida existente se admite exclusivamente si pertenece al flujo de trabajo y está vinculada a esa base. El destino registra ejecuciones, rutas anidadas, recursos, filas, estados, fuentes, enlaces y checkpoints por transacción.

## Uso

Colocar cada entrega en `data/private/incoming/`. En Ubuntu, desde la raíz del repositorio:

```bash
export PYTHONPATH=src
ZIP=data/private/incoming/nuevo.zip
BASE=data/private/session_66/master_session66.sqlite
OUT=data/private/session_67/work_nuevo.sqlite

.venv/bin/python -m madrid_rehab.acquisition inspect "$ZIP"
.venv/bin/python -m madrid_rehab.acquisition plan "$ZIP" --base "$BASE"
.venv/bin/python -m madrid_rehab.acquisition import "$ZIP" --base "$BASE" --output "$OUT"
.venv/bin/python -m madrid_rehab.acquisition report "$OUT"
.venv/bin/python -m madrid_rehab.acquisition verify "$OUT"
```

`inspect` inventaría miembros, rutas, formatos, hashes, columnas, tipos de muestra y estados de lectura. `plan` consulta la base en modo de solo lectura y estima coincidencias por evidencia e identidad. `import` conserva originales, filas y referencias pendientes, aplica los adaptadores autorizados y verifica SQLite antes de dar por terminada una ejecución. `report` muestra el resultado y los recursos que requieren revisión. `verify` comprueba integridad, claves foráneas, balance de ocurrencias y hashes de los originales. El replay con el mismo paquete y fichero de aprobación reusa los checkpoints y produce cero altas adicionales.

La opción global `--store` cambia el almacén. `--limits` acepta un JSON con `archive`, `member`, `expanded` en bytes y `entries`, `depth` como contadores. Los valores predeterminados son 1 GiB de ZIP, 512 MiB por miembro, 2 GiB de expansión acumulada, 20.000 entradas y ocho niveles anidados. Los archivos cifrados o no legibles aparecen con su estado. Las rutas hostiles y límites excedidos abortan antes de integrar. Los miembros se guardan por hash, fuera de las rutas que trae el archivo, sin permisos de ejecución.

## Lectores y admisión

La versión lee CSV/TSV, JSON/JSONL, Excel XLSX, tablas SQLite, Parquet, XML, GeoJSON y documentos TXT. Las vistas y tablas virtuales SQLite se inventarían sin ejecución. PDF, DOCX, XLS antiguo, SQL y formatos sin lector autorizado quedan como documentos originales pendientes. Los esquemas desconocidos conservan el contenido y se presentan con columnas y tipos, sin inventar entidades ni eliminar información. La detección de delimitador y codificación es heurística. Un error de lectura queda registrado y el original permite revisar los casos que no pudieron interpretarse.

El adaptador automático de esta versión acepta fichas profesionales normalizadas con `display_name` y `role`. Reutiliza el reconciliador del catálogo y conserva prospectos sin contacto; una identidad ambigua queda como ocurrencia pendiente. Para activar el adaptador, un operador debe aportar un JSON externo mediante `--sources`. La clave es el SHA-256 del recurso inspeccionado y su valor contiene `url`, `terms` y `adapter: "professionals_v1"`. Si se incluye `original_sha256`, el original debe estar en el mismo ZIP. El ZIP no puede aprobarse a sí mismo. Para comunidades, fases de ayuda, territorio y otros esquemas, la versión registra evidencia tipada o pendiente. Su promoción especializada requiere definir el adaptador y revisar las condiciones.

## Prueba de aceptación

La prueba usó una copia de trabajo de S66 y un ZIP con 29 filas profesionales reales procedentes de ECU y RITE, junto con sus originales verificados. El resultado aportó 27 ocurrencias de evidencia a 26 identidades preexistentes y mantuvo dos referencias profesionales en revisión. Las otras 19 filas se conservaron como evidencia pendiente del XLSX original. No se crearon entidades duplicadas. El replay produjo cero altas y mantuvo tamaño y fecha de modificación de la base de trabajo. `verify` devolvió integridad correcta, cero infracciones de claves foráneas y cinco blobs verificados. La prueba histórica solo ejecutó inspección, reconciliación y vista previa del ZIP de BOTDOT.

## Partes que se ejecutan sin IA

Recepción, extracción segura, hashes, inventario, perfilado, comparación, admisión profesional autorizada, checkpoints, verificación e informes se ejecutan localmente con Python y SQLite. Los casos con identidad ambigua, cambios de esquema, condiciones de reutilización pendientes y nuevas semánticas necesitan revisión humana; Codex puede intervenir en esos casos puntuales.

El acceso remoto es explícito y optativo. `check madrid-grants` usa HEAD con ETag y Last-Modified, si el servidor los ofrece, para el CSV de subvenciones CC BY 4.0 ya documentado. `download madrid-grants` usa GET y conserva el resultado por SHA-256 sin importarlo. Un servidor sin validadores genera estado indeterminado en HEAD. La prueba del cliente HTTP se hizo con respuestas controladas: esta auditoría no realizó consultas remotas ni descargas.

La siguiente prioridad es incorporar los adaptadores revisados de ayudas y comunidades de S66, seguidos de los adaptadores ITE/IEE y territoriales. Para PDF y DOCX, incorporar únicamente lectores revisados y preservar página o localizador. Para grandes paquetes, el diseño actual mantiene una sola copia de trabajo y reusa índices y blobs; conviene conservar el almacén junto a las bases que lo referencian.
