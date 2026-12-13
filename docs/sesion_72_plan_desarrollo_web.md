# Sesión 72 · Hoja de ruta del MVP

1. **Contratos de lectura y panel privado.** Reutilizar la navegación de la aplicación actual y añadir consultas independientes de Streamlit. Validar balance de S71, esquema y procedencia por familia. El panel debe explicar qué unidad mide y enlazar el localizador.
2. **Mapa documental y energía.** Utilizar el índice existente de municipio y portal. Añadir una vista con el estado del puente y la fuente. Confirmar que un candidato figura como candidato, que RC14 conserva su escala y que el límite de geometrías se respeta. Probar agregados con cohortes y ámbitos diferentes.
3. **Calendario y observatorios administrativos.** Materializar fases y versiones por expediente y programa. Validar preservación de rectificaciones y comparabilidad de importes. Mostrar aperturas, cierres y publicación con etiquetas propias.
4. **Directorio interno.** Reutilizar la capa de identidades. Exponer sede, especialidad, cobertura y canal en filtros independientes. Probar que una mención documental conserva su estado y que los registros sin contacto permanecen en la lista autorizada.
5. **Salida pública revisada.** Generar una proyección independiente, ejecutar pruebas de permisos y atribución y comprobar que el visor público sigue usando solo productos autorizados. Medir tiempos y revisar la interfaz en navegador antes de plantear despliegue.

En cada etapa comparar resultados con una muestra reproducible del catálogo S71, probar claves y duplicados, revisar `EXPLAIN QUERY PLAN`, medir consultas frías y calientes y conservar el visor existente como ruta normal hasta aprobar la siguiente. La ficha física y el grafo entran cuando un vínculo de identidad independiente permita conservar las escalas sin inferencias.
