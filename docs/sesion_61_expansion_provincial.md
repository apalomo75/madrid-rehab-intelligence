# Sesión 61 — expansión provincial y admisión ultraflexible

**Comprobación:** 2 de diciembre de 2026  
**Base origen:** `data/private/session_60/master_session60.sqlite`  
**Nueva base privada:** `data/private/session_61/master_session61.sqlite`

## Resultado de adquisición

S61 conserva la base S60 sin cambiar sus entidades canónicas y añade observaciones separadas para prospectos, referencias incompletas, nuevas comunidades y ayudas. No se modificó Streamlit.

| Indicador | S60 | Aportación neta S61 | S61 |
|---|---:|---:|---:|
| Administradores canónicos | 95 | 0 promociones | 95 |
| Despachos canónicos | 86 | 0 promociones | 86 |
| Administradores/individuales identificados en el nuevo lote | — | 24 (23 despachos y 1 profesional individual) | 24 observaciones nuevas |
| De esos, contacto A/B utilizable | — | 20 | 20 |
| Canal visto solo en referencia D, pendiente de verificar | — | 2 | 2 |
| Identificados sin canal | — | 2 | 2 |
| Rehabilitadores canónicos | 63 | 0 promociones | 63 |
| Prospectos rehabilitadores nuevos y distinguibles | — | 5 netos; 1 ficha existente enriquecida | 5 netos |
| Prospectos rehabilitadores nuevos con canal | — | 4 | 4 |
| Comunidades NIF H en tabla canónica | 3.383 | 0, por falta de denominación para la tabla canónica | 3.383 |
| NIF H nuevos acreditados en carril de referencias | — | 37 | 37 |
| NIF H identificados entre canónicos y referencias S61 | 3.383 | +37 | 3.420 |
| Concesiones BDNS canónicas | 2.428 | 0 | 2.428 |
| Referencias residenciales aprobadas ARRUR Covibar 2 | — | 35 | 35 |
| Referencias oficiales de comunidad no H heredadas | — | 21 preservadas, no nuevas | 21 |

Las 24 nuevas observaciones de administradores incluyen dos clases distintas: 20 con contacto A/B y dos referencias D con canal publicado pero sin comprobación directa suficiente; otras dos identidades nivel C no tienen contacto. Las dos referencias contextuales de MBR y GESTIN no se cuentan como nuevas empresas. La fuente capitalina excluyó cinco matches de sesiones anteriores. En el lote provincial se reobservaron 14 fichas previas y no se contaron como altas.

De los cinco nuevos prospectos rehabilitadores netos, cuatro tienen teléfono, correo o web; uno de nivel C no tiene canal. Grupo DEC se volvió a observar con su web, pero coincide con una entidad ya observada en S57 y queda como enriquecimiento, no alta nueva. No se identificaron obras nuevas con dirección y fecha que permitan confirmar ejecución.

## Revisión retrospectiva S45–S60

Las referencias omitidas del censo canónico no se han borrado; se incorporaron a una vista de observaciones S61 que conserva nivel de evidencia, procedencia y campos pendientes:

- 74 prospectos profesionales provinciales previamente no promocionados, todos con algún canal en su observación anterior (59 A, 6 B, 5 C y 4 D). Son datos heredados, no crecimiento S61.
- 92 rótulos/candidatos de administración de fincas del censo municipal permanecen como referencias D. No tienen contacto en la ficha recuperada y el rótulo no acredita por sí solo actividad vigente ni gestión de comunidades.
- 7 prospectos rehabilitadores B y 21 referencias comunitarias oficiales no H siguen accesibles en carriles separados.
- Se conservan 108 observaciones parciales de ayudas S55B, separadas de concesiones canónicas.
- 14 administradores de sesiones anteriores se reobservaron/enriquecieron durante el barrido provincial, sin contarlos como nuevos.

El conjunto histórico recuperado contiene 173 filas de candidatos profesionales en la cola reexpuesta (166 de administrador y 7 de rehabilitación), además de las observaciones heredadas. No se interpreta ese número como entidades únicas: hay enlaces exactos y candidatos a coincidencia por nombre; las coincidencias dudosas no se fusionan.

## Comunidades y ayudas

La resolución oficial de Covibar, fase 2, aporta 36 NIF H publicados y comprobados: 35 beneficiarios en la lista aprobada y un solicitante excluido. Los 35 importes aprobados suman **855.315,65 €**; no consta aquí el pago ni la finalización de las obras. La dirección textual permanece en la referencia; no se geocodificó ni se asignó parcela.

La revisión de los CSV municipales ya capturados para 2014–2016 examinó 68.796 filas: no se incorporó comunidad de rehabilitación residencial en 2014–2015. En 2016 se encontró una fila identificable para **Comunidad Propietarios Galeotes, 1 Garaje**, NIF H79738332, con 462,20 € en la convocatoria municipal ITE 2012. Se conserva como observación histórica de lista; no acredita pago, obra terminada ni una concesión BDNS. No tiene dirección publicada en esa fila. El número de eventos BDNS canónicos no cambia.

