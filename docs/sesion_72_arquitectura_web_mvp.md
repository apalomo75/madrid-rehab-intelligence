# Sesión 72 · Arquitectura del MVP sobre S71

La interfaz conserva la navegación municipal y la ficha técnica de la Streamlit existente. Los módulos de S71 entran mediante vistas de lectura y adaptadores reutilizables. Las 18 funciones catalogadas en S71 conservan su clase de viabilidad. El MVP incorpora primero las consultas de cobertura, el mapa documental y el observatorio energético. El calendario de programas cabe en la misma arquitectura. La ficha física completa y el grafo requieren conciliación adicional.

## Consultas y filtros

| Módulo y pregunta | Datos y consulta | Filtros e indicadores | Visualización y acceso |
|---|---|---|---|
| Mapa documental. ¿Qué evidencia se publicó para este portal? | `s70_event_portal_evidence`, `s69_location` y catálogo `portal_geometry`. Unión por municipio y namespace de portal. | Municipio, NDP/AD, fuente, periodo, tipo y estado de vínculo. Contar expedientes solo tras deduplicar su clave documental. | Capas y ficha de evidencia. Candidatos y cronologías identificables en privado. |
| Energía y parque. ¿Qué distribución tiene el universo observado? | Parquet `energy_aggregate`, `energy_certificate`, `housing_stock`, `housing_aggregate`. Agregar por ámbito, corte y alcance compatible. | Municipio, barrio/distrito si consta, antigüedad, ámbito de certificación y cohorte. Denominador por capa. | Distribuciones y coropletas. Atribución y anonimización de derivados aprobados. |
| Profesionales. ¿Qué servicios y canales constan en una zona? | Proyección de `gap_analysis.model.professionals` y capas `professional_evidence`, `professional_link`, `professional_channel`. | Categoría, especialidad, sede, zona declarada, canal y evidencia. Contar identidad por ID canónico y oficina por separado. | Lista y ficha interna. Exportación pública solo de campos y fuentes autorizadas. |
| Actividad. ¿Qué actos se documentan y en qué orden? | `s65_administrative_observation`, `s66_record`, `urban_act`, `event_index`, `contract_evidence`. Vista por órgano, expediente, fase, fecha y fuente. | Municipio, tipo, fase, ejercicio y calidad de georreferencia. Conservar licitación, adjudicación y ejecución como etapas distintas. | Cronología y series, con expedientes residenciales restringidos. |
| Ayudas. ¿Qué fases e importes se observan por programa? | `grant_event` y capas `grant_stage`, `grant_document`, `programme_schedule`. Declarar base del importe y revisión de versiones. | Programa, fase, municipio, ejercicio y evidencia. Sumar importes solo dentro de una base comparable. | Calendario, serie y agregados. Beneficiarios identificables y expedientes privados fuera de la salida pública. |
| Calidad. ¿Qué importaciones, fuentes y relaciones necesitan revisión? | `s71_resource`, `s71_disposition`, catálogo de capas e informes de gaps. | Lote, adaptador, familia, estado, folio, hash. Contar por unidad de observación y mostrar conflictos. | Tabla y tarjetas con acceso interno y auditoría. |

Consulta privada para validar el mapa antes de crear vistas:

```sql
SELECT event_id, portal_id, source_method, source_url, source_locator, status
FROM s70_event_portal_evidence
WHERE municipality_code = :ine AND portal_id = :portal
ORDER BY status, event_id
LIMIT :page_size;
```

La clave del certificado, su ámbito, el portal, la parcela y el edificio conservan identidades propias. Los resultados CARTO se recortan por ámbito y caja. La capa de consultas devuelve estado de evidencia, cobertura, fecha y atribución junto con cada conjunto.

Para los agregados se usa PyArrow con proyección de columnas, filtros de partición y caché por versión de manifiesto. Para el mapa se reutilizan el límite de geometrías por vista, el callejero y el flujo de navegación actual. Validar índices con `EXPLAIN QUERY PLAN` antes de materializar vistas. Usar paginación por cursor y cachear metadatos de fuentes. Objetivos de aceptación, pendientes de medir, son p95 de 300 ms para ficha documental caliente, 1 s para agregado filtrado y 500 geometrías por respuesta. Registrar hardware, caché y conjunto medido.

## Contrato de publicación

La web interna accede mediante autorización a los derivados privados en modo lectura. La web pública recibe un producto separado y con campos permitidos por origen. CEEE y límites administrativos pueden alimentar derivados cuando se confirme atribución, licencia efectiva y granularidad. Catastro exige respetar las condiciones del producto transformado. Revisar reutilización de las capas BOTDOT, expedientes y contactos antes de exportar. Las referencias comunitarias, direcciones sensibles y relaciones candidatas de dossiers se quedan en la vista interna.
