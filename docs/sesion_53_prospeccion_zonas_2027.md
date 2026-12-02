# Sesión 53 — Prospección comercial territorial 2027

Fecha de corte: 2026-12-02. La integración usa la base privada S51 en modo de solo lectura y las salidas independientes de los agentes de administradores, rehabilitadores y comunidades. No se consultó BDNS durante esta sesión y no se modificó Streamlit.

## Resultado consolidado

Se creó `data/private/session_53/master_session53.sqlite` como copia nueva de S51. Se preservaron las bases anteriores. La base resultante contiene 79 perfiles profesionales de administrador (70 S51 + 9) y 60 perfiles de contratista/rehabilitador (57 + 3); contiene 71 entidades normalizadas `administrator_desk` (62 S51 + 9). Las unidades no son equivalentes: en S51 había 70 filas de perfil con rol administrador y 62 despachos normalizados.

De los 9 perfiles nuevos de administrador, los 9 tienen identidad empresarial verificada para la incorporación privada. Siete cuentan con al menos una relación territorial respaldada (oficina publicada o servicio declarado); suman 8 relaciones despacho–zona porque Gestiones Quevedo declara servicio en Valverde y Pilar. Dos negocios adicionales (Donate y fincAsley) tienen evidencia territorial candidata, no acreditan todavía presencia/servicio en la zona indicada. Contacto publicado entre los 9: web 9/9, teléfono 8/9 y correo profesional 8/9. Las direcciones no se geocodificaron por proximidad.

Los 3 rehabilitadores nuevos son KALAM (San Cristóbal), SIR Group (Fontarrón) y Edgar y Jhonatan Grupo SL (Vinateros). La evidencia de obra no tiene el mismo alcance: KALAM publica una intervención de gran escala en San Cristóbal, sin fecha de terminación por portal; SIR comunica inicio en Arroyo Fontarrón 135; Edgar y Jhonatan muestra Camino de Vinateros 152 en su portafolio, sin fecha/estado. No hay certificado independiente de finalización para esos tres trabajos.

Se identificaron 80 NIF comunitarios ya existentes en S51 con parcela confirmada asignada a uno de los barrios oficiales incluidos: Pinar del Rey 31, Aluche 29, San Cristóbal 5, Valverde 5, Vinateros 4, Fontarrón 3, Orcasitas 2, Amposta 1 y Pilar 0. En 18 casos existe el mismo identificador canónico BDNS enlazado documentalmente al NIF de comunidad y a esa parcela: Aluche 8, Pinar del Rey 8 y San Cristóbal 2. Son vínculos concesión–beneficiario–parcela, no prueba de pago ni de obra terminada. Las comunidades son hallazgos de S51, no altas nuevas S53.

No se encontraron relaciones confirmadas administrador–comunidad. Tampoco se asignaron comunidades de barrio a los perímetros especiales de Puerto Chico o Poblado Dirigido de Fuencarral-Santa Ana: falta un cruce de sus polígonos exactos.

## Ficha territorial resumida

| Zona | Administradores existentes con evidencia | Nuevos con vínculo territorial respaldado | Nuevos con vínculo candidato | Rehabilitadores | Comunidades con parcela | Concesión BDNS en misma parcela | Actividad/financiación observada |
|---|---:|---:|---:|---|---:|---:|---|
| San Cristóbal de los Ángeles | Gestrad, servicio declarado | 0 | 0 | KALAM, cartera de proyecto residencial | 5 | 2 | 500.000 € asignación anual 2027 para ejecución de convocatoria cerrada; no nuevas solicitudes acreditadas |
| Poblado Dirigido Fuencarral-Santa Ana | 0 identificados | 0 | 0 | EMVS: obra de regeneración urbana, reporte municipal 60% en agosto de 2026; no empresa privada vinculada | No asignables al perímetro | No asignable | 500.000 € asignación 2027 para ejecución de convocatoria cerrada |
| Puerto Chico | 0 identificados | 0 | 0 | Grupo Ureka/GTC: actividad de información y vinculación vecinal mencionada como foco próximo, sin obra privada acreditada; EMVS: regeneración de espacio público iniciada | No asignables al perímetro | No asignable | 500.000 € asignación 2027 para ejecución de convocatoria cerrada |
| Orcasitas | Gestrad, servicio declarado | 0 | Donate: oficina candidata | Renovamos Madrid; reporte secundario habla de bloques finalizados y en curso, sin desglose por bloque | 2 | 0 | Actividad histórica; Plan Transforma cerrado, no es una convocatoria abierta |
| Aluche | Gestrad y Prieto Jimeno, servicio declarado | Cañadas Martínez (servicio declarado y oficina localizada); inmho (oficina localizada) | 0 | Grupo Ureka/GTC: iniciativa y colaboración barrial, no contrato de obra probado | 29 | 8 | Histórico de rehabilitación; la cercanía a Puerto Chico no extiende su perímetro |
| Valverde | Gestrad, servicio declarado | Gestiones Quevedo (servicio declarado) | 0 | Sin obra privada específica identificada | 5 | 0 | Ejecución regional próxima no acredita inclusión en el polígono de Fuencarral |
| Pinar del Rey | Gestrad, servicio declarado | 0 | 0 | Reaviva/La Central es promoción/desarrollo, no obra comunitaria confirmada | 31 | 8 | Actividad histórica; 107 casos Plan Rehabilita y 81 PRTR en S52 son expedientes/fichas, no edificios únicos comparables |
| Pilar | Heredero y Gestrad, servicio declarado | AGISA (oficina), Fincas Barrio El Pilar (oficina), Gestiones Quevedo (servicio), Lamarca (servicio), Méndez Asociados (servicio declarado para el barrio) | 0 | Sin obra privada específica identificada | 0 | 0 | Antigüedad elevada en proxy S52; no demuestra necesidad individual pendiente |
| Amposta | Gestrad, servicio declarado | 0 | 0 | Sin obra privada específica identificada | 1 | 0 | Antigüedad observada en proxy S52 |
| Fontarrón | Gestrad, servicio declarado | 0 | fincAsley: oficina histórica candidata | SIR Group, inicio publicado en Arroyo Fontarrón 135 | 3 | 0 | Antigüedad observada; dirección no prueba que comunidad busque nueva obra |
| Vinateros | Gestrad, servicio declarado | 0 | Lozano & Masipe: identidad/ubicación pendientes de corroborar con fuente primaria | Edgar y Jhonatan: ficha de proyecto en Camino de Vinateros 152, estado/fecha no publicados | 4 | 0 | Antigüedad observada en proxy S52 |