Fuentes principales:

- [Resolución autonómica ARRUR Covibar, fase 2](https://www.comunidad.madrid/sites/default/files/doc/vivienda/fom_reg_urb_rur_conces_rivas_b_covibar_f_2.pdf).
- [Inventario oficial de subvenciones del Ayuntamiento de Madrid](https://datos.madrid.es/dataset/300349-0-subvenciones/information), incluidos recursos anuales históricos; licencia indicada CC BY 4.0, conservar atribución.
- Los enlaces de evidencia de los profesionales se conservan en los ficheros privados de adquisición; no se publica el directorio ni sus contactos en estos informes.

## Cobertura territorial

Las tablas de cobertura incluyen los 179 municipios y 131 barrios oficiales, pero la búsqueda S61 fue parcial:

- Nuevas oficinas de administradores: Madrid (12 observaciones de oficina), Alcobendas (1), Collado Villalba (3), Coslada (1), Getafe (2), San Fernando de Henares (2) y San Sebastián de los Reyes (1). Son oficinas publicadas, no municipios de comunidades gestionadas.
- Nuevas oficinas rehabilitadoras: Getafe, Las Rozas de Madrid y Móstoles (una observación en cada municipio).
- Comunidades/ayudas Covibar: 36 referencias H en Rivas-Vaciamadrid, de ellas 35 con lista de beneficiarios aprobada y una excluida. La fila Galeotes indica Madrid como ámbito de la fuente, sin dirección.
- Se realizaron búsquedas dirigidas para 11 nombres de áreas de Madrid capital, pero no se confirmó el código oficial de barrio de una oficina nueva. No se declara ninguno de los 131 barrios exhaustivamente cubierto.

El CSV `municipality_coverage_cumulative.csv` extiende el corte S60 con recuentos S61; `madrid_neighborhood_coverage.csv` marca solo los objetivos de búsqueda. Un municipio o barrio no examinado no equivale a ausencia de profesionales.

## Fuentes y restricciones

Las altas profesionales proceden de webs empresariales de primera parte y una noticia pública de ANETVA; se hicieron consultas individuales, no extracción masiva. Estas fuentes no aportan por sí solas permiso de redistribución general ni autorización para marketing no solicitado. Los datos se mantienen privados y su uso externo requiere revisar finalidad y términos.

CAFMadrid, PresidenteDeLaComunidad, Brekiadata, y exportaciones amplias de ANERR/ANETVA siguen sin una exportación estructurada autorizada confirmada. La acción práctica está en `reports/session_61/source_access_register.json` y `manual_source_backlog.csv`. No se crearon cuentas, compraron datos ni contactó proveedores.

## Base, trazabilidad y validación

La nueva base se creó como copia de S60 y añade tablas `session61_professional_observation`, `session61_community_reference`, `session61_award_observation` y auditoría de fuentes. No promueve los candidatos a `professional`, no cambia las 3.383 comunidades canónicas, no agrega los 37 NIF a una tabla que exige denominación publicada y no altera los 2.428 IDs BDNS.

- Ruff: correcto para módulos y prueba S61.
- Pruebas focalizadas de admisión flexible, contacto D no verificado, importación idempotente y ayuda oficial sin dirección/parcela: correctas.
- S60 y S61 `PRAGMA integrity_check`: `ok`; `foreign_key_check`: cero filas.
- Los 37 NIF H se validaron por forma/control; no hay duplicados dentro del lote de Covibar ni coincidencia con los NIF H canónicos S60.
- Las cifras de alta se reproducen con `src/madrid_rehab/session61_reports.py` y los artefactos en `reports/session_61/`.
- La base y registros comerciales privados están bajo `data/private/session_61/` y excluidos de Git.

No se ejecutaron Streamlit, Playwright, BDNS masivo ni descargas nuevas. Las 2014–2016 fuentes se leyeron desde el material privado ya adquirido.

## Siguiente lote recomendado

Primero enriquecer manualmente las 92 referencias D del censo municipal mediante búsquedas por lote de nombres y direcciones, manteniendo las restantes aunque no se resuelvan. En paralelo continuar administradores con fuentes de primera parte en los municipios cercanos con oficinas nuevas: Getafe, Coslada, Alcobendas, San Fernando de Henares, San Sebastián de los Reyes y Collado Villalba. A continuación, explorar los municipios grandes todavía no examinados del sur y Corredor del Henares y obtener permiso/exportación para el buscador colegial CAFMadrid. Para rehabilitadores, resolver identidad/contacto del candidato GNAYNARF y ampliar por especialidades en municipios con nuevas oficinas; para comunidades, buscar nuevas resoluciones ARRUR y accesibilidad municipales con anexos identificativos.
