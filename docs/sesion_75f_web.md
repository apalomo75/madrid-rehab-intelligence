# Madrid Rehab Intelligence · Publicación web

El mapa admite entrada directa. El correo opcional solo pasa una validación de formato del navegador. La sección privada presenta funciones en desarrollo y permite solicitar acceso por correo. No incluye cuentas ni sesiones privadas.

## Compilación

En web/ con Node 22 ejecutar npm ci, npm run check y npm run build. Vercel usa web como raíz y el origen HTTPS de la API en NEXT_PUBLIC_API_URL. La bienvenida está activada en Vercel. Para probarla localmente, compilar con NEXT_PUBLIC_EMAIL_ENTRY=1. NEXT_PUBLIC_CONTACT_EMAIL se contrasta con el buzón aprobado en next.config.mjs. Si difieren, confirmar el nuevo destino antes de actualizar la configuración. NEXT_PUBLIC_GITHUB_URL permite sustituir el enlace al repositorio y NEXT_PUBLIC_LINKEDIN_URL activa el perfil opcional. Estas variables son públicas y se aplican al compilar.

El panorama de Cobertura consulta /stats por municipio bajo demanda. Cada barra usa las parcelas incluidas en ese municipio como denominador. No representa eficiencia media, viviendas ni edificios únicos. La cola limita a cuatro las peticiones de imágenes parcelarias en la pestaña. Las imágenes de calles de OpenStreetMap se gestionan por separado.

## Pruebas desde la raíz

Con Chromium de Playwright instalado, indicar su directorio mediante PLAYWRIGHT_BROWSERS_PATH cuando corresponda. Usar una ruta de salida nueva.

```bash
node --experimental-strip-types --test tests/session75e.mjs
.venv/bin/python tests/browser_session75f.py reports/session_75f/produccion_nueva
```

La prueba anterior usa la web y API publicadas. Para el ensayo aislado utilizar dos servidores locales con el catálogo público existente. En web/ compilar con NEXT_PUBLIC_API_URL=https://madrid-rehab-api.onrender.com NEXT_PUBLIC_EMAIL_ENTRY=1 npm run build y ejecutar npm start -- --hostname 127.0.0.1 --port 3037. En la raíz arrancar la API con PORT=8036 MRI_ORIGINS=https://madrid-rehab-intelligence.vercel.app PYTHONPATH=src .venv/bin/python -B -m api.serve. Añadir --local al ensayo de navegador para sustituir los dos orígenes por esos servidores. Ejecutar .venv/bin/python tests/browser_recovery75f.py para simular una respuesta temporal de inicio y tres rechazos de una tesela. Ambas pruebas locales usan el fondo de calles habitual.

Para revertir la publicación, restaurar la versión anterior del frontend en Vercel. Este cambio no requiere sustituir la imagen de Render.
