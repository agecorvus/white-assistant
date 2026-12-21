# White's brain. The tests run while the image is built: if they fail, nothing is deployed.

FROM python:3.12-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
WORKDIR /app
# Tesseract reads the text of the screen. Add the language you use: tesseract-ocr-spa, -fra, -deu...
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install -r requirements.txt

FROM base AS tests
COPY requirements-dev.txt pytest.ini ./
RUN pip install -r requirements-dev.txt
COPY white ./white
COPY tests ./tests
RUN python -m pytest -q

FROM base AS final
COPY --from=tests /app/white ./white
USER 568:568
EXPOSE 8700
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8700/health',timeout=4).status==200 else 1)"
CMD ["uvicorn", "white.main:app_from_environment", "--factory", "--host", "0.0.0.0", "--port", "8700", "--no-server-header"]
