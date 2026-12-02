# Sesión 50 — Auditoría de acceso a fuentes pendientes

**Comprobación:** 2026-12-01. **Alcance:** revisión de páginas y documentación pública para priorizar acceso legítimo a directorios, registros y anexos. No se crearon cuentas, no se realizaron compras ni contactos, no se consultaron APIs de datos ni se intentó superar controles. El registro estructurado completo está en [`source_access_register.json`](../reports/session_50/source_access_register.json).

## Resultado ejecutivo

No se encontró evidencia pública suficiente de un censo provincial abierto, completo y reutilizable de administradores de fincas. Los recuentos que publican los directorios privados son reclamaciones del proveedor y pueden mezclar personas, despachos y oficinas. Una página o endpoint accesible no concede por sí solo derechos de extracción, almacenamiento o reutilización.

La mayor oportunidad de aumentar cobertura con una fuente específicamente dedicada a administradores depende de obtener permiso/exportación de **CAFMadrid** o **PresidenteDeLaComunidad**. Para enriquecer identidades empresariales, **OpenMercantil** ofrece la vía estructurada mejor documentada, aunque sus 200 peticiones gratuitas diarias no permiten enumerar su catálogo y cada dato hereda condiciones de su fuente. **Brekiadata** puede aportar contactos en Excel, pero requiere compra y no quedó acreditado que sus términos permitan el almacenamiento y deduplicación privada previstos.

## Fuentes de mayor prioridad

