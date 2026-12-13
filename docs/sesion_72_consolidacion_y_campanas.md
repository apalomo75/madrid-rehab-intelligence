# Sesión 72 · Consolidación y campañas BOTDOT

El punto de partida es S71 y los indicadores de su diagnóstico. La consolidación emplea una copia SQLite consistente en el directorio privado S72. El manifiesto de restauración distingue la base, los Parquet heredados de S70 y añadidos en S71, los objetos originales por SHA-256, los ZIP y los metadatos de replay. Los originales y los Parquet conservan las rutas del manifiesto. Una copia de SQLite por sí sola cubre las tablas internas.

Los seis archivos de campaña tienen un manifiesto, objetivos, pistas de fuente, campos requeridos, instrucciones y denominador local. Los ZIP con objetivos admisibles son F, A y C. F envía referencias a ocho publicaciones oficiales que agrupan diez filas de programa. A y C usan el filtro corporativo del motor de gaps sobre evidencias municipales con condiciones explícitas. B, D y E tienen plantillas sin objetivos exportables y colas internas completas. D conserva expedientes y direcciones para revisión autorizada. E mantiene separados RC14, AD y expediente–NDP y conserva el literal de origen localmente. El resultado evita entregar identificadores o datos sin condiciones acreditadas.

Primero se recomienda F para completar fechas verificables del calendario, después A para el directorio de rehabilitación y C para proveedores. Entregar los demás expedientes solo cuando exista una proyección autorizada. Las campañas se prepararon localmente para entrega posterior.

El retorno separa los originales autorizados del JSONL por fuente y adaptador. El manifiesto de evidencia incluye la URL, el localizador, la fecha y las condiciones. La aprobación local del recurso declara `url`, `terms` y `adapter` bajo su SHA-256. El flujo normal es inspeccionar, planificar y revisar antes de importar sobre una copia. Las coincidencias débiles siguen en revisión y los canales profesionales solo enriquecen identidades corroboradas.

Reproducir campañas y manifiesto desde una S71 consolidada:

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session72_campaigns
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session72_backup
```

Los planes y resultados están en `reports/session_72/`. Los ZIP y las colas son artefactos privados.
