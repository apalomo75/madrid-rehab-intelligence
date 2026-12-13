# Sesión 68 · Ingesta multifamilia y diagnóstico de carencias

S66 sigue siendo la base de referencia. El diagnóstico abre SQLite en modo de solo lectura y escribe los informes y la cola en un directorio aparte. La medición del 9 de diciembre de 2026 se generó sin búsquedas web, descargas ni agentes. Las pruebas de ingesta usan bases pequeñas aisladas.

## Entradas admitidas

El motor ZIP de S67 conserva todos los bytes y las ocurrencias. Para activar un adaptador, `--sources` debe proporcionar un manifiesto externo aprobado por SHA-256 del miembro. El manifiesto declara `adapter`, URL y condiciones de reutilización. Los adaptadores documentales esperan JSONL normalizado con `kind`, `key`, `status`, los campos publicados `name`, `nif`, `municipality`, `address`, `case_id`, `date` cuando existan, y `payload` como objeto. La clave debe identificar el acto o registro en su espacio de nombres. La fase se conserva como estado.

| Adaptador | Qué integra |
| --- | --- |
| `professionals_v1` | Fichas y canales publicados, con el reconciliador S67 y los controles de identidad existentes. |
| `communities_v1` | Referencias con y sin NIF H. La fuente oficial y el dígito de control permiten admitir una identidad. Una evolución documental del mismo editor puede resolver una referencia si coinciden clave, expediente, nombre, municipio y dirección publicados. Se guarda la versión anterior. |
| `grants_v1` | Solicitudes, propuestas, concesiones, pagos, exclusiones, renuncias, anulaciones, modificaciones, convocatorias y obras publicadas. Una concesión SNPSAP entra al censo por el carril S66 con SB y campos verificables. En esta versión la nueva alta automática requiere beneficiario comunitario H explícito. |
| `inspections_v1` | Obligaciones, calendarios, inspecciones y resultados, con una lista explícita de estados y la fuente oficial. |
| `territory_v1` | CEEE, INSPIRE AD, RC14, parcela, portal, dirección y edificio como evidencias de tipo separado. CEEE e INSPIRE AD cotajan sus claves literales con el universo S65. RC14 requiere ámbito oficial y conserva la referencia de parcela. |
| `administrative_v1` | Licencias, declaraciones, contratos, órdenes, ocupación, actuaciones, BORME, CAE y ámbitos, como observaciones documentales. No promueve automáticamente una empresa ni una obra canónica a partir de esos actos. |

Un conflicto de importe, identificador o estado queda en la ocurrencia de procedencia para revisión. Importar otro acto del mismo expediente requiere su propia clave. Guardar un RC14, un certificado o un identificador de dirección no acredita por sí solo un edificio, una vivienda ni un enlace físico. El PDF, DOCX y XLS antiguo siguen a la espera de un lector autorizado. Los adaptadores no adivinan columnas o fases.

## Diagnóstico real y alcance

- Profesionales sin canal publicado: **388 de 1.025 administradores**, **571 de 909 rehabilitadores** y **164 de 651 auxiliares**. Los CSV privados separan personas y despachos, fecha del canal, sede, fuente, especialidad, territorio declarado y posibles conflictos.
- S66 contiene **5.848 comunidades H**, **5.872 eventos canónicos de ayuda** y **2.508 IDs BDNS**. En las referencias comunitarias comparadas de S65–S66 hay **5.836 claves o referencias sin H vinculable**, **5.796** con literal de dirección numerada y expediente. Hay **174** enlaces candidatos comunitarios de S66. Los destinos de esa cola no se adjuntan a campañas externas.
- El planificador incluye **179 municipios**. En los carriles comparados faltan observaciones integradas de ayudas para **94 municipios** y de ITE/IEE para **160**. La matriz registra observaciones documentales, no ayudas únicas ni un porcentaje de cobertura real. Las búsquedas sin resultados, restricciones y búsquedas parciales requieren metadatos explícitos. La ausencia de registro se muestra como cobertura no determinada.
- **8.051** observaciones de actuación o actos administrativos carecen de un NDP verificado en los enlaces comparados. En **43** falta además un literal de dirección. La métrica NDP no excluye la posibilidad de otras evidencias territoriales. Los **30.727 RC14** y **2.357 INSPIRE AD** pendientes se refieren al inventario de claves S65, con cotejos de S66.
- En **863.089** códigos CEEE S66 se observaron **11.668** sin dirección publicada y **11.776** sin literal catastral publicado. Son magnitudes de certificados, no de inmuebles. El informe de Madrid separa distrito y barrio únicamente cuando el código está publicado.
- El registro incluye **16 entradas pendientes, restringidas o de conciliación** de S65–S66 y **30 capturas S66 sin ocurrencias nuevas**. Algunas capturas ya estaban cotejadas. Se conservan estados separados, sin deducir que 30 fuentes quedaron sin procesar.

