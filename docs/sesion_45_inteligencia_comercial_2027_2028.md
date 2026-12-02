# Sesión 45 · Inteligencia comercial territorial 2027–2028

La ruta privada **Inteligencia territorial** reúne en la misma pantalla el mapa, el potencial, la financiación, los edificios y los dos directorios. Puede abrirse desde la tarjeta de inicio. El producto está disponible en español e inglés.

La revisión a 30/11/2026 verificó una convocatoria cuyo plazo alcanza 2027, para viviendas afectadas por los incendios de la Sierra Oeste. Hay cinco registros con relevancia documentada para 2028 y el catálogo revisado carece de un plazo de nuevas solicitudes acreditado para ese año.

## Inicio local

Desde la raíz del repositorio, con los datos locales de las sesiones anteriores y el directorio privado de esta sesión:

```bash
env -u MADRID_REHAB_BUNDLE_DIR -u MADRID_REHAB_BUNDLE_URL \
  MADRID_REHAB_TERRITORIAL=1 MADRID_REHAB_PUBLIC=0 MADRID_REHAB_OFFLINE=1 \
  MADRID_REHAB_DEV=0 MADRID_REHAB_DEMO=0 MADRID_REHAB_PILOT=0 PYTHONPATH=src \
  .venv/bin/python -m streamlit run src/madrid_rehab/app.py \
  --server.address 127.0.0.1 --server.port 8512 \
  --server.headless true --browser.gatherUsageStats false
```

**Elegir zona** permite ir de Comunidad a municipio, distrito y barrio. También se puede pulsar una zona en el mapa. El selector de capa alterna histórico, antigüedad, financiación y límites. El horizonte 2027, 2028 o conjunto actúa sobre potencial y financiación. Los filtros de ediciones y programas históricos conservan su propio periodo. El apartado **Edificios** permite seleccionar una referencia parcelaria de Plan Rehabilita cuando el vínculo documental está confirmado, con un enlace de consulta al Catastro.

La aplicación resuelve los indicadores sobre los snapshots auditados existentes. Los datos de partida de S43 pueden seleccionarse con `MADRID_REHAB_TERRITORIAL_DIR`. El directorio privado se lee de `data/private/session_45/professionals.json` y admite el override `MADRID_REHAB_PROFESSIONALS_PATH`. Ambos se consumen sin consultas a las fuentes externas al abrir el mapa. La ruta territorial se excluye en modo público. La copia local previa a la edición está en `reports/session_45/backup_01/`. La revisión de S44 recuperó las directrices de eficiencia de `AGENTS.md`; no se encontró un snapshot o informe territorial adicional de esa sesión.

## Geografía e indicadores

| Producto | Cobertura y calidad |
| --- | --- |
| Cartografía | 332 identidades navegables. Una comunidad, 179 límites municipales de S12.1, 21 distritos y 131 barrios oficiales de Madrid de S43. Las jurisdicciones conjuntas se mantienen fuera del producto municipal validado. |
| Histórico PRTR espacial | 7.532 expedientes en 117 municipios. El total autonómico es 315.527.338,99 € de concesión observada, reconciliado en céntimos con las 117 agrupaciones de un mismo corte. Los restantes municipios tienen límite y pueden tener otras evidencias. |
| Histórico detallado | S43 conserva Madrid con 3.805 expedientes PRTR vinculados a parcela y 1.977 expedientes Plan Rehabilita de las ediciones 2020–2025. En Parla se conservan 60 casos PRTR con ubicación municipal espacial y sin atribución a parcela. Las fuentes y sus semánticas monetarias se muestran por separado. |
| Parque y energía | 158 ámbitos con indicadores observados. Madrid, sus 21 distritos y 131 barrios, y cinco municipios piloto a escala municipal. Madrid usa agregados catastrales residenciales y los pilotos usan objetos INSPIRE Building. Se conserva el ámbito de los CEEE de edificio completo. |
| Parcela | 1.919 referencias distintas con vínculo documental A de Plan Rehabilita. En distrito y barrio, la navegación requiere la asignación oficial de S35. Se conserva el buscador postal del producto para la consulta de direcciones. |

El mapa PRTR regional utiliza un corte espacial uniforme. Al abrir Madrid, la ficha y su mapa de detalle usan el corte parcelario confirmado. Ambos universos pueden solaparse y se mantienen en consultas separadas. Tampoco se suman los importes PRTR con los importes municipales revisados de Plan Rehabilita. El lector conserva las comprobaciones de huellas, la unicidad de expediente y la reconciliación con las decisiones territoriales.

### Ejemplos de lectura

