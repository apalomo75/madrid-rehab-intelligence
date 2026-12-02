# Sesión 59 — expansión sistemática y captación territorial

Fecha de comprobación: 2 de diciembre de 2026. La base S58 se conservó; se creó una copia privada S59 y un registro reanudable de búsquedas. No se modificó Streamlit ni la capa pública.

## Resultado ejecutivo

| Indicador | Base S58 | Altas / observaciones S59 | Situación S59 |
|---|---:|---:|---:|
| Perfiles administrador canónicos | 95 | 0 promovidos | 95 |
| Despachos canónicos (`administrator_desk`) | 86 | 61 prospectos de despacho nuevos | 86 canónicos + 61 prospectos |
| Profesional individual administrador | — | 1 | Conservado aparte del censo de despachos |
| Perfiles de administrador con canal público nuevo | — | 62 | 59 A, 2 B y 1 D; todos con web, 59 teléfono y 48 email |
| Rehabilitadores canónicos | 63 | 0 promovidos | 63 |
| Empresas candidatas por contratos residenciales públicos | — | 6 | 4 adjudicatarias de obras y 2 firmas técnicas; ninguna con contacto incorporado |
| Comunidades NIF H canónicas | 2.686 | 7 candidatas nuevas + 1 caso de identidad dudosa | 2.686 canónicas; candidatas separadas |
| Beneficiarios H en listas de ayudas residenciales | 1.636 identificadores únicos observados en S58 | 627 filas de dos listas, 626 NIF únicos | 1.645 NIF únicos acumulados; crecimiento neto 9 frente a las listas anteriores |
| Concesiones BDNS canónicas | 2.428 | 0 | 2.428 |
| Eventos administrativos consolidados | 5.054 | 0 | 5.054 |
| Observaciones nuevas de listas oficiales de beneficiarios | — | 627 | No son concesiones BDNS nuevas ni acreditan pagos u obras terminadas |
| Referencias de contratos de rehabilitación y apoyo técnico | — | 16 | Adjudicación/contrato; ninguna se marca como obra ejecutada |

“Perfil administrador” y “despacho” no son la misma unidad. De las 62 fichas comerciales nuevas, 61 son despachos distinguibles y una es un profesional individual. Se identificaron dos coincidencias exactas de dominio con S58; una de esas filas tenía nivel X y se excluyó. La cifra centralizada aplica la deduplicación sobre S58 y los tres lotes, no suma directamente los contadores declarados por cada agente.

## Administradores y cobertura

Los lotes de Madrid capital, norte/oeste y sur/Corredor del Henares aportaron 64 filas originales; tras quitar coincidencias exactas y nivel X quedaron 62 perfiles comerciales únicos: 61 despachos y un profesional individual. Los canales recuperados son 62 webs, 59 teléfonos y 48 correos profesionales. No se infirió cartera de comunidades. Las áreas de servicio se conservan solo como declaraciones de cada empresa, separadas de la ubicación de oficina.

El barrido dejó **51 búsquedas** en el planificador: 21 consultas distritales en Madrid capital y 30 municipios de la Comunidad. Hay un índice de los 179 municipios, pero únicamente **31 códigos municipales** figuran como examinados en S59 (Madrid y 30 municipios); los demás permanecen como “no buscados”, nunca como ausencia de profesionales. La búsqueda de los distritos fue parcial a nivel de barrio. En los registros de Madrid capital se identificaron 27 despachos y un profesional individual; el agente documentó 26 oficinas/localizaciones y 10 declaraciones de área de servicio. No se asignó distrito por código postal.

El resumen por municipio está en `reports/session_59/municipality_search_coverage.csv`. Los municipios con más perfiles nuevos con localidad de oficina registrada fueron Madrid (28 perfiles), Tres Cantos (5), Fuenlabrada (4) y, con dos cada uno, Alcalá de Henares, Arganda del Rey, Leganés, Majadahonda, Parla, Pinto, Pozuelo, Las Rozas y San Sebastián de los Reyes. Estos recuentos son perfiles/localidades observadas, no un censo de oficinas ni un recuento de administradores que prestan servicio. Las declaraciones de cobertura se muestran en columna separada.

