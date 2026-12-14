# Madrid Rehab Intelligence

**Atlas documental para explorar el parque residencial y la evidencia energética de la Comunidad de Madrid.**

[**Abrir el mapa web**](https://madrid-rehab-intelligence.vercel.app/) · [Fuentes y metodología](docs/fuentes_datos.md) · [Documentación técnica](#documentación-técnica)

![Ilustración esquemática de las capas del atlas](src/madrid_rehab/assets/madrid_layers.svg)

El atlas reúne cartografía catastral y datos públicos de eficiencia energética para responder a una pregunta sencilla: **¿qué sabemos de una parcela y qué falta por comprobar?**

## Qué puedes consultar

- **Mapa y búsqueda.** Busca por dirección o referencia catastral de parcela (RC14) y abre su ficha.
- **Eficiencia energética.** Filtra por letra A–G donde hay evidencia de edificio completo apta para mostrar. Una letra de una vivienda no se atribuye al edificio.
- **Cobertura.** Compara la disponibilidad de información energética por municipio. Una parcela sin dato no equivale a una parcela ineficiente.

**Cobertura actual de la web:** Alcalá de Henares, Alcorcón, Getafe, Leganés, Madrid y Móstoles. La cobertura del catálogo público no equivale a un censo de edificios ni a la cobertura de la investigación completa. El mapa es informativo y no sustituye una certificación o inspección oficial.

## Cómo se construye

La web está desarrollada con **Next.js y Leaflet**. **FastAPI** sirve una proyección separada del catálogo público; **Python** se usa para la ingesta, la normalización y la validación. Las fuentes principales incluyen Catastro INSPIRE, el Ayuntamiento de Madrid y el registro autonómico de certificados energéticos. El repositorio no incluye el maestro privado ni los archivos de trabajo necesarios para reconstruirlo.

## Documentación técnica

| Si quieres… | Empieza aquí |
| --- | --- |
| Preparar el piloto privado (desactivado) | [Configuración, permisos y pruebas](docs/sesion_75g_acceso_privado.md) |
| Ejecutar la web o comprobar el despliegue | [Guía de la web](docs/sesion_75f_web.md) · [API y despliegue](docs/sesion_75d_despliegue_beta.md) |
| Entender los datos, los cruces y sus límites | [Fuentes](docs/fuentes_datos.md) · [Integración de certificados y Catastro](docs/integracion_ceee_catastro.md) |
| Trabajar con los procesos Python o reproducir el visor original | [Pipeline de datos](docs/pipeline.md) · [Guía del visor Streamlit](docs/visor.md) |
| Consultar las notas de desarrollo y los comandos de las primeras sesiones | [Documentación por sesión](docs/) · [README histórico](https://github.com/apalomo75/madrid-rehab-intelligence/blob/c97d0e7b6d368d4a4074d46ff8daf0c9523e4ed5/README.md) |

La portada describe **la web pública actual**. Las notas históricas conservan los resultados, las decisiones y las condiciones de cada sesión.
