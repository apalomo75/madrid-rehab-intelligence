# Sesión 65 · Fusión privada BOTDOT

La fusión toma como base el maestro del repositorio `data/private/session_64/master_session64.sqlite`. Su SHA-256 antes de la copia fue `ce5f059183ec4cdb328f7aa311d0eda87cc4078389898c9c4fe0687fea92b8b0`. Pasó `PRAGMA integrity_check` y `PRAGMA foreign_key_check`. `lsof` y `fuser` no mostraron procesos con las bases abiertas. `lsof` avisó de montajes del contenedor que no podía inspeccionar. La copia adicional de BOTDOT tenía otro hash de archivo y contenía las mismas filas en las tablas cotejadas. Se utilizó SQLite Backup con lectura de S64 en modo `ro` y se guardó una copia previa consistente en `data/private/session_65/baseline_session64.sqlite`.

El fichero final es `data/private/session_65/master_session65.sqlite`. Las cifras históricas de 557 administradores y 3.434 comunidades corresponden a S63. La S64 real contiene 685 administradores, 237 rehabilitadores, 7 auxiliares, 5.519 comunidades y 5.792 eventos de ayuda. Los ficheros de entrada, derivados privados y evidencias en bruto siguen fuera de la aplicación.

## Inventario verificado

El ZIP exterior pesa 24.255.380 bytes y su SHA-256 es `1366d8db6fdffd774fe2c6069af86b8f4c1b7f908f5d374bdc8b63aeaffe28ae`. Los seis lotes y el CSV de planificación coinciden con los siete tamaños y hashes del manifiesto. El inventario recursivo cubrió 131 recursos (281.047.193 bytes en staging), incluidos tres ZIP adicionales dentro de la entrega principal. Se leyeron los CRC, se revisaron las rutas y los permisos antes de escribir en staging y se verificó la integridad de las seis SQLite de trabajo. `Validar_lote.sql` se conservó como texto inerte. El inventario contiene 100 CSV, un TSV, cinco GeoJSON, seis SQLite que exponen 33 tablas y 17 vistas, nueve ZIP interiores, nueve TXT y un SQL. El cotejo de representaciones emparejó 68 CSV con tablas SQLite y distinguió equivalencias, subconjuntos y diferencias de formato numérico.

| Lote | Contenido que entró en la revisión |
| --- | --- |
| Entrega para fusión | 54 municipios en el cuadro de cobertura. Cierre con 4.621 filas de listados ITE, 563 de edificios, ayudas y contexto, 109 de red profesional, 8.576 registros BU y 16.320 portales AD. Incluye tres barridos previos de 1.233, 13.791 y 16.754 filas, 442 fichas de enriquecimiento, 289 entradas de evidencia e hitos y 77 filas de costes que forman un subconjunto. La red anterior aporta 80 filas de administración, 96 de rehabilitación y servicios técnicos y cuatro referencias cruzadas. El contexto IECM contiene 131 barrios y 179 municipios. |
| Ampliación de municipios | Cobertura declarada para 124 municipios, con 9.649 filas ITE/IEE, 126 observaciones de edificios, ayudas o contexto, 77 profesionales y dos piezas supramunicipales. Incluye 34.309 registros BU, 87.491 portales AD y 1.495 cruces de CEEE que BOTDOT ya había entregado. |
| Sur Metropolitano | Seis municipios, 699 filas de inspecciones, 2.170 de ámbitos, 151 relacionadas con ayudas, 58 de administración y 40 de rehabilitación. Incluye 22.433 cruces territoriales de portales y geometrías de secciones censales y de barrios de Getafe. |
| Capital Sur | Carabanchel, Usera, Puente de Vallecas y Villaverde. Incluye 3.504 filas de padrón, 2.210 de programas y ámbitos, 156 órdenes enriquecidas, 38 filas de ayudas y 62 profesionales. Contiene 39.435 portales CADMA y un cruce equivalente en tamaño con referencias catastrales, BU y CEEE, además de 46 polígonos APIRU y 25 de barrios. |
| Este incremental | Alcalá de Henares, Coslada, San Fernando de Henares y Torrejón de Ardoz. Incluye 51 actuaciones, ocho licencias, 108 filas de padrón, 101 de ayudas, 631 de programas y ámbitos, 39 de profesionales, 2.957 CEEE históricos y 9.233 cruces portal–sección. El corte de 884 últimos CEEE es una selección de trabajo. Las 43 filas de reparación de emergencia de San Fernando incluyen 42 direcciones y una liquidación agregada del mismo encargo. |
| Directorio Masivo | 926 evidencias incrementales, 869 evidencias normalizadas de lotes anteriores, 1.296 filas por rol y 768 altas probables calculadas por BOTDOT contra sus propios lotes. La lista por rol incluye 437 de administración, 524 de contratistas de rehabilitación, 235 de ascensores y otras especialidades técnicas y comerciales. También contiene 497 registros de cobertura BORME y cinco agregados CAFMadrid. |

