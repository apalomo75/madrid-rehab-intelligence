# Sesión 41 · Vinculación documental BDNS–Plan Rehabilita

Se confirmó **1 de las 3 concesiones** de Plan Rehabilita 2021 investigadas en la cohorte principal. El anexo definitivo, el expediente municipal de S23 y el índice postal permiten acreditar **una dirección de actuación y una parcela**. El nominal BDNS localizado es **109.697,66 €**. La concesión aparece también en Plan Rehabilita, por lo que ambas fuentes describen un único evento para el recuento.

## Punto de partida y alcance

Se repitió el replay de S40 desde la captura local original. El fichero de siete concesiones resultó idéntico byte por byte al de referencia. Se verificaron siete ID únicos, cuatro comunidades y el nominal conjunto de 544.449,67 €. La comparación con S23 reprodujo los tres pares exploratorios por edición e importe, todos en Plan Rehabilita 2021 (BDNS 566922). Ese fue el criterio para elegir la única cohorte principal. Se revisó además una concesión de la edición 2022 y se conservaron en el inventario las otras tres concesiones autonómicas, fuera del cotejo Plan Rehabilita. Se hicieron cero peticiones a BDNS y no se incorporaron nuevos beneficiarios. [Sesión 40](sesion_40_inteligencia_territorial.md)

## Fuentes y acceso

| Fuente | Uso y resultado |
| --- | --- |
| BOAM 9.427/2183, edición 2021 | Fila de concesión definitiva con expediente, dirección, portal, NIF, importe concedido y fecha de decreto. Es la evidencia primaria del vínculo A. |
| BOAM 9.514/3356, edición 2021 | Dos filas definitivas con NIF, importe y expediente verificables. En ambas difieren la fecha BDNS y la de decreto. |
| BOAM 9.515/3377, edición 2022 | Una fila definitiva revisada fuera de la cohorte. Coinciden NIF e importe original. Difieren la fecha de decreto y la de BDNS, y el importe revisado S23 difiere del nominal publicado. |
| BOAM 9.518/3430 | Rectificación de 9.514. Afecta al plazo máximo de finalización. No resuelve las fechas de decreto. |
| BOAM 10.078/739 y BOCM de 16/03/2026 | Aviso de modificaciones por concurrencia de ayudas. Ninguno de los tres expedientes 2021 coincidió con las claves del anexo consultado. La revisión es puntual y no acredita un historial completo de modificaciones. |
| BOCM de 22/11/2023, disposiciones 36 y 37 | Descarga directa HTTP 200. Los extractos corroboran las publicaciones respectivas, sin la tabla individual que contiene el BOAM. |
| Geoportal / ArcGIS, capa 34 y S23 | HTTP 200 en los metadatos de la capa de totales de 2021. La capa declara expediente, dirección, distrito, importes revisados y fechas de publicación, sin NIF ni ID BDNS. Para datos de expediente se usó S23 y se verificaron las huellas del contrato, sin descargar entidades nuevas. |

