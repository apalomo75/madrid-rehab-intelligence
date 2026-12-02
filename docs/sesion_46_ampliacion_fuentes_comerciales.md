# Sesión 46 · Ampliación de fuentes comerciales

La vista privada **Inteligencia territorial** incorpora las adquisiciones en las fichas existentes **Administradores**, **Rehabilitadores** y **Edificios**. La selección por municipio, distrito o barrio usa los códigos oficiales ya disponibles. Los contactos y documentos individuales se guardan bajo `data/private/session_46/`. La aplicación funciona sin peticiones a los proveedores o a BDNS al abrir una ficha.

## Fuentes y método

| Fuente | Método y evidencia |
| --- | --- |
| CAFMadrid | Buscador manual por nombre, colegiado, código postal o población. El portal limita el uso comercial de datos personales del listado. La revisión no acreditó exportación ni API pública reutilizable para esta finalidad. Se conserva como vía de comprobación individual. [Buscador oficial](https://cafmadrid.es/su-administrador-esta-colegiado/) |
| Censo de locales y registros sectoriales | El censo municipal ofrece campos estructurados de actividad y rótulo, con licencia CC BY 4.0. Sirve para localizar candidatos y requiere contrastar identidad y actividad. El RERA permite corroborar razón social cuando procede. Ninguno acredita cartera de comunidades, contratos o áreas de servicio. [Censo de locales](https://datos.madrid.es/dataset/200085-0-censo-locales) · [RERA](https://www.comunidad.madrid/sites/default/files/contenidos_compuestos/rera_actualizado_2025.pdf) |
| Administradores | Consulta manual de páginas propias de contacto, servicios y avisos legales. Los vínculos separan oficina, servicio declarado y alcance preciso por barrio. Se guardó la URL exacta de cada prueba. [Grupo VO](https://www.grupovo.es/contacto) · [LPH Fincas](https://lphfincas.es/contacto/) · [Fincas ArQuality](https://fincasarquality.es/contacto/) · [Administraciones Vadillo, Campamento](https://administracionesvadillo.com/administrador-de-fincas-campamento/) |
| Rehabilitadores | Consulta de webs propias y memorias de proyectos. ANERR sirve para descubrir candidatos y las fichas se contrastan con sus fuentes primarias. [ANERR](https://www.anerr.es/empresas-asociadas/) · [Alcafonta](https://alcafonta.es/rehabilitaciones/) · [Rehabilita Madrid](https://rehabilitamadrid.com/contacto/) · [LISER](https://liser-cubiertas.es/) |
| Obras residenciales documentadas | Se conserva la adjudicación EMVS a Umavial en Embajadores como adjudicación. Baumit identifica el papel de Renovamos Madrid en el proyecto residencial de Orcasitas. FORS describe una obra de fachada en Fuenlabrada como fuente propia. Se excluyeron pavimentaciones y obras de entorno de Puerto Chico como prueba de rehabilitación residencial edificatoria. [EMVS, Umavial](https://www4.emvs.es/licitacion/descargaAdjuntoPub?idAdjunto=20621#page=1) · [Baumit, Orcasitas](https://baumit.es/referencias/rehabilitacion-pd-orcasitas) · [FORS](https://www.fors-reformas.es/) · [EMVS, Puerto Chico](https://www4.emvs.es/licitacion/descargaAdjuntoPub?idAdjunto=107702#page=1) |
| EmpresasCIF | El proveedor declara 36.259 entradas con NIF H en Madrid y fecha 27/09/2022. Anuncia descargas comerciales y API. La URL anunciada para la API devolvió HTTP 404. Quedan sin verificar la vigencia, la licencia aplicable y la coincidencia del domicilio de ficha con la actuación. Se optó por una fuente oficial y no se importó el directorio comercial. [Listado](https://www.empresascif.com/formas-juridicas/comunidades-de-propietarios/madrid/) · [Catálogo de descargas](https://www.empresascif.com/comprar-base-de-datos-cif/) · [Enlace anunciado de la API](https://www.empresascif.com/api-empresas-cif/) |
| Plan Regional de Ascensores 2023 | Un PDF oficial de ocho páginas con expediente, NIF, dirección, código postal, condición e importe permite preparar un registro de entidades y actuaciones. Lectura local con `pdftotext -layout`, huella del original, exclusión de entidades sin NIF H válido o sin denominación explícita de comunidad. [Orden y publicación](https://www.bocm.es/boletin/CM_Orden_BOCM/2024/01/18/BOCM-20240118-13.PDF) · [Listado oficial](https://sede.comunidad.madrid/medias/ascensores2023listadobeneficiariospdf/download) · [Convocatoria BDNS 698177](https://www.infosubvenciones.es/bdnstrans/GE/es/convocatoria/698177) |
| BDNS / SNPSAP | API oficial reutilizada desde S40, con consultas acotadas por NIF validado. La revisión conserva la finalidad de análisis de ayudas y muestra agregados. [API oficial](https://www.infosubvenciones.es/bdnstrans/estaticos/doc/snpsap-api.json) · [Buenas prácticas](https://www.infosubvenciones.es/bdnstrans/estaticos/ayuda/Buenas%20pr%C3%A1cticas%20API%20SNPSAP.pdf) · [Aviso del SNPSAP](https://www.infosubvenciones.es/bdnstrans/GE/es/avisolegal) |

## Validación e integración

- Los JSON privados conservan un ID estable, fecha de verificación, los campos observados y su procedencia. Cuando una fuente publica el NIF empresarial o la fecha del trabajo, se conserva con la URL que los acredita. Los datos no observados quedan vacíos. Las dos adquisiciones se añaden a la muestra S45 sin modificar sus archivos.
- Se valida la jerarquía geográfica oficial y se comprueba la duplicidad de ID, dominio, NIF, denominación legal o nombre y domicilio exactos dentro de cada categoría. La cobertura cuenta municipios con evidencia de oficina, servicio o proyecto. La dirección del despacho solo acredita la oficina, una declaración de servicio conserva su procedencia y la adjudicación se muestra como un estado administrativo.
- El cruce BDNS cuenta concesiones únicas por ID. Para Ascensores exige coincidencia inequívoca de convocatoria, NIF, importe y fecha con el anexo. Las direcciones proceden del anexo. La parcela requiere coincidencia única en el índice postal con enlace documental confirmado. El código postal por sí solo sirve como filtro de búsqueda.
- La ficha de **Edificios** publica el agregado del piloto por separado del histórico. El aprendizaje documental de S41 se conserva como duplicado Plan Rehabilita ya conocido. El expediente se cuenta una sola vez dentro de la muestra. Los totales son observados y la vista suprime las celdas con evidencia insuficiente. La ruta pública excluye estos datos.

## Resultados

| Indicador | Administradores | Rehabilitadores | Total o unión geográfica |
| --- | ---: | ---: | ---: |
| Nuevos perfiles aceptados | 37 | 29 | 66 |
| Perfiles disponibles, incluida S45 | 40 | 32 | 72 |
| Teléfono o correo profesional publicado | 40 | 31 | 71 |
| Teléfono / correo | 40 / 36 | 30 / 28 | 70 / 64 |
| Dirección profesional publicada | 39 | 29 | 68 |
| Razón social / NIF empresarial publicado | 13 / 6 | 15 / 10 | 28 / 16 |
| Perfiles con servicio o proyecto localizado | 19 | 14 | 33 |
| Municipios con alguna evidencia | 36 | 35 | 44 |
| Municipios con oficina / servicio declarado | 24 / 31 | 18 / 29 | 29 / 39 |
| Barrios con alguna evidencia | 21 | 8 | 25 |

El control de importación aceptó los 66 perfiles aportados, con cero duplicados y cero rechazos dentro de los dos lotes. Se publican en la ficha privada 72 vínculos de oficina, 123 declaraciones de servicio, tres referencias a proyectos, seis relatos de obra terminada de fuente propia y una adjudicación documental. Una referencia de proyecto puede estar corroborada en su localización por una fuente independiente y conservar el papel de la empresa como declaración propia. Ningún despacho se vincula a una comunidad gestionada sin corroboración documental. Estas cifras miden cobertura observada y los nombres empresariales pueden aparecer en fuentes de distintas actividades.

### Comunidades y BDNS

- El listado oficial contiene 374 filas de actuaciones. Se admitieron 352 filas correspondientes a **344 comunidades con NIF H validado**, en **96 códigos postales de actuación**. Se conservaron ocho filas adicionales de actuación para NIF que ya aparecían en el anexo. Se excluyeron 22 filas sin NIF H válido o sin acreditación suficiente como comunidad. Los códigos postales no equivalen a municipios acreditados.
- Dos lotes consultaron **10 NIF distintos** y completaron las consultas en **10 peticiones de concesiones**, sin errores, reintentos o resultados repetidos. Otras dos peticiones verificaron el contexto de la convocatoria para las concesiones que quedaban fuera de Ascensores. El checkpoint privado reanuda consultas pendientes, guarda tras cada intento y evita escrituras simultáneas. [Plan Rehabilita 735738](https://www.infosubvenciones.es/bdnstrans/GE/es/convocatoria/735738) · [Accesibilidad PEAV 722972](https://www.infosubvenciones.es/bdnstrans/GE/es/convocatoria/722972)
- Se recuperaron **11 concesiones únicas**. Nueve cruzaron con el anexo de Ascensores por convocatoria, NIF, importe y fecha y quedaron vinculadas a la dirección de actuación publicada. **Cuatro** llegaron a una parcela confirmada en Madrid. El importe de resolución conserva su significado administrativo. Las otras dos concesiones carecen de vínculo de actuación confirmado en esta revisión.
- El cotejo preliminar con Plan Rehabilita y PRTR dio cero candidatos por los campos disponibles y cero duplicados nuevos confirmados. Se reprodujeron offline las siete concesiones S40, con cero coincidencias de ID con la captura nueva. El agregado regional muestra diez actuaciones enlazadas, incluidas las nueve nuevas y una histórica de S41. Madrid muestra cinco, incluidas cuatro nuevas y la histórica. El expediente S41 ya vinculado a Plan Rehabilita se conserva como duplicado conocido y queda fuera de cualquier suma con ese histórico.

Las métricas y huellas de los lotes están en `reports/session_46/quality_01/acquisition.json`. Las notas de fuentes, condiciones de uso y exclusiones están en `data/private/session_46/{administrators,contractors}_sources.md`. El trabajo amplía la muestra; siguen pendientes una fuente sistemática de carteras de comunidades, más pruebas de obra independientes y puentes documentales fuera de Madrid.

## Archivos y ejecución

`session45_professionals.py` amplía el contrato privado con procedencia por campo. `session46_directory.py` valida y combina lotes. `session46_communities.py` transforma el anexo, conserva un checkpoint y produce el agregado. `territorial_view.py` conecta las tres salidas a la ficha existente. Los perfiles fuente están en `data/private/session_46/{administrators,contractors}.json`. El PDF, inventario, checkpoint, vínculos y resumen BDNS están en `data/private/session_46/communities/`. La copia local previa a la edición está en `reports/session_46/backup_01/`.

Desde la raíz del proyecto:

```bash
env -u MADRID_REHAB_BUNDLE_DIR -u MADRID_REHAB_BUNDLE_URL \
  MADRID_REHAB_TERRITORIAL=1 MADRID_REHAB_PUBLIC=0 MADRID_REHAB_OFFLINE=1 \
  MADRID_REHAB_DEV=0 MADRID_REHAB_DEMO=0 MADRID_REHAB_PILOT=0 PYTHONPATH=src \
  .venv/bin/python -m streamlit run src/madrid_rehab/app.py \
  --server.address 127.0.0.1 --server.port 8512 \
  --server.headless true --browser.gatherUsageStats false
```

El comando `PYTHONPATH=src .venv/bin/python -m madrid_rehab.session46_communities` rehace el agregado offline con las capturas locales. La opción `--query --limit 5` reanuda explícitamente un lote nuevo, sin repetir NIF ya completados. Para inicializar un inventario desde un PDF oficial local está disponible `--annex-pdf`; el importador protege el inventario existente. El override previo `MADRID_REHAB_PROFESSIONALS_PATH` sustituye ambos lotes y el directorio S45 durante la ejecución si se indica de forma explícita.

### Pruebas

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_session46_*.py' -v
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_session45_*.py' -v
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_session43_navigation.py' -v
(cd data/deployment && sha256sum -c madrid_rehab_v1_04.sha256)
```

Ruff y las 29 pruebas focalizadas pasaron. AppTest recorrió la ficha de administradores en Alcorcón, los rehabilitadores en Orcasitas, el agregado regional BDNS y la navegación ES/EN. El SHA-256 del archivo público v1.04 coincide con la suma registrada. El trabajo quedó en cambios locales.
