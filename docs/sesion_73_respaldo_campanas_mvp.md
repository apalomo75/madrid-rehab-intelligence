# Sesión 73 · Respaldo transportable y primer MVP documental

## Respaldo

El generador toma el manifiesto verificado de S72. Incluye la copia SQLite como `data/private/session_71/master_session71.sqlite`, los catálogos Parquet de S70 y S71, el almacén por hash, los ZIP y los metadatos de reproducción. El ZIP conservado que procedía de Windows queda bajo `originals/`. Los volúmenes forman un único flujo tar comprimido. Se deben transportar todos, junto con el manifiesto, el listado de SHA-256 y las instrucciones. Los permisos del directorio y de los archivos extraídos son privados. El paquete contiene datos de uso interno.

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session73_restore --verify
```

La verificación lee los miembros sucesivamente, comprueba los SHA-256 de los volúmenes y de los contenidos, y evita escribir una segunda copia completa.

## Proyecciones BOTDOT

Se reutiliza la evidencia corporativa municipal documentada con CC BY 4.0 en S66. La selección exige identidad corporativa válida, fuente pública conocida y ausencia de conflicto de identidad. Las entidades reservadas en campañas previas se excluyen. La exportación solo incluye nombre corporativo respaldado, identificador estable, municipio literal autorizado, enlace público y campos que se deben investigar. La instrucción de geolocalización exige distinguir sede de zona de servicio o actuación.

Se obtuvieron seis objetivos adicionales de sede corporativa. Las tres campañas por categoría quedaron como plantillas vacías bajo esos criterios. Los paquetes están en el directorio privado de S73 y se prepararon para entrega posterior.

## Web privada

```bash
MADRID_REHAB_S71=1 MADRID_REHAB_OFFLINE=1 PYTHONPATH=src \
  .venv/bin/python -m streamlit run src/madrid_rehab/app.py --server.address 127.0.0.1
```

En la navegación, abrir **Archivo documental S71**. El contrato de lectura abre SQLite en modo de solo lectura y limita las consultas a las tablas y capas seleccionadas. La ruta desaparece bajo `MADRID_REHAB_PUBLIC=1`. El indicador de activación es una configuración local, y el servicio debe permanecer en loopback o detrás de autenticación autorizada.

- **Calidad y cobertura** muestra los conjuntos y filas de capa por familia y estado, la cobertura de cierre S71 y los puentes cotejados.
- **Portales** permite buscar por ámbito municipal, identificador exacto o fragmento de dirección, recorrer páginas de 500 puntos y abrir la evidencia documental por identificador. Las referencias RC14 declaradas conservan su fuente.
- **Energía y parcela** aplica filtros de igualdad simultáneos de INE y RC14 a las capas energéticas y de parque. Muestra hasta cinco filas por capa con alcance, fuente y localizador.
- **Edificios** utiliza directamente el explorador catastral existente y sus identidades BU validadas. Las referencias RC14 o NDP de S71 conservan su propio ámbito.

El directorio y el observatorio de subvenciones podrán usar adaptadores separados con proyecciones de lectura, controles de ámbito y reglas de publicación por fuente. Las pruebas AppTest comprueban navegación, controles de acceso a la ruta y resultados. La validación interactiva en navegador de los mapas se conserva como tarea separada.
