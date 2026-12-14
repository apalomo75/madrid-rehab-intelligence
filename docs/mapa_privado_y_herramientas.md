# Navegación y hoja de ruta del área privada

## Aplicado en la web pública

La portada abre el mapa sin identificación. Se han retirado el formulario, la opción de compilación de entrada por correo y los estilos asociados. El mapa mantiene Alcalá de Henares, Alcorcón, Getafe, Leganés, Madrid y Móstoles. La dirección postal se busca en Madrid capital. Se mantienen los filtros de energía, las fichas, las fuentes y la comparación municipal.

«Área privada» y «Privada» abren la misma presentación de «Herramientas de análisis avanzado». El enlace de contacto aparece una sola vez, antes de la lista. Pulsar una herramienta explica su finalidad y su restricción. No hay cuentas activas, consultas privadas ni datos del maestro en esta interfaz.

## Orden común

[tools.json](../web/app/tools.json) contiene solo identificadores de navegación, títulos y descripciones públicos. La futura aplicación privada reutilizará este orden y aplicará permisos en el servidor. El identificador de menú nunca concede acceso.

1. Mapa avanzado de rehabilitación
2. Oportunidades de rehabilitación
3. Obras e inspecciones
4. Ayudas y subvenciones
5. Empresas y profesionales
6. Observatorio inmobiliario y energético
7. Relaciones entre inmuebles y entidades
8. El proyecto en cifras
9. Fuentes y calidad de los datos

## Trabajo pendiente, por etapas

### 1. Acceso individual y separación del alojamiento

Preparar invitaciones para cuatro usuarios, correo y contraseña individuales, propietario y lectores, revocación y cierre de sesión. El servidor privado comprobará identidad, sesión vigente y autorización por operación, fuente, campo y registro en cada petición, incluidas teselas, estadísticas, documentos y descargas. Comprobar denegación anónima, caducidad, revocación y aislamiento antes de incorporar datos reales.

Mantener el maestro S74 y sus dependencias de solo lectura fuera de Vercel y del contenedor público de Render. Validar alojamiento privado cifrado, permisos mínimos, copias independientes y restauración. Sincronizar solo proyecciones aprobadas tras probar las consultas. Las fuentes pendientes de permiso permanecen locales.

### 2. Selección de cualquier municipio

Reutilizar Leaflet y el motor de consultas espaciales con un servicio privado separado. El selector procederá del catálogo territorial validado de 179 municipios de la Comunidad de Madrid, independiente de los seis del mapa público. Orden alfabético español. Buscar por cualquier parte del nombre, ignorando mayúsculas y tildes y manteniendo el nombre oficial al mostrarlo. Conservar la ñ como letra propia. La selección usa el identificador oficial, nunca un nombre aproximado.

Todos los municipios serán seleccionables. Centrar y dibujar el límite únicamente cuando exista geometría autorizada. En su ausencia, mantener el municipio seleccionado y explicar «Límite municipal no disponible». Consultar por separado cobertura de parcelas, edificios, portales, accesos y documentos. Mostrar «Aún no tenemos parcelas para esta zona» o «No hay documentos disponibles para esta consulta» según corresponda. Si solo existen documentos, permitir consultarlos sin exigir una parcela. Diferenciar datos ausentes, filtros sin resultados y fallo temporal. No revelar contenidos no autorizados.

### 3. Mapa, capas y fichas

Empezar con una zona autorizada y ampliar por cobertura comprobada. Cargar solo capas activas dentro de la ventana visible. Usar resúmenes a escala regional, teselas por nivel de zoom, consultas espaciales y listas paginadas al acercarse. Cancelar peticiones obsoletas, conservar el límite compartido inicial de cuatro descargas de la capa parcelaria y medir latencia y memoria con cuatro sesiones antes de ampliar. No compartir cachés de resultados privados entre usuarios.

Permitir combinar filtros de obras, inspecciones, ayudas, energía, fecha y demás datos disponibles. Separar parcela, edificio, portal y acceso en la ficha. Cada relación mostrará qué la respalda, la fecha y la fuente cuando proceda. Mostrar primero las confirmadas y ofrecer «Pendiente de comprobar» como opción independiente. Una ubicación próxima no acredita identidad. Una obligación de inspección no prueba su resultado. Una ayuda concedida no acredita pago ni obra.

### 4. Consultas de los 49 conjuntos y herramientas

La matriz privada asigna cada conjunto a una herramienta principal. «El proyecto en cifras» resume los conjuntos autorizados de forma transversal. «Fuentes y calidad de los datos» permitirá localizar cualquier conjunto, incluso evidencias sin geometría, sin fecha o sin relación confirmada. Mantener versiones, originales, referencias incompletas, coincidencias candidatas y decisiones de revisión. No sumar versiones como inmuebles o empresas únicas. El mapa utilizará estas consultas y las proyecciones autorizadas de S74, sin depender de la selección pública S75B.

Antes de habilitar una herramienta, comprobar preguntas reales, trazabilidad hasta el documento permitido y casos sin cobertura. Probar los 179 nombres y búsquedas como «alcala» y «LEGANES», una zona con solo límites, otra con documentos sin parcelas y otra con varias relaciones posibles. Validar la navegación en móvil y escritorio. Ninguna de estas etapas implica que ya exista cobertura parcelaria regional.