Las cifras brutas de resultados de buscador no son comparables entre lotes: el lote capital no pudo medirlas consistentemente; el norte anotó 74 resultados brutos y 39 menciones de posibles altas por municipio, con repetición de servicios entre zonas; el sur anotó 65 resultados observados y 17 despachos netos. El planificador conserva el volumen como desconocido cuando no fue medido, en lugar de registrar cero.

## Empresas rehabilitadoras y contratación

Se procesaron los tres XLSX municipales ya capturados (2024, 2025 y 2026), un total de **6.264 filas**. El filtro por titular EMVS y objeto residencial/ERRP identificó 16 observaciones nuevas, con seis CIF empresariales distintos: cuatro contratistas ligados a contratos de rehabilitación residencial pública y dos proveedores técnicos de seguridad/control de calidad. Ocho referencias son contratos de obra residenciales y ocho servicios técnicos asociados a obras ERRP. Los datos no prueban obras iniciadas o finalizadas, ni especialidad en comunidades privadas; las seis empresas quedan como candidatos C, sin teléfonos ni correos añadidos.

Las 89 reformas individualizadas de viviendas de 2026 ya presentes en S58 no se volvieron a importar. Tampoco se fusionaron UTEs con sus empresas miembros.

## Comunidades, ayudas y solapamientos

Se procesaron dos listados autonómicos oficiales de 2019: 340 filas brutas, de las que 303 tenían NIF H y quedaron como nuevas observaciones de beneficiarios. Los 303 NIF ya estaban en el censo comunitario S58; por tanto, el alta de comunidades fue cero. Las otras 37 filas no se reclasificaron como comunidades H.

El listado autonómico de accesibilidad/conservación 2021 contiene 324 expedientes únicos con NIF H, direcciones e importes publicados. 316 NIF ya estaban en el censo S58; quedan siete identidades con NIF H como candidatas de comunidad y una con sufijo que colisiona con el NIF base de una comunidad existente. Esta última permanece en revisión. Las dos fuentes aportan 627 observaciones de beneficiario, 626 NIF H distintos y nueve identificadores de beneficiario que no aparecían en las tablas anteriores de ayudas. Se incorporaron como observaciones con procedencia, no como 627 concesiones BDNS canónicas. En el listado de 2021, la fecha de expediente completo no se interpreta como fecha de concesión; pago y estado de obra no están verificados.

Se cotejaron además 56 filas de certificados ERRP de Torrejón (fases I y II) y 403 expedientes de accesibilidad autonómica 2022. Los 459 registros ya constaban en S58 y el lote neto fue cero. No se repitieron consultas masivas BDNS.

## Sistema de adquisición reproducible

Se añadió `src/madrid_rehab/session59_acquisition.py`, con:

- Catálogo de fuentes y estado (productiva, parcial, bloqueada, autorización requerida, etc.).
- Lotes identificados por fuente, categoría, municipio/área y consulta.
- Checkpoints reanudables y prohibición de repetir búsquedas terminales sin motivo explícito.
- Registro de búsquedas con cero resultados y mediciones desconocidas sin confundirlas.
- Observaciones con procedencia, evidencia y deduplicación automática solo por CIF o dominio exacto.
- Índice validado de los 179 municipios, sin marcar los no consultados como examinados.

La copia del tracker `data/private/session_59/acquisition_tracker_session59_v2.sqlite` contiene 179 municipios, ocho fuentes y 51 lotes completados; se mantuvo el primer archivo de inicialización anterior. El maestro `data/private/session_59/master_session59.sqlite` incorpora además tablas `session59_entity_observation`, `session59_grant_observation`, `session59_contract_observation` y `session59_community_candidate`, manteniendo las entidades canónicas S58 intactas.

## Productividad y fuentes pendientes

La mayor productividad comercial vino de páginas empresariales de primera parte encontradas mediante búsquedas territoriales: 61 nuevos despachos y un profesional, todos con al menos un canal. El registro municipal de locales no se volvió a reprocesar, porque ya se había explorado en S48/S49 y su rótulo no confirma por sí solo administración de fincas. El CSV ordena las diez líneas por observaciones/entidades añadidas; las listas de ayudas y los profesionales son unidades distintas, por lo que sus volúmenes no son directamente comparables.

