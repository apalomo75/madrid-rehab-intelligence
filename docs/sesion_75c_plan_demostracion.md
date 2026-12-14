# S75C · Demostración con datos verificables

## Recorrido actual de cinco minutos

1. **Mapa. ¿Dónde hay información?** Abrir Madrid, pulsar la vista municipal y acercarse. Explicar que la densidad representa registros del catálogo. Al acercarse aparecen polígonos y una lista paginada. Una zona vacía no demuestra ausencia de viviendas.
2. **Ficha. ¿Qué sabemos de esta dirección?** Buscar «Casto Plasencia 13», elegir con Intro la referencia 0353229VK4705C y localizar el marcador. Mostrar el único certificado vinculado, de edificio completo, consumo E y fecha registrada 07/06/2026. El marcador es interior, no la entrada física.
3. **Energía. ¿Qué significa el color?** Filtrar por E y volver a todas las parcelas. Comparar la leyenda de letra visible, certificado sin letra publicable y ausencia de vínculo. Ninguna vivienda individual determina la letra general.
4. **Cobertura. ¿Cuánto se conoce en Madrid?** Abrir Cobertura. En 75.2 hay 113.473 parcelas, 51.842 con certificado, 18.953 con certificado de edificio completo y 18.414 con letra visible. Son subconjuntos, no magnitudes sumables. Reproducir con GET /stats?code=28079.
5. **Otro municipio. ¿Qué ocurre si falta dirección?** Seleccionar Leganés y buscar 1522402VK3612S. Mostrar el encuadre, dos certificados, uno completo y letra D. No inventar dirección. La búsqueda postal actualmente cubre solo Madrid.
6. **Fuentes. ¿Cómo se comprueba?** Desplegar las atribuciones de la ficha y abrir Fuentes para distinguir origen, versión y condiciones. Son referencias a los proveedores. No se ofrece descarga de documentos privados.

## Siguientes servicios en orden propuesto

| Orden | Pregunta | Entrega y comprobación de aceptación |
|---|---|---|
| 1 | ¿Qué actuaciones constan en este portal? | Cronología documental en Madrid. Un acto con varios accesos conserva un identificador. Mostrar fecha, precisión, ámbito, estado y fuente. Distinguir obligación ITE, mención y resultado. Exigir permiso por documento |
| 2 | ¿Cómo se compara el parque de dos zonas? | Observatorio de parque y energía por periodo, métrica, denominador y escala. Probar compatibilidad temporal, derechos y supresión de grupos de riesgo |
| 3 | ¿Qué ayudas aplicaban en una fecha? | Calendario de programas con bases, elegibilidad, ámbito y plazos versionados. Separar publicación, concesión y pago. Excluir beneficiarios |
| 4 | ¿Qué inmueble y accesos están relacionados? | Selector de accesos y características constructivas confirmadas. Extender callejeros solo con cobertura autorizada y medir ambigüedades. No transferir atributos entre parcela, edificio y vivienda |
| 5 | ¿Qué profesionales tienen actividad acreditada? | Servicio privado separado, inicio de sesión, autorización por finalidad y objeto, auditoría de acceso, revocación y validación de canales. No incluir contactos en la beta |

Cada servicio añadirá su contrato FastAPI, vista de consulta Python, estados de ausencia y fuente. Se habilitará navegación al superar controles de permisos, balance, pruebas y revisión de usabilidad. La prioridad de cronología se justifica por la utilidad de pasar de una parcela a sus evidencias. Si faltan permisos se avanza en el observatorio sin mostrar fichas vacías.
