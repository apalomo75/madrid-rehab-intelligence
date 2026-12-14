FROM python:3.13-slim
WORKDIR /srv
COPY api/requirements.lock /srv/api/requirements.lock
RUN python -m pip install --no-cache-dir -r api/requirements.lock
COPY api/__init__.py api/catalog.py api/spatial.py api/main.py /srv/api/
COPY src/madrid_rehab/__init__.py src/madrid_rehab/postal_keys.py /srv/src/madrid_rehab/
ENV PYTHONPATH=/srv/src PYTHONDONTWRITEBYTECODE=1 MRI_ENV=production MRI_PUBLIC_DIR=/catalogue
USER 65534:65534
CMD ["sh","-c","exec python -m uvicorn api.main:app --no-access-log --host 0.0.0.0 --port ${PORT:-8000}"]
