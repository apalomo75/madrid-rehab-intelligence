# S75D · Beta pública personal de Madrid Rehab Intelligence

## Estado y alcance

Código preparado para main en el repositorio personal apalomo75/madrid-rehab-intelligence, ya público. No hay un dominio externo verificado. El equipo corporativo es únicamente un posible navegador de prueba. No se utilizan cuentas, datos ni infraestructura de la empresa.

El remoto parte de 82741c1. Para conservar cambios locales anteriores se ha preparado el envío desde una copia limpia del remoto. El único webhook observado corresponde al visor Streamlit. Se mantienen sus archivos y sus dependencias. El push puede activar el webhook.

La selección incluye web/app, las configuraciones Next.js y Node 22, package.json y su lock, API y dependencias fijadas, Dockerfile y su exclusión por defecto, postal_keys, generadores S75–S75C, política de familias, pruebas S75–S75D, guion de demostración, esta guía y protecciones Git. El listado exacto se obtiene con `git show --name-status <commit>`. No incluye ficheros .env, catálogo, directorios de datos, ZIP, evidencias originales, credenciales, contactos privados, informes, auditorías internas ni cachés. El historial anterior ya público no se reescribe.

Se revisaron las rutas y contenidos de las revisiones previas y el índice nuevo, con patrones de secretos, claves privadas, credenciales en URLs, correos, teléfonos, identificadores y tipos de archivo. Los avisos históricos se concentran en pruebas y referencias de organismos. Ninguna coincidencia nueva. Es un análisis por reglas, sin garantía de detectar secretos arbitrarios. Los informes detallados quedan locales en reports/session_75d.

## Entrega del backend

Se ha elegido una imagen privada e inmutable para evitar que el servidor descargue una base en cada arranque en frío o dependa del portátil. El archivo public.sqlite de S75B pesa 100.466.688 bytes. Su huella aprobada es `419801b02f7d40cc8b185198c4ab20dd0a5fe8bd6dde245fa3d0046618cce495`. El contenedor contiene una copia y un manifiesto público reducido. El contexto Docker del repositorio api/Dockerfile por sí solo presupone un montaje. Para Render se debe construir **exclusivamente el contexto generado** que ya incorpora /catalogue. No usar la raíz del monorepo como contexto de publicación.

El manifiesto S75C privado y su lista cerrada de archivos permanecen en la estación autorizada. Para reproducir la entrega actual con un destino nuevo, tras comprobar el manifiesto por una vía independiente y con el entorno de transformación instalado, ejecutar desde la raíz local

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session75c_release \
  reports/session_75c 8a2d0a5243ac954d235798677aac3c7849167eed9e46792a2807796f5500a0c8 \
  data/deployment/session_75d_new
