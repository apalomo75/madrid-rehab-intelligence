# Procedencia y reutilización PRTR

Estado: **licencia específica no verificada; datos locales, sin redistribución autorizada inferida**.

La descarga aportada procede de `https://visorrehabilitaprtrmadrid.coam.org/api/main.cgi?method=resum&pr=all`, bajo dominio `coam.org`. Es el visor de rehabilitación PRTR de la Comunidad de Madrid indicado en la entrega. El dominio permite identificar el alojamiento vinculado a COAM; no acredita por sí solo quién es titular jurídico del dataset, responsable formal del visor o licenciante. Estas identidades y posibles acuerdos con Comunidad de Madrid deben contrastarse en aviso legal y metadatos antes de publicar.

La fecha de actualización 20/07/2026 proviene del metadato del visor descrito por la entrega; no figura en el GeoJSON. La descarga declarada es 24/10/2026. Fecha de publicación y periodicidad desconocidas. No se interpreta mtime ni año de expediente como fecha administrativa.

El navegador de investigación obtuvo HTTP 403 al abrir la raíz del visor; las peticiones locales fallaron por DNS. No se han podido verificar condiciones de acceso, reutilización, atribución, restricciones ni una licencia explícita. La API pública, HTTP 200 anterior o CORS no conceden derechos de redistribución. No se hicieron descargas masivas ni consultas individuales. Evidencia de red en `reports/session_11/network_audit.json`.

Atribución de procedencia local: «Visor rehabilitación PRTR Comunidad de Madrid, dominio COAM; API resum/all; actualización indicada 20/07/2026; captura aportada 24/10/2026». No es una declaración de cumplimiento de requisitos de licencia aún desconocidos. Para resolver la incertidumbre deben conservarse aviso legal, condiciones de reutilización y metadatos oficiales, o autorización del titular.

Los 28 campos originales no incluyen columnas nominales de beneficiarios, NIF, correos ni teléfonos. Sí contienen dirección, referencias catastrales, expediente y atributos territoriales que pueden permitir inferencias sobre viviendas o personas al cruzarlos con otras fuentes. No se garantiza anonimato. `rnt_uc` y distribuciones censales son contexto agregado, nunca ingresos individuales. Se mantienen en `raw_json` local para trazabilidad, fuera de la proyección de Streamlit y CSV.

Los datos originales, Parquet y relaciones completas están bajo `data/` ignorado por Git. No se han publicado ni agregado a Git. La exportación del visor es local y usa una lista de campos permitidos con neutralización de fórmulas CSV. No exporta direcciones, RC originales completas, `raw_json`, ni variables de renta. `MADRID_REHAB_PUBLIC=1` desactiva PRTR en vistas, fichas y descargas; este control preventivo no autoriza el despliegue del resto de fuentes. La aplicación debe seguir ejecutándose localmente hasta resolver derechos. Las pruebas y el análisis offline no dependen de la licencia de redistribución.

Las definiciones de programas se contrastaron en el [RD 853/2021 del BOE](https://boe.es/buscar/act.php?id=BOE-A-2021-16233). Este texto normativo no concede licencia sobre la descarga del visor. Concesión, pago y ejecución permanecen separados.

## Revisión específica para publicación · 17/11/2026

**Resultado: autorización no acreditada; candidato local preparado, sin distribución.**

La [página oficial PRTR](https://www.comunidad.madrid/vivienda/ayudas-actuaciones-rehabilitacion-energetica-edificios-residenciales-viviendas-prtr), sección «Visor de concesiones», enlaza al visor COAM concreto, describe programas 1/3/4/5 y fecha de actualización 20/07/2026. Esto acredita la vinculación institucional de la fuente, no una licencia de su API.

El [visor](https://visorrehabilitaprtrmadrid.coam.org/) devuelve 403 en la consulta web de esta revisión. No se accedió al endpoint de registros ni se repitió la descarga. No se ha podido comprobar un aviso específico del GeoJSON.

Las [condiciones del portal de datos abiertos](https://www.comunidad.madrid/datos-abiertos/reutiliza-datos-abiertos-comunidad-madrid), apartados «Condiciones de uso» y «Licencia aplicable», delimitan su servicio y remiten a la licencia indicada en cada conjunto; describen CC BY 4.0 como regla general y prevén condiciones específicas. No se ha localizado una ficha/licencia que identifique el recurso API `resum/all` como conjunto cubierto. No se extrapola esa regla general al visor externo.

La Oficina de Rehabilitación describe el visor como colaboración COAM–Comunidad de Madrid. Su [aviso legal](https://oficinarehabilitacion.coam.org/aviso-legal/) identifica COAM como responsable de **ese sitio** y exige autorización escrita para usos de sus contenidos. El aviso pertenece a `oficinarehabilitacion.coam.org`, no demuestra por sí solo la titularidad ni las condiciones del dataset del otro subdominio. No se presenta como prohibición específica del GeoJSON ni como autorización.

**Titular/licenciante del dataset: pendiente de confirmación expresa.** Las entidades identificadas son Comunidad de Madrid, fuente administrativa y promotora del enlace oficial, y COAM, colaborador y alojamiento del visor. No es posible atribuir derechos exclusivos a una de ellas con estas pruebas.

Canal concreto: [Oficina de Rehabilitación COAM](https://oficinarehabilitacion.coam.org/contacto/), `oficinaderehabilitacion@coam.org`, teléfono 91 595 15 64; para cuestiones de derechos, `secretariageneral@coam.org`, publicado en el aviso legal. Pedir identificación del órgano competente de la Comunidad y traslado si COAM no es licenciante. Para una petición administrativa formal, usar el registro electrónico de la Comunidad de Madrid dirigida al órgano de vivienda competente en PRTR, con identificación de la API y solicitud de remisión al titular; no se ha enviado ninguna solicitud.

Falta una licencia específica o respuesta escrita del titular competente que cubra reutilización pública independiente de registros derivados, expediente, programa, importe, estado, dirección, localización y relación catastral, con condiciones de atribución y eventuales exclusiones. Texto preparado en [solicitud](solicitud_reutilizacion_prtr.md). No se presupone que los datos carezcan de licencia; no está acreditada su aplicación a este recurso.

Preparación técnica, activación condicionada y validación: [sesión 32](sesion_32_prtr_publico.md).

## Actualización posterior · autorización comunicada por el propietario

El propietario confirma que dispone de la autorización de reutilización PRTR y ordena completar la integración pública, sin exigir adjuntarla al repositorio. Se registra esa comunicación como fundamento de activación de `madrid_rehab_v1_03`, con `status=owner_confirmed`, `basis=project_owner_communication` y `documentary_verified=false`. No se ha verificado documentalmente la autorización ni realizado nueva investigación jurídica. El estado pendiente descrito arriba se conserva como evidencia histórica de S32 y no bloquea esta release. No se incluyen documentos personales ni se afirma una licencia concreta o un titular verificado. Ver [entrega S33](sesion_33_prtr_produccion.md).