Los listados CM 2021 aportaron la mayor cantidad de nuevos candidatos comunitarios (siete) y nueve NIF nuevos a la unión de beneficiarios observados; los listados 2019 aportaron 303 antecedentes de ayudas de comunidades ya conocidas. El fichero de contratación aportó seis empresas identificadas pero ningún contacto.

Siguen pendientes de permiso/condiciones de acceso:

- **CAFMadrid:** usar exportación/API solo si existe documentación o autorización de reutilización. Enlace: https://cafmadrid.es/su-administrador-esta-colegiado/
- **PresidenteDeLaComunidad:** el volumen declarado (3.432 entradas en 98 municipios) no demuestra 3.432 despachos únicos; solicitar exportación autorizada/condiciones. Enlace: https://www.presidentedelacomunidad.es/administradores-fincas/madrid
- **Brekiadata:** solicitar muestra y licencia de uso interno; no se compró ni se creó cuenta. Enlace: https://www.brekiadata.com/actividad/administradores-de-fincas/
- **Listados PDF CM 2019/2021:** se mantienen privados hasta aclarar reutilización y redistribución.
- **Contactos de webs empresariales:** publicados para contacto profesional, pero no se publicarán externamente hasta revisar condiciones y finalidad.

## Validación

- Base S58 original: sin modificaciones.
- S59: `PRAGMA integrity_check = ok`; `foreign_key_check` devuelve cero errores.
- Recuentos S59: 707 filas estructuradas de adquisición, 627 observaciones de ayuda, 16 referencias contractuales, 8 candidatos NIF comunitarios (7 nuevos + 1 revisión), 51 lotes de búsqueda y 179 municipios indexados.
- Ruff: correcto en los módulos S59.
- Pruebas focalizadas S59: 6 correctas; regresión S57/S58: 6 correctas.
- No se ejecutaron Streamlit ni Playwright.

## Próxima prioridad S60

1. Continuar los **149 municipios sin búsqueda S59**, empezando por los municipios metropolitanos con parque residencial y actividad observada, manteniendo separadas oficina y servicio.
2. Solicitar manualmente condiciones de exportación a CAFMadrid, PresidenteDeLaComunidad y Brekiadata; un fichero autorizado podría superar ampliamente las altas de búsquedas web individuales.
3. Revisar la licencia de los listados de 2019/2021 y geocodificar los siete candidatos nuevos únicamente cuando haya una dirección y cruce documental defendible.
4. Procesar otros ejercicios de contratación municipal/autonómica solo tras comprobar que no estén en S58; conservar el estado de adjudicación sin elevarlo a obra finalizada.

## Comandos

Inicializar/actualizar el tracker sin marcar municipios como buscados:

```bash
PYTHONPATH=src .venv/bin/python - <<'PY'
from madrid_rehab.session59_acquisition import seed_session_tracker
print(seed_session_tracker(
    "data/private/session_59/acquisition_tracker_session59_v2.sqlite",
    "reports/session_58/municipality_coverage.csv",
    "2026-12-02",
))
PY
```

Consolidación reproducible (solo si el destino no existe):

```bash
PYTHONPATH=src .venv/bin/python - <<'PY'
from madrid_rehab.session59_master import consolidate
print(consolidate())
PY
```

Reportes privados reproducibles:

```bash
PYTHONPATH=src .venv/bin/python - <<'PY'
from pathlib import Path
from madrid_rehab.session59_reports import generate_reports
print(generate_reports(
    Path("data/private/session_58/master_session58.sqlite"),
    Path("data/private/session_59/master_session59.sqlite"),
    Path("data/private/session_59/acquisition"),
    Path("reports/session_58/municipality_coverage.csv"),
    Path("reports/session_59"),
))
PY
```

Los CSV privados con nombres, teléfonos, emails y direcciones están bajo `reports/`, excluidos de Git por `.gitignore`. No se hizo commit, push ni publicación.
