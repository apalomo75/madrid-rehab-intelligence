# Sesión 48 · Censo de administradores de fincas

## Resultado

Se amplió aditivamente el inventario privado S47 de **52 a 62 despachos únicos** (+10; +19,2 %). Se añadieron **11 oficinas** pertenecientes a esos 10 despachos. Cada alta nueva tiene web, teléfono y correo profesional publicados en una página propia. Dos CIF empresariales quedaron confirmados en esas páginas; cinco entidades tienen forma societaria confirmada y cinco perfiles permanecen como persona/práctica individual o forma jurídica no clasificada. Se registraron por separado cuatro personas con vínculo profesional explícito; no se confundieron colegiación, persona y sociedad.

La copia integrada es `data/private/session_48/master_03.sqlite` (modo 0600). El informe reproducible completo, incluido el desglose de los **179 municipios**, está en `reports/session_48/quality_02.json`. Los archivos anteriores `master_02.sqlite` y `quality_01.json` se conservan; `quality_02.json` refleja la corrección que mantiene la oficina heredada S47 cuya dirección no permite normalizar calle y número.

| Indicador | S47 | S48 | Variación |
|---|---:|---:|---:|
| Despachos administradores | 52 | **62** | **+10** |
| Oficinas registradas | 51 pares dirección/CP | **62** | **+11** |
| Administradores con web | 52 | **62** | +10 |
| Con teléfono profesional | 51 | **61** | +10 |
| Con correo profesional | 45 | **55** | +10 |
| Municipios con oficina observada | 26 | **26** | 0 |
| Municipios con servicio municipal declarado | 31 | **31** | 0 |
| Municipios con oficina o servicio específico | 36 | **36** | 0 |
| Barrios con evidencia de oficina o servicio | 22 | **22** | 0 |

Las cifras territoriales son identidades oficiales distintas, no número de oficinas. Las 11 oficinas nuevas están en Madrid (10) y Getafe (1), municipios ya presentes. Siete direcciones de Madrid se pudieron contrastar con barrios/distritos del Censo municipal. No se asignaron coordenadas. Dos empresas declaran actuar en toda la Comunidad/provincia; esa afirmación se conserva como declaración regional y no se expande a 179 relaciones municipales. Dos otras declaraciones se codifican a Madrid municipio, ya cubierto.

## Rendimiento por fuente

| Fuente | Registros obtenidos en S48 | Entidades únicas | Nuevas integradas | Contactos | Restricciones y calidad |
|---|---:|---:|---:|---|---|
| Censo de locales de Madrid, candidatos locales S47 + páginas propias | 10 perfiles cotejados con 10 IDs locales; 11 oficinas declaradas | 10 despachos tras comparación con 52 perfiles S47 | **10** | 10 webs, teléfonos y correos | Datos del Censo ya capturados en S47, 225.975 filas de actividad examinadas y 120 candidatos; no se descargó de nuevo. Licencia CC BY 4.0 para el Censo; contacto/servicios se verificaron en páginas de primera parte. Solo aporta candidatos en Madrid capital. |
| PresidenteDeLaComunidad | 0 descargados | 0 auditados como empresas únicas | 0 | No incorporados | El sitio declara 3.432 entradas en 98 municipios y marca 2.656 como colegiados/verificados según su propio directorio (no verificado independientemente aquí). La paginación/fichas mezclan personas y despachos; no hay exportación/API licenciada identificada. Su aviso reserva derechos de explotación. Los 3.432 no se interpretan como empresas únicas ni como censo. |
| Brekiadata | 0 | 0 | 0 | Muestra pública enmascarada; no incorporada | La página consultada declara 1.050 entradas para Madrid (el resumen inicial de S48 indicaba 1.037), actualización 29-10-2026 y entrega nacional Excel por correo; el precio nacional publicado es 61,11 € IVA incluido y el precio Madrid cambia al seleccionar el ámbito. Las condiciones restringen copiar/crear ficheros derivados sin autorización escrita. No se compró ni se creó cuenta. |
| CAFMadrid / CGCAFE | 0 | 0 | 0 | No incorporados | Buscador individual por CP, población, provincia, nombre o número de colegiado; la persona colegiada no equivale automáticamente a sociedad/despacho. No se encontró exportación o API pública; el aviso limita copia/extracción sustancial sin autorización. |
| Candidatos municipales adicionales, asociaciones y otros directorios | 0 | 0 | 0 | No incorporados | Las fuentes revisadas no proporcionaron un conjunto abierto, estructurado, reutilizable y provincial. Los resultados sin evidencia propia vigente se dejaron fuera. |

