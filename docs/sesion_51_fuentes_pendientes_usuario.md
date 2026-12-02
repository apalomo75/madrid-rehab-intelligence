# Sesión 51 — Fuentes pendientes de acceso manual

**Comprobación:** 2026-12-01. No se crearon cuentas, no se pagó, no se solicitaron licencias ni se contactó con terceros. El registro íntegro por fuente está en [`source_access_register.json`](../reports/session_51/source_access_register.json). Los registros individuales siguen en el almacenamiento privado.

## Qué puede ampliar más el censo de administradores

| Prioridad | Fuente y enlace | Qué ofrece | Bloqueo | Acción manual concreta |
|---|---|---|---|---|
| **1** | [CAFMadrid — buscar administrador colegiado](https://cafmadrid.es/su-administrador-esta-colegiado/) | Verificación profesional y consultas por municipio/CP; no se acreditó un recuento fiable de despachos únicos. | Sin exportación/API pública identificada; el aviso legal restringe copia y extracción sustancial sin permiso. | Solicitar exportación licenciada para análisis interno, IDs de colegiación y correspondencia colegiado–despacho–oficina, condiciones de retención/actualización y modelo de cobertura. |
| **2** | [PresidenteDeLaComunidad — Madrid](https://www.presidentedelacomunidad.es/administradores-fincas/madrid) | El operador declara 3.432 entradas en 98 municipios y 2.656 con colegiación verificada; el volumen no equivale a empresas únicas acreditadas. | No se encontró exportación/API licenciada; el aviso legal reserva derechos. | Pedir fichero CSV/JSON y autorización de uso interno, definición de persona/empresa/oficina, deduplicación, procedencia y fecha de actualización. |
| **3** | [Brekiadata — administradores Madrid](https://www.brekiadata.com/actividad/administradores-de-fincas/madrid/) | El proveedor anuncia 1.037 filas con dirección, teléfono, email, web y geodatos. | Es de pago; precio observado en S50: 12,31 € IVA incluido y pedido mínimo 24,20 € según condiciones. No están acreditados procedencia y derechos de retención/deduplicación privada. | Pedir primero muestra, fecha/fuentes, definición de entidad y licencia escrita para análisis, contactos, retención, deduplicación y actualizaciones. No comprar hasta validar estos puntos. |
| **4** | [Directorio empresarial de Alcalá Desarrollo](https://alcaladesarrollo.ayto-alcaladehenares.es/directorio-empresarial/) | Directorio interactivo por actividad, dirección y zona; puede aportar comercios/empresas de Alcalá. | Sin descarga o API identificada y sin licencia de reutilización masiva confirmada. | Pedir al Ayuntamiento una exportación autorizada y su licencia, fecha de corte y campos de actividad/contacto. |
| **5** | [Todo está en Tres Cantos](https://todoestaentrescantos.com/es) y [Todo está en Colmenar Viejo](https://todoestaencolmenarviejo.com/) | Las fichas consultadas pueden incluir actividad, dirección, teléfono, email y web. Tres Cantos mostraba 1.203 entradas al consultar; una nota municipal de 2025 citaba 1.160 registros censales. Colmenar anunció 900+ negocios. Ninguna cifra representa administradores. | HTML individual, sin API/exportación pública ni licencia de reutilización masiva encontrada. | Solicitar a cada Ayuntamiento/editor CSV/JSON, metodología de actualización y permiso de reutilización interna. |
| **6** | [Directorio de empresas de Torrejón](https://concejaliaempleo.ayto-torrejon.es/directorio-empresas) y [Las Rozas en tu mano](https://www.lasrozas.es/sites/default/files/CONTENIDOS/NOTAS%20DE%20PRENSA/2026/03/11/11-03-2026%20LAS%20ROZAS%20EN%20TU%20MANO.pdf) | Búsqueda empresarial por actividad y fichas con datos de contacto/localización. Las Rozas informó 30 altas al lanzamiento, no un censo. | Búsqueda manual y ausencia de descarga/API/licencia documentada en las páginas revisadas. | Pedir fichero estructurado, taxonomía de actividad, fecha de actualización y permiso. |
| **7** | [Directorio de empresas de Alcobendas](https://datos.gob.es/es/catalogo/l01280066-directorio-de-empresas) | El catálogo anuncia formatos CSV, JSON, JSON-LD, XLSX y RDF/XML; es el candidato de menor fricción para una prueba estructurada municipal. | No se descargó durante S51; hay que confirmar licencia/campos en el editor original. Cobertura solo Alcobendas y actividad genérica. | Abrir el registro, revisar licencia y metadatos, descargar un formato CSV/JSON y entregar URL/checksum para clasificar y verificar administradores. |

## Otras fuentes útiles para enriquecer empresas

- [OpenMercantil](https://openmercantil.es/descargas) publica documentación de muestras y API. El proveedor anuncia 292.395 sociedades, cifra no auditada. Puede ayudar a verificar CIF/razón social de empresas conocidas, no equivale a un censo de administradores. Revisar procedencia de cada dato y derechos de las fuentes upstream antes de un piloto gratuito acotado.
- [Registradores / Open Data](https://opendata.registradores.org/directorio) merece una comprobación manual normal del portal y sus condiciones. El acceso no quedó verificado en S50. No intentar superar un rechazo técnico.
- ANERR y ANETVA aportaron candidatos de rehabilitación y fichas/documentos asociativos. No se encontró licencia general que autorice la redistribución de sus directorios; son pistas de verificación, no un censo.
- REA, RERA y REMP sirven para verificar habilitación de empresas ya identificadas, no para contar automáticamente a toda empresa registrada como rehabilitadora residencial.

## Fuentes de comunidades y subvenciones

- Los cuatro PDF oficiales CAM 2019–2020 están capturados en el área privada. Aportaron 790 filas con NIF H, direcciones e importes; la licencia abierta no se verificó. Antes de cualquier reutilización externa, confirmar términos con la Administración.
- [ARRU Sierra Norte — orden de concesión](https://www.comunidad.madrid/sites/default/files/doc/vivienda/arru_sierra_norte_orden_de_concesion.pdf): la descarga directa devolvió 404 y solo se registró la fila visible con NIF H. Si necesitas ampliar este lote, abre el PDF desde el visor oficial y guarda el original en el equipo; compártelo localmente para comprobar si las otras 113 identidades se publican realmente. No se reconstruyeron desde totales.
- [Visor ERRP/PRTR de la Comunidad de Madrid](https://www.comunidad.madrid/vivienda/entornos-residenciales-rehabilitacion-programada-errp-programa-1): podría aportar localización de programas, pero no se verificó un CSV/GeoJSON ni identificadores H. Revisar solo una opción de descarga/documentación visible y la licencia; si no existe, solicitar una extracción autorizada. No automatizar el visor.

## Orden práctico recomendado

1. Abrir Alcobendas y comprobar su CSV/JSON/licencia: es el piloto más rápido y sin compra.
2. Solicitar exportaciones autorizadas a CAFMadrid y PresidenteDeLaComunidad; potencial provincial alto, pendiente de permiso.
3. Pedir a Alcalá Desarrollo, Torrejón, Tres Cantos, Colmenar y Las Rozas sus extractos y condiciones; no hay evidencia de un archivo provincial común.
4. Pedir una muestra y licencia a Brekiadata, sin compra hasta resolver calidad/uso.
5. Si interesa el ARRU, descargar el PDF original desde el visor y verificar identificadores individuales.

No se afirma que ninguna de estas fuentes cubra por completo los 179 municipios. Los directorios municipales son territoriales y las cifras promocionales no son recuentos de administradores únicos.
