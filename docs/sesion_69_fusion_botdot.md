# Sesión 69 · Fusión privada del ZIP de BOTDOT

El original se leyó desde Descargas de Windows. El ZIP de 166.764.224 bytes tiene SHA-256 `84d0bb75e25a8e596166bde180a74241a3e798982e8b1f79c5879e3e58ec661a`. El motor S67 verificó los CRC durante la lectura y conservó 645 miembros y 1.128.538.237 bytes expandidos por hash. De las 48 entradas del inventario de BOTDOT, 45 pudieron verificar su ZIP por hash y tamaño y tres designaban contenidos equivalentes dentro de otro ZIP.

Se partió de una copia consistente de S66. Los seis lotes históricos de Fusión Local se conservaron con referencia al cotejo S67. La copia provincial del 8 de diciembre se leyó en modo de solo lectura y quedó separada. Una coincidencia de código CEEE con S13 o S66 acredita identidad de registro, mientras que los valores de la copia histórica siguen en su origen. No se ejecutó código del paquete.

La fusión admite perfiles con evidencia corporativa, actos documentales y referencias de ubicación. El cotejo profesional conserva municipio de sede cuando consta, deja como revisión los alias no corroborados y mantiene las obras separadas de la sede. Las obligaciones ITE/IEE se mantienen como estado publicado. Una coincidencia exacta de portal concilia su identificador. Las coordenadas conservan el origen del paquete y no implican validación espacial independiente de la obra o del edificio.

Los registros de cierre se encuentran en `reports/session_69`. `row_reconciliation.csv` presenta el balance por recurso y la base mantiene localizadores por fila. `pending_resources.csv` conserva la relación de recursos sin admisión semántica completa. El porcentaje semántico usa las ocurrencias estructuradas contabilizadas e incluye enriquecimientos e identificadores territoriales, con independencia de que hayan generado una entidad. La preservación por hash se mide sobre los miembros capturados. Los formatos que contienen código se conservan inertes.

## Resultados

| Indicador | S65 | S66 | S69 | Delta S66–S69 |
| --- | ---: | ---: | ---: | ---: |
| Administradores | 930 | 1.025 | 1.153 | +128 |
| Rehabilitadores | 791 | 909 | 1.342 | +433 |
| Auxiliares | 376 | 651 | 651 | 0 |
| Comunidades NIF H | 5.685 | 5.848 | 5.848 | 0 |
| Eventos canónicos de ayuda | 5.792 | 5.872 | 5.872 | 0 |
| Concesiones canónicas BDNS | 2.428 | 2.508 | 2.508 | 0 |
| Valores distintos de canal por identidad y tipo | 3.228 | 3.505 | 5.284 | +1.779 |

Se enriquecieron 293 administradores y 151 rehabilitadores que ya existían en S66. La cola conserva 395 ocurrencias profesionales con identidad en revisión. La admisión documental añadió 11.928 obligaciones ITE/IEE, 31 licencias y 21 actos de ayuda. Estos últimos se desglosan en 17 propuestas y cuatro concesiones documentales. No se promovieron a nuevas concesiones canónicas. También se agregó una nueva ocurrencia a un documento ya reconocido durante la fusión.

La capa territorial conserva 21.317 referencias NDP y 4.802 INSPIRE AD con identificador cotejado y coordenadas declaradas. Su incorporación no crea obras, inmuebles ni certificados. En la copia histórica, 1.108.173 filas de CEEE coinciden por código con S13 o S66. Los campos históricos siguen accesibles en el original.

Se contabilizaron 2.727.356 ocurrencias estructuradas, de las que 764.860 pertenecen a los 460 recursos perfilados por S67. La interpretación semántica S69 cubre 39.678 ocurrencias, el 1,45 % del total y el 5,19 % del carril activo. Se preservó el 100 % de los 645 miembros por hash. Son denominadores distintos. Un código histórico coincidente, una vista o un original conservado no se cuentan como nueva admisión.

La fusión semántica queda parcial. Siguen en revisión la equivalencia de representaciones del parque RC14, los agregados CEEE, los cruces evento–portal y el cotejo de las tablas históricas restantes. La cola distingue estos casos de los actos con fase o procedencia todavía insuficiente. Los formatos ejecutables están conservados e inertes.

El diagnóstico muestra evidencia ITE/IEE en tres municipios adicionales del universo comparado. Las claves RC14 pendientes bajan de 30.727 a 30.709. Los rehabilitadores sin canal pasan de 571 a 567. Los administradores sin canal permanecen en 388. Los actos sin NDP verificado pasan de 8.051 a 8.082 por el aumento del universo de actos. Las referencias comunitarias sin H y el número de municipios sin evidencia integrada de ayudas permanecen iguales.

## Validación final

La base maestra es `data/private/session_69/master_session69.sqlite`. SQLite devolvió `ok` tras corregir la interpretación de las 17 propuestas. El control de claves foráneas devolvió cero infracciones. Se cotejaron las 116 tablas de S66 y se acreditó la conservación de sus filas. El replay produjo cero altas. Se pasaron 17 pruebas focalizadas y Ruff. El reinicio recuperó los checkpoints de la copia de trabajo.

## Reproducción local

Desde la raíz del repositorio y sobre un destino S69 nuevo:

```bash
export PYTHONPATH=src
ZIP=/ruta/a/Descargas/Madrid_Rehab_Paquete_Unico_para_Codex_2026-12-12.zip
.venv/bin/python -m madrid_rehab.session69 --prepare "$ZIP"
.venv/bin/python -m madrid_rehab.session69
.venv/bin/python -m madrid_rehab.session69_reporting
.venv/bin/python -m madrid_rehab.session69 --gaps-after
.venv/bin/ruff check src/madrid_rehab/session69*.py tests/test_session69.py
.venv/bin/python -m unittest discover -s tests -p 'test_session6[789]*.py' -v
```

La fusión usa transacciones y checkpoints. Mantener el almacén por hash junto a las bases que lo referencian. Los informes S69 y la base son privados. El diagnóstico se ejecuta después de pasar los controles y promover la copia.