| Fuente | Evidencia y disponibilidad | Restricción o incertidumbre | Próximo paso manual |
|---|---|---|---|
| [CAFMadrid: buscador](https://cafmadrid.es/su-administrador-esta-colegiado/) | Búsqueda por nombre, número de colegiado, CP, municipio y provincia. FAQ anuncia resultados por provincia. | No se documentó exportación/API. El aviso legal prohíbe copias y extracciones sustanciales sin autorización; los datos personales del directorio tienen límites de uso comercial. | Solicitar autorización expresa, exportación, modelo profesional–despacho y derechos de retención/uso interno. |
| [PresidenteDeLaComunidad](https://www.presidentedelacomunidad.es/administradores-fincas/madrid) | El operador declara 3.432 entradas en 98 municipios y 2.656 con colegiación verificada; perfiles y páginas municipales en HTML. Recuentos no verificados y no equivalen a empresas únicas. | El [aviso legal](https://www.presidentedelacomunidad.es/legal/aviso-legal) reserva derechos; no se encontró API/exportación autorizada. | Pedir fichero licenciado, definición de entidad, metodología, frecuencia, uso privado y condiciones de datos derivados. |
| [OpenMercantil](https://openmercantil.es/descargas) | Documenta muestras CSV/JSON y una API con OpenAPI; el proveedor anuncia 292.395 sociedades a 30-11-2026. | El volumen es una afirmación del proveedor. El límite gratuito documentado es 60/minuto y 200/día; no hay volcado completo anónimo confirmado. No existe licencia uniforme para datos upstream. | Revisar muestra y fuentes/licencias campo por campo antes de un piloto pequeño. |
| [Brekiadata Madrid](https://www.brekiadata.com/actividad/administradores-de-fincas/madrid/) | Anuncia Excel, campos de dirección, teléfono, email, web y geodatos. | La página madrileña muestra 1.037 entidades (actualización indicada 31-07-2026), pero la nacional muestra 1.050 (29-10-2026). Son cifras promocionales no verificadas. Precio mostrado: 12,31 € IVA incluido; las [condiciones de compra](https://www.brekiadata.com/condiciones-compra/) fijan pedido mínimo de 24,20 € salvo compra reciente. No acreditado el derecho de almacenamiento/deduplicación interno. | Pedir muestra representativa y licencia escrita para análisis, retención, deduplicación, contactos y actualizaciones; no comprar hasta resolverlo. |
| [Censo de Locales de Madrid](https://datos.madrid.es/dataset/200085-0-censo-locales) | Fuente oficial estructurada CSV/JSON/XML; actualización diaria; CC BY 4.0 según el portal. Ya fue capturada en S49. | Solo municipio de Madrid. Un local/actividad no acredita empresa, colegiación, servicio ni gestión de comunidades. | Reutilizar la captura existente y verificar candidatos individualmente. |
| [Directorio de empresas de Alcobendas](https://datos.gob.es/es/catalogo/l01280066-directorio-de-empresas) | Catálogo público enumera CSV, JSON, JSON-LD, XLSX y RDF/XML; licencia catalogada CC BY ODC-By. | Cobertura solo Alcobendas; campos y número de registros no comprobados en esta auditoría. | Inspeccionar primero metadatos/aviso del editor y luego una descarga acotada; no generalizar a la Comunidad. |
| [Registradores Open Data](https://opendata.registradores.org/directorio) | RMC enlaza al portal. Publicación institucional describe campos básicos de sociedades. | El acceso al portal fue rechazado durante la revisión; no se intentó eludir el bloqueo. El acuerdo API de BOE consultado es específico de un servicio público y no demuestra acceso API general. | Una persona debe revisar el portal y sus condiciones por la vía ordinaria; si no, pedir acceso y términos al Registro. |

## Otras fuentes evaluadas

- **IEStat, operación 268 y directorio de unidades empresariales:** metadatos sobre actividad empresarial regional, pero algunas vistas exigen inicio de sesión. No se verificó microdato, exportación ni licencia. Pedir al Instituto si existe tabla abierta, fichero de establecimientos o extracto autorizado.
- **INE DIRCE:** útil como denominador estadístico agregado, no ofrece nombres ni contactos empresariales.
- **EmpresasCIF:** la página de comunidades no acreditó una descarga masiva, API ni licencia de reutilización. Pedir cobertura, muestra y términos; no escalar mediante scraping.
- **BasesDeDatosDeEmpresas.es:** el proveedor declara una compilación de fuentes con licencias distintas y ofrece productos comerciales. La revisión S49 de una muestra de diez filas no encontró registros de Madrid y la categoría inmobiliaria mezclaba actividades; exigir procedencia por fila y derechos explícitos.
- **REA:** consulta para verificar una empresa conocida, no se encontró una exportación de descubrimiento. Acreditación constructiva no implica especialidad residencial.
- **RERA Madrid:** listado PDF oficial 2025 con empresa, CIF, domicilio, CP, municipio y teléfono; 26 páginas. Es una fuente de nicho (amianto), no un censo de rehabilitadores, y la edición puede no reflejar estado actual.
- **REMP:** buscador autonómico de empresas autorizadas y actividades. No se encontró exportación/API; usar solo para contrastar actividades reguladas concretas.
- **Contratación pública de la Comunidad:** feeds XML/ATOM abiertos para adjudicaciones y expedientes. Permite evidencia de obras públicas concretas, pero no censo de contratistas residenciales; adjudicar no prueba ejecución.

## Comunidades y subvenciones

- **Ayudas de accesibilidad 2025 de la Comunidad de Madrid:** el anexo oficial de cuatro páginas expone expediente, solicitud, dirección, CP, localidad, puntuación, fecha documental e importe. No presenta NIF ni nombre de comunidad. Útil para acreditar un expediente e intentar vínculo documental por dirección; no genera un censo de comunidades.
- **Plan Rehabilita 2025 (BOAM 10181, 31-07-2026):** el Ayuntamiento publica una relación de concesiones/beneficiarios e importes. El aviso explica que solo se difunde un resumen por posible afectación de derechos e intereses y remite el expediente íntegro a canales de interesados. Los campos del anexo no se presuponen sin revisión.
- **Subvenciones abiertas de Madrid:** dataset municipal mensual, con cobertura indicada 2014-01 a 2026-10; útil para reconciliar convocatorias/beneficiarios, pero no se documentó geografía consistente por barrio.
- **Rehabilitación protegida de vivienda:** datos agregados estadísticos con descarga estructurada y atribución CC BY; la unidad es viviendas/estadística, no comunidades individualizadas.
- **NIF de comunidades:** no se verificó un proveedor público con exportación amplia autorizada. Usar anexos oficiales para relaciones caso a caso o solicitar condiciones de acceso a proveedores; no derivar ni inventar identificadores.

## Recomendación concreta

1. Priorizar solicitudes escritas de exportación/licencia a CAFMadrid y PresidenteDeLaComunidad; pedir entidad normalizada, ID estable, cobertura, fecha, fuentes y permiso de almacenamiento privado.
2. En paralelo, validar una muestra pequeña de OpenMercantil bajo evaluación de procedencia por registro, y aclarar si su licencia cubre los campos relevantes. No intentar enumerar todo el catálogo con el límite gratuito.
3. Solicitar a Brekiadata una muestra y términos claros para uso interno antes de cualquier compra; resolver diferencia de conteos.
4. Inspeccionar el directorio abierto de Alcobendas como ganancia estructurada incremental; su cobertura no es provincial.
5. Reservar CAFMadrid/PDC/Brekiadata para la decisión de acceso explícito; hasta entonces, no copiar masivamente sus fichas. Para la siguiente importación, separar sociedad, oficina y profesional y conservar fuente/fecha por campo.

El detalle de URLs, campos, cobertura, formato, acceso, coste, licencia, confianza, acción manual y prioridad está en el JSON adjunto. Esta auditoría no incorpora registros al censo.

## Clasificación de acceso solicitada

El inventario JSON incorpora la clase en cada fuente y un índice por categoría. Ninguna de las fuentes revisadas quedó acreditada para adquisición masiva únicamente mediante una cuenta gratuita.

| Clase | Fuentes principales | Acción del usuario |
|---|---|---|
| A. Gratuito mediante registro | Ninguna confirmada | No hay un registro gratuito que por sí mismo habilite una extracción masiva acreditada. |
| B. Solicitud o autorización | CAFMadrid, PresidenteDeLaComunidad, acceso ampliado de Plan Rehabilita/Registradores | Pedir autorización, aclarar legitimación y obtener por escrito esquema, alcance y retención permitida. |
| C. Pago | Brekiadata, BasesDeDatosDeEmpresas; informes registrales ordinarios | Solicitar muestra/condiciones o valorar la compra más adelante; no se ha comprado ni solicitado. |
| D. Restricción técnica o de uso | CAFMadrid, PresidenteDeLaComunidad, OpenMercantil (cuota limitada y derechos upstream), consultas puntuales REA/RERA/REMP, EmpresasCIF | No automatizar ni enumerar hasta aclarar licencia, límites y permiso de almacenamiento. |
| E. Pendiente de verificar | IEStat, Alcobendas, EmpresasCIF, partes del acceso a subvenciones y registros empresariales | Revisar manualmente el portal/editor y confirmar campos, licencia y método oficial de descarga. |

Las descargas abiertas delimitadas (censo de locales, contratación, anexos oficiales) figuran en un grupo adicional del JSON: su disponibilidad pública no elimina sus límites de cobertura, granularidad o reutilización.