`Planificacion_Madrid_2027.csv` contiene tres registros de contexto. Dos recogen propuestas presupuestarias para Plan Rehabilita y la Colonia Experimental de Villaverde. El tercero recoge la aportación plurianual de la primera fase autorizada de la colonia. Las tres filas indican que la apertura de solicitudes no estaba verificada. Se conservaron por separado y sus importes se mantienen por concepto y fase, sin obtener un total.

## Modelo, evidencia y reconciliación

- `s65_resource`, `s65_observation` y `s65_source_occurrence` registran lote, ruta, SHA-256, número de registro lógico, identificador de origen, campos originales y URL. La copia incluye cortes y tablas resumen en calidad de evidencia de origen. Se usaron CSV como representación de ingesta cuando ya contenían los hechos de las SQLite. Los archivos ZIP y las bases de staging se registran por hash y siguen disponibles en el área privada.
- `s65_professional_decision` registra categoría literal, nivel A–X, fundamento, identidad y alternativas. Las evidencias nuevas se incorporan a las tablas comerciales existentes. Los nuevos profesionales admitidos permanecen en el censo identificado privado. Las variantes de nombre que únicamente comparten una web o presentan señales contradictorias quedan pendientes. Una ficha distinguible puede entrar con nombre y documento. Teléfonos y correos de perfil personal se tratan como evidencia de origen y quedan fuera de los nuevos canales operativos. Las oficinas, los domicilios de registro, las áreas de servicio y los proyectos conservan tipos distintos.
- `s65_administrative_observation`, `s65_community_reference` y `s65_documentary_relationship` preservan expedientes, estados, importes con concepto, fechas originales y referencias. `s65_new_community` conserva la procedencia de las nuevas comunidades admitidas por NIF H. Los literales comunitarios sin NIF y las menciones con identificador inválido se mantienen para revisión. Los recuentos se calculan tanto por observación como por clave documental. Una consulta posterior puede recuperar los actos que se refieren a un mismo expediente sin sumar importes por dirección.
- `s65_territorial_key`, `s65_territorial_evidence` y `s65_local_key_match` indexan por ámbito y esquema el identificador de portal INSPIRE, el NDP CADMA, la RC14 y el código de registro CEEE. El cotejo local conserva el hash de la fuente comparada y únicamente afirma igualdad de código. Los productos de Catastro conservan autoría de la Dirección General del Catastro. Una RC14 puede representar una parcela con varios portales o edificios. Los datos de vivienda, geometría, accesibilidad y condición del objeto BU conservan su propio ámbito.

El [inventario de categorías](../reports/session_65/new_data_categories.csv) deja accesibles los padrones longitudinales, los límites y calendarios ERRP/APIRU, las obras y órdenes de emergencia, los hitos y costes por fase, los agentes CAE y los especialistas de elevación. También permite distinguir los agregados territoriales y la planificación de los hechos asociados con un expediente. Las coincidencias de domicilio entre un proyecto y una ficha profesional se conservan como pistas. La coincidencia territorial no acredita un mandato de administración ni la ejecución de una obra.

## Adquisición y referencias de fuente

