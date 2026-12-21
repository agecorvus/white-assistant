# Servicio de la cámara. Contexto de construcción: esta carpeta.
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends v4l-utils \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY camera.py test_camera.py ./
RUN python -m unittest -q test_camera

FROM base
USER 568:568
CMD ["python", "camera.py"]