| Barrio | Objetos residenciales observados | Anteriores a 1980 | CEEE completos E–G / con letra | Casos históricos Plan Rehabilita |
| --- | ---: | ---: | ---: | ---: |
| Aluche | 1.524 | 92,52 % | 346 / 370 | 145 |
| Campamento | 725 | 88,83 % | 102 / 114 | 33 |
| Orcasitas | 1.335 | 33,48 % | 72 / 105 | 110 |

Los tres barrios muestran señales de distinto tipo. Aluche y Campamento destacan en antigüedad dentro de esta comparación, mientras que Orcasitas registra 110 casos del programa municipal observado. Aluche y Orcasitas contienen ámbitos delimitados de Plan Transforma tu Barrio 2026 con solicitudes cerradas. Sus límites son más estrechos que los barrios y requieren cotejo por inmueble. [BOCM de Plan Transforma tu Barrio](https://bocm.es/boletin/CM_Orden_BOCM/2026/06/15/BOCM-20260615-44.PDF)

## Financiación oficial incorporada

El catálogo reproducible está en `src/madrid_rehab/session45_funding.py`. Cada registro conserva identificador, órgano, fechas conocidas, fuente oficial, importe, anualidad, posibles ejercicios de ejecución, finalidad, requisitos y ámbito. Las anualidades son atributos del programa y no se agregan por zona. Son nueve registros únicos en 2027 y cinco en 2028.

| Registro | Estado y evidencia del horizonte |
| --- | --- |
| Sierra Oeste · BDNS 940275 | Abierta al comprobarse, con solicitudes hasta el **11/01/2027**. Dotación de 8 M€. Ámbito de 17 municipios, con El Escorial limitado a Peralejo. Requiere daño acreditado de los incendios de julio de 2026. Posible ejecución en 2027–2028 según resolución y plazos. [Sede autonómica](https://sede.comunidad.madrid/ayudas-becas-subvenciones/ayudas-rehabilitacion-vivienda-incendios) |
| Plan Rehabilita 2026 · BDNS 908939 | Solicitudes cerradas. Anualidades condicionadas de 20 M€ en 2027 y 30 M€ en 2028. [BOCM](https://www.bocm.es/boletin/CM_Orden_BOCM/2026/06/02/BOCM-20260602-59.PDF) |
| Plan Transforma tu Barrio 2026 | Solicitudes cerradas. 2,5 M€ de convocatoria, con 1,5 M€ en 2027 y posible ejecución en el horizonte. Cinco ámbitos oficiales con barrios de referencia, sin atribución al barrio entero. [BOCM](https://bocm.es/boletin/CM_Orden_BOCM/2026/06/15/BOCM-20260615-44.PDF) |
| Proyecto autonómico 2027 | Rehabilitar Madrid, 112 M€, incluidos 30 M€ para ascensores. Sin convocatoria ni reparto municipal deducidos del proyecto. [Comunidad de Madrid](https://www.comunidad.madrid/presupuestos/proyecto-presupuestos-generales-2027-politicas-publicas) |
| Proyecto municipal 2027 · 15220 | 56.824.381 € del programa mixto de rehabilitación. Puede solaparse con las anualidades de Plan Rehabilita. [Tomo 5 del Ayuntamiento](https://www.madrid.es/UnidadesDescentralizadas/Presupuestos/PresupuestosAnuales/Ppto2027/Proyecto2027/FicherosProyecto2027/Tomo_5_proyecto_2027.pdf#page=60) |
| Plan Estatal de Vivienda 2026–2030 | Marco regulado de aplicación plurianual. El catálogo carece de convocatoria madrileña de este marco verificada para 2027–2028. [BOE](https://www.boe.es/eli/es/rd/2026/04/22/326/con) |
| Plan Social para el Clima | Marco europeo y propuesta española. Sin ventanilla ni asignación madrileña verificadas. [MITECO](https://www.miteco.gob.es/es/energia/participacion/2026/detalle-participacion-publica-k-832.html) |
| PRTR residencial | Histórico con tramitación de justificaciones o abonos prevista en el proyecto 2027. Los abonos se muestran como actividad administrativa. [Proyecto autonómico, libro 16](https://www.comunidad.madrid/docs/2026-10/2027-proyecto-libro-16-transportes.pdf#page=42) |
| Deducción estatal IRPF | Deducción regulada del 60 % sobre la base elegible para obras de rehabilitación energética de edificios residenciales hasta fin de 2027, con certificado y demás requisitos. [BOE](https://www.boe.es/buscar/act.php?id=BOE-A-2006-20764#da50) |

La búsqueda acotada contrastó fuentes estatales, europeas y autonómicas, el Ayuntamiento de Madrid, BDNS, BOE, BOCM y documentación presupuestaria. Se revisaron además fuentes municipales de Getafe, Alcorcón, Móstoles, Parla y Leganés sin hallar una nueva ventana acreditada para los dos años. Una convocatoria reciente de Getafe (BDNS 943945) quedó fuera por falta de un plazo de solicitud o de obra confirmado para el horizonte. La comprobación no es un censo de las 179 sedes municipales. Los estados de presupuesto aprobado y convocatoria pendiente de apertura están previstos en el esquema y carecen de registros verificados en esta captura.

## Potencial y sensibilidad

El modelo de `session45_potential.py` usa componentes de 0 a 100 y cuatro pesos configurables, inicialmente 40 % financiación, 30 % necesidad, 20 % actividad y 10 % ecosistema. Para calcular la puntuación hacen falta los cuatro componentes. La cobertura ponderada es la suma de los pesos de los factores observados. El horizonte conjunto requiere evidencia de financiación de ambos años para puntuar ese factor.

La necesidad utiliza la fracción anterior a 1980, con al menos 30 objetos fechados y el 80 % de cobertura de fechas. La actividad usa Plan Rehabilita con parcela confirmada por cada 100 objetos residenciales observados en Madrid, con un mínimo de 30 objetos y máxima puntuación a partir de diez casos por cien. Los CEEE completos observados se muestran como muestra separada. El directorio y las referencias financieras actuales permiten investigar zonas pero carecen de una cobertura comparable para puntuar esos dos componentes.

El desplegable cerrado inicialmente muestra cuatro escenarios de sensibilidad que desplazan diez puntos porcentuales hacia cada factor. Con componentes ausentes, muestra extremos teóricos si el factor desconocido pudiera tomar cualquier valor entre 0 y 100. En Madrid, con un 50 % de cobertura ponderada, el intervalo de referencia es 23,93–73,93 y al dar más peso a la necesidad es 30,72–70,72. Son límites matemáticos y el índice completo queda sin calcular. Se evita publicar una clasificación global.

## Directorio privado

Se verificó manualmente una muestra de tres administradores y tres empresas rehabilitadoras, con oficinas en Madrid, Parla, Getafe y Alcorcón. Los 14 vínculos incluyen seis oficinas, cinco coberturas declaradas, dos obras descritas por la propia empresa y un proyecto documentado por un participante. La muestra carece de evidencia de comunidades gestionadas o adjudicaciones verificadas de forma independiente. La ficha muestra contacto, fuente y fecha, con la calidad del vínculo y sin marcadores de coordenadas inferidas. En la selección de barrio se exige evidencia para ese barrio. Datos, método, fuentes y alternativa de consulta manual en [fuentes profesionales](sesion_45_fuentes_profesionales.md).

## Validación

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_session45_*.py' -v
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_territorial*.py' -v
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_session43_navigation.py' -v
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p 'test_i18n.py' -v
PLAYWRIGHT_BROWSERS_PATH=/tmp/madrid-rehab-browser PYTHONPATH=src \
  .venv/bin/python tests/browser_session45.py --output-dir reports/session_45/browser_nuevo
(cd data/deployment && sha256sum -c madrid_rehab_v1_04.sha256)
```

Las pruebas territoriales verifican importes en céntimos, jerarquía, códigos al cambiar idioma, edición seleccionada, horizonte, desactivación pública y procedencia. La incidencia de estado se corrigió almacenando códigos canónicos y estabilizando las etiquetas traducidas de cada render. El navegador inspecciona el gráfico Vega-Lite renderizado en SVG y sus polígonos, con interacción sobre la geometría.

### Capturas locales

| Vista | Escritorio 1.440 px | Móvil 390 px |
| --- | --- | --- |
| Mapa regional | [Captura](../reports/session_45/browser_final_03/region_1440.png) | [Captura](../reports/session_45/browser_final_03/region_390.png) |
| Ficha de Aluche | [Captura](../reports/session_45/browser_final_03/aluche_1440.png) | [Captura](../reports/session_45/browser_final_03/aluche_390.png) |

Ruff pasó en los archivos pertinentes. Pasaron 66 pruebas focalizadas en total, incluidas las suites de territorial, financiación, potencial, profesionales, navegación e i18n. La huella SHA-256 del archivo público v1.04 coincide con la registrada. Las capturas y el directorio de contactos quedan en rutas locales ignoradas.

## Pendientes

- Ampliar la búsqueda de convocatorias municipales y revisar el cambio de estado de los proyectos presupuestarios.
- Conseguir denominadores comparables para más municipios y cobertura suficiente para puntuar financiación y ecosistema. Investigar ámbitos submunicipales fuera de Madrid con documentación propia.
- Ampliar la muestra privada con más documentación de servicio, obras y comunidades gestionadas. Las posibles integraciones corporativas quedan fuera de este entorno.