- La [API abierta de sumarios BORME](https://www.boe.es/datosabiertos/faq/borme.php?lang=es) permite recorrer actos por fecha. S65 lee el título bajo el elemento territorial de la sección A. Las menciones de objeto social se conservan como evidencia registral histórica y se concilian cuando es posible por hoja mercantil y denominación legal.
- El [registro de contratos de Madrid](https://datos.madrid.es/dataset/216876-0-contratos-actividad/information) aporta CSV mensuales CC BY 4.0. El registro, el expediente y el NIF corporativo permiten separar contratos, adjudicatarios e incidencias. En los acuerdos marco se conserva el papel que publica el registro.
- El [Sistema CAE del MITECO](https://www.miteco.gob.es/es/energia/eficiencia/cae/agentes.html) permite comprobar el papel de sujeto delegado acreditado. El domicilio publicado no acredita una obra ni un área de prestación.
- La [Comunidad de Madrid publica convocatorias, adendas y otros documentos ERRP](https://www.comunidad.madrid/vivienda/entornos-residenciales-rehabilitacion-programada-errp-programa-1). La revisión debe distinguir cambios de delimitación, estado administrativo y alcance por convocatoria.
- CAFMadrid y los directorios con limitaciones de reutilización permanecen en la cola manual. La exportación pública de Alcobendas devolvió HTTP 403. El acceso legítimo y el volumen confirmado por recurso quedan en `source_expansion_opportunities.csv`, `manual_source_backlog.csv` y `next_acquisition_queue.csv`.

## Reproducción privada

Las rutas de destino de estos ejemplos deben ser nuevas. Los CSV normalizados de fuentes capturadas se pasan como una instantánea cerrada para que el mismo replay tenga las mismas entradas.

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session65_inventory \
  --source data/private/fusion_externa/Madrid_Rehab_Fusion_Local.zip \
  --stage data/private/fusion_externa/staging/replay_65_nuevo \
  --reports reports/session_65/inventory_replay_nuevo

PYTHONPATH=src .venv/bin/python -m madrid_rehab.session65_master \
  --baseline data/private/session_65/baseline_session64.sqlite \
  --archive data/private/fusion_externa/Madrid_Rehab_Fusion_Local.zip \
  --staging data/private/fusion_externa/staging/replay_65_nuevo \
  --acquisition data/private/session_65/acquisition/normalized_final \
  --output data/private/session_65/replay_nuevo.sqlite \
  --reports reports/session_65/replay_nuevo --replay-check

PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_session65*.py' -v
.venv/bin/ruff check src/madrid_rehab/session65*.py tests/test_session65*.py
```

Para consultar altas y su procedencia sin extraer canales de contacto:

```sql
SELECT e.entity_type, e.display_name, e.evidence_level, r.lot, r.path, o.locator, o.source_url
FROM commercial_entity AS e
JOIN s65_observation AS o ON o.observation_id = e.first_source_id
JOIN s65_resource AS r USING (resource_id)
WHERE e.first_source_table = 's65'
ORDER BY e.entity_type, e.display_name;
```

## Resultados de las oleadas de captación

| Fuente | Universo comprobado | Observaciones incorporadas |
| --- | ---: | ---: |
| BORME | 812 fechas entre 2024 y el 9 de diciembre de 2026, tras excluir 262 fechas presentes en la cobertura de BOTDOT. 453 documentos de la sección A de Madrid. | 252 |
| Registro de Contratos de Madrid | 26 CSV y 50.992 filas examinadas. Se conservaron papeles e identificadores corporativos en los registros pertinentes al proyecto. | 313 |
| MITECO CAE | 70 fichas con identificación corporativa, 31 con domicilio madrileño publicado. | 31 |
| Licencias otorgadas de Madrid | 12.115 filas, con cruce contra BOTDOT y S10 por expediente, NDP y fecha. | 56 |
| Declaraciones responsables de Madrid | 101.588 filas y el mismo control de solape. | 202 |
| ERRP de la Comunidad de Madrid y BOCM | 40 documentos del índice oficial. 19 ya estaban citados. Los 21 capturados abarcan 12 municipios y dos mancomunidades. | 21 |
| Junta de Gobierno de Torrejón | Dos documentos complementarios. Los anexos de concesión localizados ya habían aportado 56 registros a S57. | 3 |
| **Total** | **Siete fuentes productivas** | **878** |

El rastreo de citas registró 2.543 URLs de 619 dominios. 235 URLs aparecían de forma exacta en los campos URL de S64. Las otras 2.308 constituyen URLs sin coincidencia exacta en ese índice de la base. Una URL distinta puede corresponder a la misma institución, a otra fecha de un boletín o al mismo documento servido en otro formato. La cola manual registra siete familias y el motivo concreto de revisión o acceso pendiente.

Los CSV abiertos de [licencias](https://datos.madrid.es/dataset/640505-0-licencias-urbanisticas-otorgadas/information) y [declaraciones responsables](https://datos.madrid.es/dataset/133556-0-declaraciones-responsables/information) son mensuales y CC BY 4.0. El [portal de subvenciones de Torrejón](https://www.ayto-torrejon.es/subvenciones) y las actas de Junta aportaron dos modificaciones sobre anticipos y una anulación por renuncia de una ayuda ya registrada. Se conservó el importe publicado como vinculado a la anulación.

## Campaña S66

1. Reconciliar variantes de marcas con hoja mercantil, NIF de empresa y canal corporativo. Abrir la campaña con las referencias S65 que ya tienen alternativa en S64 y una fuente oficial que pueda resolverla.
2. Actualizar contratos y actos urbanísticos en los cortes mensuales oficiales. Medir altas netas de contratistas y expedientes, versiones nuevas y repeticiones. Usar los documentos de ejecución o recepción para cualquier afirmación sobre una obra terminada.
3. Pasar de ámbito de programa a expediente en ERRP. Empezar por las localidades con resoluciones y adendas que ya identificó S65. Comparar órgano, convocatoria, fase y expediente. Usar el identificador de concesión que publique la fuente para una incorporación canónica.
4. Cruzar las diferencias CEEE, CADMA y Catastro por código oficial y versión de origen. Resolver primero claves coincidentes con atributos diferentes. Mantener el cruce parcelario y la identidad del portal o del edificio en niveles separados.
5. Tramitar por los canales oficiales las fuentes en espera cuando haya autorización. Priorizar datos reutilizables para ascensores y el anexo ITE 2027 de Getafe. Mantener registradas las condiciones del Colegio y los directorios que restringen la extracción sustancial.