El ranking usa los cinco pesos modificables de `config/gap_weights_session68.json`. La puntuación de volumen es `min(registros / volume_cap, 1)`. Se conservan el recuento y la unidad originales. Los factores sin estimación no se valoran y el peso se redistribuye entre los conocidos. Los niveles restantes están explícitos en las reglas y representan prioridades operativas, no diagnósticos de rehabilitación. El ranking provincial no suma las mismas prioridades por municipio. Puede ordenarse por volumen, utilidad, evidencia, facilidad o automatización.

## Uso local

```bash
export PYTHONPATH=src
BASE=data/private/session_66/master_session66.sqlite
OUT=data/private/session_68/work_nuevo.sqlite

.venv/bin/python -m madrid_rehab.gap_analysis summary --base "$BASE"
.venv/bin/python -m madrid_rehab.gap_analysis analyze --base "$BASE" --output reports/session_68
.venv/bin/python -m madrid_rehab.gap_analysis rank --base "$BASE" --top 30 --sort volume
.venv/bin/python -m madrid_rehab.gap_analysis campaign --base "$BASE" --type municipal_ite_iee --output reports/session_68/campana_nueva

.venv/bin/python -m madrid_rehab.acquisition inspect data/private/incoming/resultado.zip
.venv/bin/python -m madrid_rehab.acquisition plan data/private/incoming/resultado.zip --base "$BASE" --sources fuentes_revisadas.json
.venv/bin/python -m madrid_rehab.acquisition import data/private/incoming/resultado.zip --base "$BASE" --output "$OUT" --sources fuentes_revisadas.json --gaps-output reports/session_68
.venv/bin/python -m madrid_rehab.acquisition verify "$OUT"
.venv/bin/python -m madrid_rehab.acquisition report "$OUT"
.venv/bin/python -m madrid_rehab.gap_analysis compare --before "$BASE" --after "$OUT"
```

Antes de entregar una campaña a BOTDOT se revisa el manifiesto y se comparte únicamente el ZIP exportable. La campaña real `botdot_ite_iee.zip` incluye **158 objetivos** sin contactos, domicilios ni identificadores personales. Son municipios y períodos sugeridos, no investigaciones realizadas. El ledger reserva los objetivos exportados para evitar repetir el mismo lote con el mismo ledger. Las referencias comunitarias privadas permanecen en la cola local. La exportación profesional exige una identidad corporativa en una fuente municipal con CC BY 4.0 explícita.

`--gaps-output` comprueba deltas tras un lote confirmado. Recalcula la parte profesional si cambió evidencia profesional, y utiliza conteos SQL y resoluciones documentales verificadas para los lotes documentales. Registra el resultado por identificador de ejecución. Una mención sin canal o sin prueba de identidad conserva la tarea abierta. Para rehacer la clasificación global se usa `analyze`. Identificar interrupciones históricas de un programa requiere períodos publicados; años en blanco y referencias que comparten editor no se convierten en hechos ni en coberturas completas.

## Validación y límites

La prueba aislada añadió un correo a un rehabilitador y detectó el cierre del gap de contacto, con otros campos todavía pendientes. Una mención sin aprobación dejó abierta la tarea de otra entidad. El replay produjo cero altas y mantuvo la huella de la base de trabajo. Las pruebas incluyen, además, un mismo expediente comunitario resuelto por NIF H publicado, una concesión SB, un pago documental, un conflicto, ITE, CEEE, RC14, fuente no investigada, relación candidata y campaña vacía.

La integración automática opera sobre el esquema normalizado revisado. Quedan pendientes adaptadores de los formatos brutos de nuevas fuentes y un denominador de publicaciones esperadas por programa y año. La cola detecta campos publicados faltantes y vínculos no acreditados en los carriles comparados; no estima la existencia de ayudas, la vigencia profesional ni el estado de conservación de un inmueble.