Los diez despachos integrados proceden del subconjunto de candidatos del Censo municipal que se reutilizó y verificó con sus propias webs: Heredero, Ortiz Ginestal, Gestoría Núñez, Arissa Asesoría, SAAF, Alfear & Zapata, MAG Administración, Gómez & Moreno, AGA Antonaya y Administración AMG. Los enlaces de contacto y procedencia por campo se preservan en las observaciones privadas de la base; no se adjunta una exportación de contactos en este informe.

## Deduplicación, cobertura y cautelas

- No se confirmó ningún duplicado por dominio web o CIF. Los diez dominios nuevos son distintos de los 52 previos.
- Se conservaron **22 coincidencias débiles de nombre** como candidatos a revisión, sin fusionar registros. Una similitud textual no demuestra identidad.
- Se conservó un candidato de oficina secundaria de Gómez & Moreno, pero se excluyó del total confirmado: sus páginas propias publican números de planta/oficina distintos para la segunda ubicación.
- La ubicación de una oficina no se interpreta como servicio en el municipio ni en su barrio. No se vinculó ningún despacho con una comunidad administrada.
- Los 179 municipios están enumerados en el informe JSON. Actualmente 153 no tienen una oficina observada; este dato describe el inventario, no ausencia real de administradores en esos municipios.
- Los totales de contactos en la nueva copia son 61 teléfonos, 55 correos y 62 webs, frente a 51, 45 y 52 en la medición S47 comparable.
- No se modificaron comunidades, rehabilitadores, ayudas, BDNS ni interfaz.

## Fuentes de mayor potencial y bloqueos

1. **CAFMadrid/CGCAFE:** solicitar una entrega estructurada o autorización de uso con campos, cobertura, periodicidad y alcance de reutilización definidos. Sería el camino más directo para confirmar colegiación; hace falta separar colegiado, despacho y sociedad.
2. **PresidenteDeLaComunidad:** solicitar al titular una exportación autorizada o licencia. Sus cifras publicadas ofrecen una posible fuente de descubrimiento provincial, pero deben medirse personas frente a empresas, duplicados y actualidad antes de estimar rendimiento.
3. **Brekiadata:** evaluar solo mediante una licencia escrita que permita el almacenamiento y deduplicación interna previstos. No comprar ni importar bajo los términos públicos revisados, que limitan la creación de ficheros derivados.
4. **Datos abiertos municipales:** continuar buscando CSV/API de licencias/actividades económicas por municipio y epígrafes pertinentes; el Censo de Madrid solo cubre la capital y su actividad declarada no prueba que cada local administre comunidades.
5. **Webs propias:** útiles para enriquecer candidatos e identificar áreas de servicio explícitas, pero revisión manual no produce por sí sola un censo provincial exhaustivo.

No se contactó con proveedores o empresas ni se solicitaron permisos durante esta sesión. El bloqueo para llegar a cientos/miles no es técnico: las fuentes con cifras provinciales no ofrecían una vía de extracción masiva y reutilización confirmada dentro de las restricciones establecidas.

## Archivos y validación

- `src/madrid_rehab/session48_admins.py`: importador local, normalización, deduplicación conservadora, relación de oficinas/servicios y creación de una copia de la base S47.
- `tests/test_session48_admins.py`: prueba focalizada de identidad de oficina, importación repetible, recuentos, integridad SQLite y no modificación de la base origen.
- `data/private/session_48/administrators.json`: lote privado de observaciones; queda ignorado por Git.
- `data/private/session_48/master_03.sqlite`: copia privada nueva; queda ignorada por Git.
- `reports/session_48/quality_02.json`: métricas reproducibles, cobertura municipal, hashes de entradas y validaciones.

Validación realizada: 2 pruebas focalizadas pasaron; Ruff `check` pasó sobre el módulo y prueba; Ruff `format` aplicado; `PRAGMA quick_check=ok`, cero violaciones de claves foráneas, dominios únicos para las diez altas y hash de la base S47 idéntico antes/después de la prueba de reconstrucción. `git check-ignore` confirmó que tanto el lote personal como la SQLite privada están bajo `data/` ignorada. No se ejecutó Streamlit ni Playwright.

Comando para reconstruir a rutas nuevas (offline, sin búsquedas ni adquisiciones):

```bash
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session48_admins \
  --output data/private/session_48/master_replay_N.sqlite \
  --report reports/session_48/quality_replay_N.json
```

El siguiente incremento sustancial requiere una exportación/licencia autorizada de CAFMadrid/CGCAFE o PresidenteDeLaComunidad, o una licencia que permita el uso interno previsto de Brekiadata. Una vez disponible, el siguiente proceso es importar el lote con sus IDs originales, deduplicar por CIF/dominio y dejar nombres/direcciones ambiguos como revisión, luego medir cobertura por los 179 municipios y enriquecer áreas de servicio con evidencia propia.