La descarga directa de los cinco PDF municipales del cuadro devolvió **HTTP 403** desde el entorno. La consulta pública indexada de esos documentos oficiales permitió leer los anexos y la rectificación. El replay preserva únicamente cuatro filas pertinentes con referencias al boletín, URL oficial y localizadores del texto consultado. El SHA-256 corresponde a ese extracto local. No se dispone del PDF municipal íntegro autenticado por hash. Los dos PDF del BOCM obtenidos se conservan en el directorio de captura. [BOAM 9.427, ficha](https://sede.madrid.es/portal/site/tramites/menuitem.b4c91589e7f6a5d829da39e5a8a409a0/?vgnextchannel=257865dd72ede410VgnVCM1000000b205a0aRCRD&vgnextfmt=default&vgnextoid=966b05c810f49810VgnVCM2000001f4a900aRCRD) · [Anexo 9.427](https://sede.madrid.es/UnidadesDescentralizadas/UrbanismoyVivienda/Vivienda/Plan%20REHABILITA%20MADRID%202021/ficheros/boam%20Plan%20Rehabilita%20Madrid%202021.pdf) · [Anexo 9.514](https://sede.madrid.es/UnidadesDescentralizadas/UrbanismoyVivienda/Vivienda/Plan%20REHABILITA%20MADRID%202021/ficheros/boam9514_3356_RH_2021.pdf) · [Anexo 9.515](https://sede.madrid.es/UnidadesDescentralizadas/UrbanismoyVivienda/Vivienda/PLAN%20REHABILITA%20MADRID%202022/Ficheros/boam9515_3377_RH_2022.pdf)

[Rectificación 9.518](https://sede.madrid.es/UnidadesDescentralizadas/UrbanismoyVivienda/Vivienda/Plan%20REHABILITA%20MADRID%202021/ficheros/Rectificaci%C3%B3n%20error%20Plan%20Rehabilita%20Madrid%202021.pdf) · [BOAM 10.078](https://sede.madrid.es/UnidadesDescentralizadas/ViviendaWeb/PLANREHABILITAMADRID2021/ficheros/BOAM_n%C3%BAm._10.078_4_de_marzo_de_2026.pdf) · [Aviso BOCM 2026](https://www.bocm.es/boletin/CM_Orden_BOCM/2026/03/16/BOCM-20260316-39.PDF) · [Extracto BOCM 36](https://www.bocm.es/boletin/CM_Orden_BOCM/2023/11/22/BOCM-20231122-36.PDF) · [Extracto BOCM 37](https://www.bocm.es/boletin/CM_Orden_BOCM/2023/11/22/BOCM-20231122-37.PDF) · [Catálogo Geoportal](https://geoportal.madrid.es/IDEAM_WBGEOPORTAL/dataset.iam?id=00000009-b145-11ea-a01e-ecb1d753f6e8) · [ArcGIS, capa 34](https://sigma.madrid.es/hosted/rest/services/VIVIENDA/VIV_PLAN_REHABILITA_MADRID/MapServer/34?f=pjson)

## Criterios aplicados

| Nivel documental | Condición |
| --- | --- |
| A | Convocatoria del anexo definitivo, NIF, importe original en céntimos y fecha exacta coinciden con BDNS. El expediente del anexo existe de forma única y utilizable en S23 para esa edición. Se excluyen versiones incompatibles o expedientes disputados entre varias concesiones. |
| B | Existe una fila oficial con convocatoria, NIF y al menos importe o fecha coincidentes. Falta concordancia completa o existe un conflicto. |
| C | Sólo existe coincidencia exploratoria por edición e importe revisado de S23. |
| D | Sin correspondencia demostrada por esta revisión. Incluye convocatorias autonómicas fuera de su alcance. |

El ID interno y código de concesión de BDNS, el código público de convocatoria y el expediente municipal se guardan por separado. También se conservan la denominación de BDNS, el tipo de beneficiario y la literal de dirección del BOAM, la fecha de concesión BDNS, la de decreto del BOAM y los importes nominal y revisado de cada fuente. El título y las fechas de publicación contextualizan el cotejo. El anexo usa una etiqueta genérica de comunidad, por lo que su denominación aporta poco como clave adicional.

El vínculo documental y la precisión territorial son independientes. El único A usa la dirección explícita del anexo. Se contrastaron municipio, clase y nombre de vía, número y calificador de portal con la dirección del mismo expediente de S23. El índice devolvió una sola versión postal confirmada de tipo portal, con el mismo acceso de S23. Ese acceso tiene una única referencia CP aceptada en el contrato de Plan Rehabilita, que verifica los hashes del índice y del Catastro municipal. Se acredita la parcela de la actuación descrita, sin atribuirle otras actuaciones de la comunidad ni equiparar acceso, edificio y parcela. No se documentó código postal de actuación y no se importaron coordenadas.

Para B, C y D la salida geográfica conserva como máximo el ámbito de convocatoria documentado en S40. Las salidas observadas distinguen parcela, dirección, ámbito y ubicación ausente. El nivel de código postal de actuación requeriría un documento que lo acredite expresamente y queda sin evaluar en este piloto. El módulo conserva el importe BDNS una vez por ID y registra el par confirmado para una futura deduplicación. No suma el importe S23 ni interpreta los importes como pagos u obra ejecutada.

## Métricas

| Indicador | Cohorte 2021 | Inventario S40 revisado |
| --- | ---: | ---: |
| Concesiones | 3 | 7 |
| A / B / C / D | 1 / 2 / 0 / 0 | 1 / 3 / 0 / 3 |
| Correspondencias verificadas | 33,33 % | 14,29 % |
| Direcciones de actuación confirmadas | 1 | 1 |
| Parcelas distintas confirmadas | 1 | 1 |
| Concesiones con sólo ámbito de convocatoria | 2 | 6 |
| Importe nominal localizado | 109.697,66 € | 109.697,66 € |
| Nominal total BDNS | 244.869,06 € | 544.449,67 € |
| Duplicados BDNS–Plan confirmados | 1 | 1 |
| Pendientes o fuera de alcance | 2 | 6 |

Dos pares de 2021 siguen pendientes por diferencias de cuatro y un día entre ambas fechas. El caso contextual de 2022 presenta una diferencia de siete días. No se adoptó una tolerancia de fecha ni se aplicó el importe actualizado del Geoportal como equivalente al importe del decreto. Los tres registros autonómicos no se evaluaron contra anexos de sus propios programas y el D refleja ese alcance. Esta muestra, seleccionada por facilidad de cotejo, no estima cobertura municipal o regional.

## Replay y verificación

La CLI `rehabilita_documental.py` toma un JSON privado indexado por número de boletín, con URL y las líneas selectivas revisadas. Normaliza las filas de los tres anexos conocidos y conserva expediente, datos comparados, procedencia, localizador, hash del registro S23 y decisión del vínculo. El contrato se limita a las disposiciones verificadas. No automatiza la búsqueda ni la descarga de anexos. Las salidas de referencia están bajo `data/processed/territorial_s41/s41_final_02/`. `metricas.json` contiene sólo agregados y huellas. `vinculos_privados.json` y la captura de extractos están bajo rutas ignoradas por Git. Se repitió la ejecución S41 y ambos JSON coincidieron byte por byte con la referencia.

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.territorial_pilot \
  --input data/raw/territorial_pilot/s40_entrada_revisada.json \
  --replay data/processed/territorial_pilot/s40_captura_01 \
  --run s41_control_s40_nuevo

PYTHONPATH=src .venv/bin/python -m madrid_rehab.rehabilita_documental \
  --anexos data/raw/territorial_s41/capture_01/anexos_extractos.json \
  --control-s40 data/processed/territorial_pilot/s41_control_s40_nuevo \
  --run s41_replay_nuevo

.venv/bin/ruff check src tests
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p test_rehabilita_documental.py -v
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p test_territorial_pilot.py -v
(cd data/deployment && sha256sum -c madrid_rehab_v1_04.sha256)
```

## Viabilidad y sesión 42

El recorrido completo se puede reproducir para expedientes con una fila definitiva completa y un vínculo postal y catastral inequívoco. El acceso al documento original y las diferencias de fecha limitan la ampliación. La sesión 42 debería obtener por vía oficial los PDF íntegros de 9.427 y 9.514, conservar sus hashes y reconstruir la secuencia de decreto, rectificación, alta BDNS y minoraciones para los dos B de 2021. Si la evidencia resuelve esas diferencias, revisar hasta diez concesiones adicionales del mismo anexo y medir el porcentaje confirmado en cada paso. Antes de llevar la atribución a una ficha pública, revisar las condiciones específicas de reutilización y el tratamiento de los identificadores del anexo.
