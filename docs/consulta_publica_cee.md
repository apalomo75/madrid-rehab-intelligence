# Consulta pública de certificados energéticos

La ficha consulta `/parcels/{ref}/energy`. Con el catálogo 75.2 conserva la letra de edificio disponible; con la versión 75.3 muestra, para cada certificado ya vinculado, la letra de consumo, la fecha de origen y el ámbito. No devuelve números de inscripción, puertas, titulares, documentos ni identificadores internos. La simbología del mapa no cambia con esta actualización.

## Generar y validar en el entorno que conserva las instantáneas

```bash
PYTHONPATH=src .venv/bin/python -m unittest discover -s tests -p test_session75_certificates.py -v
PYTHONPATH=src .venv/bin/python -m madrid_rehab.session75_certificates \
    --output data/public/s75_certificates_candidate
```

El generador verifica las huellas ya fijadas de S75B y S29, únicamente acepta los vínculos A utilizados por el catálogo actual, agrega una tabla con datos de visualización y verifica que sus recuentos coincidan con los publicados por parcela. No modifica las geometrías, las calificaciones de mapa, los recuentos ni los ficheros de origen. El directorio de salida es nuevo. No subirlo a GitHub.

Antes de publicar: revisar la selección de campos y la huella de la salida; comprobar en local una vivienda individual (El Escorial 11), un edificio con varias inscripciones (José Abascal 1), un edificio con letra publicada (Colón 5) y una finca sin vínculos. La ruta de detalle no debe devolver campos adicionales de las inscripciones. Usar el procedimiento de entrega de [S75D](sesion_75d_despliegue_beta.md) con una nueva huella aprobada, nuevo contexto cerrado y nuevo digest. Cambiar conjuntamente el digest y `MRI_PUBLIC_SHA256` en Render. No subir imágenes públicas ni usar el repositorio completo como contexto de Docker. En el mapa público, comprobar que el desplegable no navega fuera de la ficha y que se muestran las letras realmente registradas.