“Existente” significa firma S51 con evidencia territorial para esta zona, no que gestione una comunidad concreta. Gestrad publica “Del Pilar”; su equivalencia con el barrio oficial “Pilar” se conserva como alias pendiente de validación, así que debe tratarse con cautela en la prospección local.

## Financiación y elegibilidad

El análisis S52 documenta para San Cristóbal, Poblado Dirigido de Fuencarral-Santa Ana y Puerto Chico 500.000 € de asignación anual para 2027, en cada caso, para ejecución de una convocatoria cerrada en 2026. La fuente es la orden BOCM de 15-06-2026: https://bocm.es/boletin/CM_Orden_BOCM/2026/06/15/BOCM-20260615-44.PDF. Esta asignación no demuestra saldo restante, pagos, admisión de nuevas solicitudes ni elegibilidad de todo el barrio circundante. No se prorratearon fondos a otros barrios. En S52, el proyecto de presupuesto regional de 112 M€ aún no era presupuesto aprobado y no tenía distribución por barrio; no es financiación comercial asegurada para estas zonas.

Los proxies S52 de objetos residenciales anteriores a 1980 fueron: Amposta 99,75% (393), Fontarrón 99,59% (721), Vinateros 98,35% (179), Pilar 97,55% (558), San Cristóbal 96,98% (417), Aluche 92,52% (1.410), Pinar del Rey 82,41% (1.293), Valverde 61,16% (1.387) y Orcasitas 33,48% (447). Son proxies de antigüedad de objetos observados, no diagnósticos ni prueba de actuaciones pendientes; la cobertura de Catastro/CEEE es parcial. No se ha demostrado saturación en ninguna zona.

## Corrección de calidad territorial

La primera preparación comunitaria asignó por error `Pilar` al código `062`, que corresponde a Cuatro Caminos. Antes de integrar se corrigió a `084`, código oficial de Pilar, y se reconstruyó la base desde una copia limpia de S51. La comprobación reproducible deja cero comunidades asignadas a Pilar en este conjunto y cero registros de Cuatro Caminos incluidos como Pilar. No se modificó la base anterior ni se consultó BDNS.

## Fuentes de prospección y límites

Administradores: páginas oficiales de los despachos y evidencia de servicio/oficina; Gestrad publica zonas de actuación (https://www.grupogestradfincas.com/zonas). Las relaciones de despacho no identifican carteras de comunidades. Fuentes valiosas aún requieren autorización o intervención manual: CAFMadrid (solicitar exportación/licencia), PresidenteDeLaComunidad (solicitar CSV/JSON y derecho de uso interno), Brekiadata (solicitar muestra, procedencia y licencia; no se compró la base). Se conservan además directorios municipales HTML cuya exportación/licencia no está establecida. Acciones y enlaces en `reports/session_53/source_access_register.json`.

Empresas/obras: páginas corporativas KALAM, SIR Group y Edgar y Jhonatan; evidencias de Renovamos Madrid, Grupo Ureka, EMVS Madrid y Reaviva se clasifican por alcance y estado. Licuas/EMVS y actuaciones públicas no se han contado como rehabilitadores privados de edificios. Los registros individuales siguen en el almacenamiento local privado; no se ha verificado autorización de redistribución pública.

## Validación

- Ruff en módulo y test S53: aprobado.
- 3 pruebas focalizadas: aprobadas (mapa Pilar 084; cruce de 80 comunidades sin falso Pilar; integración y controles de base).
- SQLite: `PRAGMA quick_check=ok`; `PRAGMA foreign_key_check` vacío.
- IDs de despachos nuevos: 9; IDs de rehabilitadores nuevos: 3; 6 observaciones candidatas, normalizadas a 3 negocios candidatos; ninguna relación administrador–comunidad.
- BDNS consultada en S53: 0. Sin app, Playwright, regeneración geográfica, commit ni publicación.

## Archivos

- Código: `src/madrid_rehab/session53_prospection.py`; prueba: `tests/test_session53_prospection.py`.
- Base privada: `data/private/session_53/master_session53.sqlite`.
- Prospectos privados y evidencia: `data/private/session_53/prospects.json`, `community_evidence.json`.
- CSV: `reports/session_53/territorial_prospecting_summary.csv`.
- Acceso a fuentes: `reports/session_53/source_access_register.json`.

Próxima comprobación comercial: validar manualmente los límites exactos de las áreas Transforma y la equivalencia “Del Pilar”/Pilar; confirmar si los proyectos KALAM, SIR y Edgar y Jhonatan finalizaron; y obtener acceso autorizado a un listado estructurado de despachos antes de ampliar contactos.
