# S75G · Acceso individual y espacio privado

## Estado

Código preparado para pruebas de integración. El acceso sigue desactivado. No se han creado proyectos, cuentas, buzones ni contraseñas. No se ha ejecutado el SQL en Supabase. Los ensayos locales sustituyen únicamente las respuestas HTTP del proveedor por datos de prueba. Los formularios privados no se sirven desde la web de Vercel.

Se conserva el atlas Next.js y el FastAPI de Render. Un segundo servicio FastAPI sirve páginas HTML privadas en el servidor y se comunica con Supabase Auth y PostgREST mediante HTTPS. Para cuatro personas evita otro servidor Next y evita enviar tokens al JavaScript del navegador. Se comparte únicamente el [orden público de herramientas](../web/app/tools.json). Mantener web como raíz de Vercel, sin acceso a carpetas superiores. No incluir private_service en el contexto Docker de la API pública.

## Configuración manual del piloto

1. Usar un proyecto Supabase independiente bajo control del propietario. Preferir región europea y comprobar condiciones y cuota. No cambiar de plan sin aprobación. Mantener el proyecto sin datos de S74. En Authentication → Sign In / Providers, habilitar correo y contraseña. Desactivar «Allow new users to sign up», acceso anónimo y proveedores innecesarios. Mantener confirmación de correo. Configurar contraseña mínima de 12 caracteres, caducidad de códigos de correo de 10 minutos y límites de envío e intentos. Revisar la [configuración de altas](https://supabase.com/docs/guides/auth/general-configuration) y los [límites del proveedor](https://supabase.com/docs/guides/auth/rate-limits).
2. En SQL Editor ejecutar una sola vez [private_service/access.sql](../private_service/access.sql) con el propietario del proyecto. Mantener el esquema mri fuera de la lista de esquemas expuestos de Data API. La API de datos debe estar activa para public.mri_access. El rol authenticated solo necesita ejecutar esa función. No habilitar lecturas directas de las tablas mri o auth. No instalar en un proyecto compartido con datos ajenos.
3. En Authentication → URL Configuration introducir el origen HTTPS privado exacto en Site URL. No autorizar orígenes comodín. En las [plantillas de correo](https://supabase.com/docs/guides/auth/auth-email-templates) de invitación y restablecimiento sustituir el enlace predeterminado por el código de un solo uso y un enlace fijo sin parámetros. Usar respectivamente los fragmentos siguientes, con Site URL sin barra final.

```html
<p>Código de invitación personal: {{ .Token }}</p>
<a href="{{ .SiteURL }}/activar">Aceptar invitación</a>
```

```html
<p>Código para cambiar la contraseña: {{ .Token }}</p>
<a href="{{ .SiteURL }}/restablecer">Cambiar contraseña</a>
```

4. Probar primero el correo del propietario. El [servicio de correo predeterminado](https://supabase.com/docs/guides/auth/auth-smtp) está limitado a destinatarios del equipo del proyecto. Para lectores externos configurar un SMTP autorizado en Authentication → SMTP Settings y comprobar la entrega. No convertir a los lectores en administradores del proyecto para eludir este límite.
5. En Project Settings → API Keys copiar únicamente la [clave publicable](https://supabase.com/docs/guides/api/api-keys) que comienza por sb_publishable_ y obtener la URL oficial del proyecto desde Connect. No usar service_role, claves secretas, contraseñas de base de datos ni variables NEXT_PUBLIC. Configurar las variables en el servicio privado, nunca en Vercel, el Render público o archivos versionados.
6. Ejecutar en un equipo aislado de prueba con un solo proceso. Para la primera prueba local usar un certificado de confianza para el nombre utilizado. El origen debe incluir el puerto si no es 443 y no debe terminar en barra. Configurar la ruta del certificado y de la clave TLS fuera del repositorio. Estos marcadores deben sustituirse antes de arrancar.

```bash
python3.13 -m venv /tmp/mri-private-venv
/tmp/mri-private-venv/bin/python -m pip install -r private_service/requirements.lock
export MRI_PRIVATE_ENABLED=1
export MRI_AUTH_URL='https://<referencia>.supabase.co'
export MRI_AUTH_KEY='<clave-publicable>'
export MRI_PRIVATE_ORIGIN='https://localhost:8443'
/tmp/mri-private-venv/bin/python -m uvicorn private_service.main:create_app --factory \
  --host 127.0.0.1 --port 8443 --workers 1 --no-access-log --no-proxy-headers \
  --ssl-certfile /ruta/al/certificado.pem --ssl-keyfile /ruta/a/la/clave.pem
```

Sin la activación explícita, con configuración incompleta o con MADRID_REHAB_PUBLIC=1, el proceso no arranca. Mantener MRI_PRIVATE_PROJECTIONS sin definir. No hay interruptor de autenticación simulada. La prueba local requiere conexión al proveedor y los enlaces de localhost solo funcionan desde el equipo del piloto. Para el acceso posterior por Internet usar dominio independiente con TLS, aceptar únicamente el host configurado, limitar tamaño y frecuencia en el frontal y confiar las cabeceras reenviadas solo al proxy propio. Evitar registros de cuerpos, tokens, cookies y correos. No abrir el servicio a terceros hasta cerrar la validación.

## Cuatro altas sin contraseñas compartidas

En Authentication → Users → Invite user enviar una invitación individual al propietario. Obtener el UUID real del usuario creado. Desde SQL Editor reservar el puesto 1. Repetir para los tres lectores cambiando el número a 2, 3 y 4 y usando el UUID correspondiente. Cada puesto admite una cuenta y cada cuenta un solo puesto. El correo público de contacto no concede acceso.

```sql
insert into mri.members (slot, user_id)
values (1, '<UUID del propietario>'::uuid);
```

Cada destinatario abre /activar, escribe su correo, el código de la invitación y su propia contraseña. Después entra en /acceso con correo y contraseña. Si inició sesión antes de asignar el puesto debe volver a entrar. En caso de olvido se usa /recuperar y después /restablecer. Los códigos nunca se añaden a la URL. Un código válido permite fijar contraseña, sin abrir la aplicación. Tras el cambio se solicita el cierre global en Supabase. Si falla la entrega o caduca el código, revisar los registros del proveedor y solicitar uno nuevo. No enviar contraseñas por correo.

El propietario gestiona permisos desde el proyecto Supabase, fuera de la aplicación. El puesto 1 tiene la consulta adicional de estado /api/owner. Ni siquiera el propietario recibe acceso automático a proyecciones. Los cambios se hacen por UUID y deben comprobarse en el siguiente acceso.

```sql
-- Revocar la cuenta en el servicio.
update mri.members set enabled = false where user_id = '<UUID>'::uuid;
-- Rehabilitar solo si se aprueba. Requiere iniciar sesión de nuevo.
update mri.members set enabled = true where user_id = '<UUID>'::uuid;
-- Solo tras revisar cada proyección y su autorización para ese usuario.
update mri.members set municipalities = true where user_id = '<UUID>'::uuid;
update mri.members set figures = true where user_id = '<UUID>'::uuid;
```

No ejecutar revocación y rehabilitación juntas. Para una baja definitiva mantener la revocación y cerrar las sesiones de la identidad en Supabase. Al reasignar una plaza comprobar la identidad nueva y retirar los permisos anteriores. El disparador de cambios invalida sesiones anteriores incluso si se vuelve a habilitar el mismo puesto. Los controles se aplican al solicitar una nueva respuesta. No borran información ya vista o copiada por el usuario.

## Contrato de seguridad y aceptación

- /acceso, /activar, /recuperar y /restablecer son las únicas páginas de entrada. /salir es POST, elimina primero la sesión local y solicita el cierre remoto. Los formularios requieren el origen HTTPS exacto. Los intentos se limitan por IP y por correo y operación. Aplicar también los controles del proveedor, pues la API de identidad puede recibir tráfico al margen del servicio.
- Una cookie opaca __Host-mri, sin dominio compartido, HttpOnly, Secure y SameSite=Strict, referencia la sesión en memoria. Duración máxima de 30 minutos, limitada también por la expiración del token. Sin renovación automática. Una nueva entrada sustituye la anterior en ese proceso. Reiniciar cierra las sesiones de la aplicación. Mantener una sola instancia y un solo trabajador hasta disponer de almacén compartido. Un fallo de salida del proveedor no restablece una sesión local eliminada.
- /area, /municipios, /api/session y /api/owner tienen política explícita. El resto se deniega por defecto. El servidor entrega a PostgREST el token del proveedor, nunca uno suministrado por el navegador. La base comprueba sujeto, [sesión activa](https://supabase.com/docs/guides/auth/sessions), correo confirmado, autenticación por contraseña, expiración, bloqueo, habilitación y fecha del permiso. El rol y los permisos solo proceden de la tabla privada. La [función de acceso](https://supabase.com/docs/guides/database/functions) fija un esquema de búsqueda vacío y solo devuelve el permiso propio. Fallos de red o datos inválidos impiden la consulta.
- Sin sesión se vuelve al formulario o se recibe 401 en API. Permiso insuficiente devuelve 403. Cada ampliación de permisos requiere una nueva entrada. En las pruebas de aceptación deben verificarse propietario y lector reales, invitación, código caducado o reutilizado, recuperación, rotación, cierre, cambio de rol, caducidad, revocación y denegación directa. Comprobar que la función no es ejecutable por anon y que un usuario autenticado sin plaza no obtiene permiso. Exigir segundo factor al propietario antes de alojar información privada. El flujo de segundo factor todavía no está implementado.

## Selector, cifras y datos futuros

El servicio solo lee archivos opcionales de una carpeta privada absoluta indicada por MRI_PRIVATE_PROJECTIONS. No montar el maestro ni la carpeta de informes. Usar una ruta de solo lectura fuera de cualquier servidor de archivos. Solo se admiten las dos proyecciones siguientes, revisadas y autorizadas para todos los usuarios que reciban el permiso correspondiente. Un cambio de archivos requiere reinicio.

- municipalities.json contiene una lista de 179 objetos con code y name. La validación exige códigos municipales de Madrid distintos y nombres no vacíos. El origen previsto es el inventario territorial validado. La prueba toma exclusivamente las columnas de nombre y código en un directorio temporal local. La licencia para alojar esa fuente sigue pendiente. La selección por nombre mantiene la ñ y admite tildes y mayúsculas. Mostrar un municipio no acredita datos de parcelas. El mapa ampliado reutilizará Leaflet, la cola de teselas y consultas por ventana con un proveedor privado de geometrías. Hoy no se sirven geometrías privadas.
- figures.json es un objeto de indicadores permitidos por private_service/catalog.py. Cada valor contiene count, date en formato ISO, area y basis con la explicación de su composición en lenguaje sencillo. Una cifra ausente se marca sin revisar. Las cantidades de fichas o referencias no representan personas, edificios ni ayudas únicas. No montar el HTML, el CSV ni las fuentes de la revisión local. El futuro adaptador verificará los agregados contra consultas autorizadas antes de exportar una proyección. No hay conexión directa con S74.

Mantener las nueve herramientas en el orden de S75F. Los 49 conjuntos tienen ocho destinos principales y un resumen transversal en El proyecto en cifras. Por ahora se pueden verificar localmente los contratos, el selector, el contenido permitido de los agregados, la matriz y consultas acotadas por localizador sobre fuentes autorizadas. Para la consulta universal conservar SQLite y Parquet en lectura, versión, procedencia, unidad, estados, candidatos y valores incompletos. Filtrar por permisos antes de buscar, contar, paginar o descargar. Deshabilitar exportaciones salvo permiso específico. El siguiente paso es una prueba con Supabase real sin proyecciones. Después, probar una proyección aprobada por vez. Antes de contratar almacenamiento, medir la concurrencia de cuatro lectores, memoria, cifrado, restauración y coste de los respaldos independientes.

## Pruebas focalizadas

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p test_session75g.py -v
.venv/bin/ruff check private_service tests/test_session75g.py
cd web && npm run check && npm run build
```

La prueba de los nombres se omite si falta el inventario local. Los ensayos de FastAPI utilizan httpx.MockTransport exclusivamente en tests. No validan el SQL, el correo ni la autenticación real del proyecto.
