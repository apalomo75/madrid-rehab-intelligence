# Sesión 70 · Modelo de datos ampliado

La clave física de una ocurrencia es SHA-256 del original, conjunto lógico y localizador. La clave documentada de una observación se declara por adaptador y conserva su ámbito de origen. Cuando esa clave es incompleta, la fila sigue siendo recuperable mediante la clave física. Los identificadores de fuente se conservan con sus ceros iniciales. Se mantiene la vigencia literal disponible en el extracto.

| Modelo | Unidad | Ejemplos de claves y evidencias |
|---|---|---|
| Parque | Resumen parcelario en un corte | INE y RC14, fecha del corte BU, altura modal de partes |
| Energía | Ocurrencia de certificado o agregado | Código de registro y ámbito, RC14, letras observadas y contadores según capa |
| Portal | Punto o índice de dirección | NDP o INSPIRE AD y ámbito municipal |
| Asociación territorial | Relación publicada entre dos identificadores | Evento y portal, método y fuente. Las RC14 se mantienen a escala de parcela |
| Acto e inspección | Acto, publicación o entrada de padrón | Expediente, fase, fecha, fuente y localizador |
| Programa | Ámbito, regla, hito o importe publicado | Zona, programa, anualidad y adenda. Los importes conservan la base de cálculo |
| Profesional | Mención, canal o asociación de papel | Identificador en la fuente, fecha, tipo de relación y evidencia publicada |
| Hipótesis física | Comparación de tipología o solape | Candidato, ancla, fecha, método y límite de lectura |
| Histórico | Ocurrencia de la investigación provincial | Tabla original y ordinal, con columnas y clave de fuente |

Las rutas con el mismo hash reutilizan su conjunto físico. Las representaciones históricas que S67 verificó fila a fila pueden apuntar al destino tipado utilizando `s70_historical_semantic_link`. El parentesco entre tablas y vistas conserva sus unidades y la información necesaria para evitar sumar copias. Las claves de identidad jurídica y los vínculos físicos confirmados siguen en las tablas de S69.