docker build --platform linux/amd64 -t mri-api:75d data/deployment/session_75d_new/backend
```

La imagen ya probada localmente se llama mri-api:75d. No subirla a un registro público. El SQLite sería extraíble aunque FastAPI no ofreciese ninguna descarga. Para subirla a GHCR usar un paquete nuevo privado, confirmar primero que el almacenamiento y la transferencia caben en la cuota sin gasto, habilitar únicamente permisos de publicación de paquetes para el operador y no compartir el token de escritura con Render. Desde una terminal personal con gestor de credenciales Docker y el token de escritura ya cargado en la variable de proceso GHCR_WRITE

```bash
printf '%s' "$GHCR_WRITE" | docker login ghcr.io -u apalomo75 --password-stdin
unset GHCR_WRITE
docker tag mri-api:75d ghcr.io/apalomo75/mri-api:75d
docker push ghcr.io/apalomo75/mri-api:75d
docker logout ghcr.io
```

Guardar el digest devuelto por el registro. Si no se puede garantizar privacidad o coste cero detener la operación. No pegar tokens en Git, mensajes o capturas.

## Activación en Render y Vercel

1. Reservar un nombre de proyecto Vercel en la cuenta personal y comprobar el dominio estable que asigna. Si se desconoce hasta crear el proyecto, crear primero el backend con un origen HTTPS reservado bajo .invalid y sustituirlo antes de validar la web. No abrir CORS con asterisco.
2. En Render crear un Web Service desde Existing Image. Seleccionar ghcr.io/apalomo75/mri-api@sha256 seguido de dos puntos y del digest real, con una credencial independiente de solo lectura de paquetes. Elegir Free, sin discos ni servicios auxiliares. No aceptar planes de pago. Mantener el CMD de la imagen. El proceso escucha en 0.0.0.0 y utiliza PORT del alojamiento. Configurar Health Check Path en /health.
3. Definir estas variables en Render sustituyendo el ejemplo por el origen real sin ruta ni barra final.

```dotenv
MRI_ENV=production
MRI_PUBLIC_DIR=/catalogue
MRI_PUBLIC_SHA256=419801b02f7d40cc8b185198c4ab20dd0a5fe8bd6dde245fa3d0046618cce495
MRI_ORIGINS=https://atlas.example.org
```

4. Copiar el origen HTTPS asignado por Render y comprobar /health. Debe devolver versión 75.2 y revisión 419801b02f7d40cc. En Vercel importar apalomo75/madrid-rehab-intelligence, rama main, framework Next.js, Root Directory web, Node 22.x, instalación npm ci, build npm run build y salida predeterminada. Desactivar inclusión de archivos ajenos a web. Establecer MRI_BETA=1 y NEXT_PUBLIC_API_URL con el origen real HTTPS de Render sin ruta ni barra final. Es público y se incorpora en compilación. No introducir tokens. Volver a compilar si cambia la URL. No autorizar automáticamente los dominios de preview.
5. Confirmar MRI_ORIGINS con la URL estable de producción de Vercel. Reiniciar el backend si ha cambiado. Verificar HTTPS gestionado y redirecciones en ambos proveedores. Al cambiar de dominio repetir el ajuste y validar DNS y certificados antes del cambio de tráfico. Limitar peticiones en el borde, comprobar retención de logs y evitar registrar consultas postales en intermediarios.

## Recursos y condiciones

El [plan Hobby de Vercel](https://vercel.com/legal/terms) se contempla para un portafolio personal sin explotación comercial. Revisar el plan antes de monetizar o prestar servicios a una organización. [Render Free](https://render.com/docs/free) ofrece 750 horas por espacio de trabajo y mes, compartidas, y suspende por inactividad a los 15 minutos. El arranque posterior puede demorar la primera consulta. El [cómputo gratuito](https://render.com/docs/compute-plans) tiene 0,1 CPU y 512 MB. La [transferencia de Hobby](https://render.com/docs/outbound-bandwidth) incluye 5 GB mensuales. Las teselas propias consumen transferencia. No asociar un medio de pago ni habilitar sobrecostes sin aprobación. Comprobar cuotas de la cuenta y disponibilidad real de [imágenes privadas en Render](https://render.com/docs/deploying-an-image) y del registro antes de publicar.

Conservar la atribución visible de [OpenStreetMap](https://operations.osmfoundation.org/policies/tiles/), Referer y caché del navegador. Evitar precargas y pruebas de carga sobre ese servicio. Informar de peticiones a terceros. Mantener Catastro INSPIRE como derivado independiente sin valor oficial y las atribuciones CC BY 4.0 de Ayuntamiento de Madrid y Comunidad de Madrid. La API ofrece únicamente geometrías y referencias de parcelas, direcciones autorizadas, agregación energética, municipios y metadatos de fuentes. No trasladar certificados individuales, datos de titulares o contactos.

## Verificación y reversión

Se verificaron npm ci, build de producción con origen HTTPS de prueba, ausencia de destinos de API locales en el JS resultante, TypeScript, Ruff, 16 pruebas focalizadas y Streamlit AppTest. SQLite devolvió integridad correcta y cero infracciones de claves foráneas. Docker se ejecutó como usuario 65534 sin volúmenes, en lectura, con 512 MiB y 0,1 CPU, PORT=10000. La comprobación HTTP local cubrió CORS, seis municipios, búsqueda, geometrías, fichas, filtros A–G, tesela propia y denegación de rutas privadas. La primera estadística de Madrid tardó unos 3,4 s y una tesela z15 unos 1,2 s. Son mediciones locales puntuales. El rendimiento en Internet está pendiente.

Para repetir en la entrega externa, con HTTPX instalado, sustituir ambos orígenes por los reales

```bash
.venv/bin/python tests/check_beta75d.py https://api.example.org https://atlas.example.org
```

Abrir después la web en otro navegador sin sesión del propietario. Verificar el candado HTTPS y las peticiones desde el dominio real. Seguir el [guion de demostración](sesion_75c_plan_demostracion.md), mover el mapa, comprobar la capa base y su atribución, cambiar entre los seis municipios y comprobar filtros y fichas. Registrar tiempos, fallos de consola y versión. Desde UCI repetir únicamente en un navegador permitido, sin desactivar controles ni instalar software. Si falla anotar hora, dominio y mensaje sin incluir información interna. Solo el usuario puede confirmar ese acceso.

Para una actualización compatible mantener el contrato de consulta. Validar primero la nueva proyección autorizada en local, aprobar de forma independiente su hash, actualizar las huellas fijadas en código y pruebas, generar manifiesto y paquete nuevos con S75C y usar una etiqueta y digest nuevos. Conservar la imagen, configuración y despliegue web anteriores. Cambiar juntos digest y MRI_PUBLIC_SHA256 tras validar el candidato. El mapa obtiene la revisión de /health, por lo que un cambio de datos compatible en el mismo origen solo requiere recargar la web. Para revertir restablecer la pareja anterior y verificar /health y ambas fichas. No se ha realizado un rollback remoto.
