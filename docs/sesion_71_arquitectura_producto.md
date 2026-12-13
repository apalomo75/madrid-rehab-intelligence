# Sesión 71 · Arquitectura de producto

## Capas de acceso

| Capa | Datos y reglas |
|---|---|
| Pública reutilizable | Agregados o documentos cuya licencia, atribución, granularidad y redistribución estén revisadas por fuente. |
| Publicación por revisar | Geometrías, directorios, reproducciones documentales y métricas con condiciones pendientes. Revisar privacidad y términos antes de activar una capa. |
| Privada | Comunidades y beneficiarios identificables, contactos restringidos, controles internos y cronologías de investigación. |
| Revisión de evidencia | Identidades ambiguas y asociaciones candidatas. Mostrar fuente, método, fecha y motivo a usuarios autorizados. |

## Proyección de consultas

- **Panel y mapa.** Una vista de cobertura consulta `s71_resource` por volumen y estado. Un servicio de alcance devuelve ámbito, unidad, fecha y procedencia por capa. El mapa de eventos consulta `s70_event_portal_evidence` por municipio y portal.
- **Buscador y ficha.** Un índice postal utiliza namespace, identificador y ámbito municipal. Los vínculos con RC14 aparecen con granularidad parcelaria. La ficha consulta presupuestos y actos mediante expediente, autoridad y fase. Los enlaces físicos requieren identidad de edificio o unidad acreditada.
- **Observatorios.** Procesar Parquet por familia, periodo y ámbito. Las vistas de energía deben conservar el alcance del certificado. Las de ayudas separan solicitud, concesión, obligación y pago. Las vistas estadísticas muestran su denominador observado.
- **Directorio y grafo.** Una vista de roles separa organización, sede, servicio indicado y actuación publicada. Un índice privado relaciona menciones documentales y sus fuentes con estados explícitos para evidencias, declaraciones y candidatos.
- **Calidad.** Un endpoint privado ofrece balance por hash y conjunto. Los gaps combinan los indicadores canónicos con controles de claves y referencias de las capas analíticas. Toda métrica muestra su unidad de recuento y el ámbito investigado.

El catálogo SQLite referencia los Parquet por hash y conjunto. La aplicación puede incorporar vistas materializadas seleccionadas y consultas por proyección en vez de cargar archivos completos. Las salidas públicas requieren una revisión de campo y fuente antes de exponerse.
