# Satélite de voz de White en el TrueNAS. Se construye desde la raíz del repositorio.
FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN apt-get update && apt-get install -y --no-install-recommends alsa-utils \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY apps/desktop/ear.py apps/desktop/commands.py agents/voice/satellite.py agents/voice/test_satellite.py ./
RUN python -m unittest -q test_satellite

FROM base
USER 568:568
CMD ["python", "satellite.py"]
