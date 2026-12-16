# ---------- derleme aşaması ----------
FROM python:3.12-slim AS build
WORKDIR /app
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-cache-dir --upgrade pip build \
 && python -m build --wheel --outdir /dist

# ---------- çalışma aşaması ----------
FROM python:3.12-slim
LABEL org.opencontainers.image.title="smarthome" \
      org.opencontainers.image.description="Akıllı Ev Otomasyon Sistemi"
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SMARTHOME_DB=/data/home.db
WORKDIR /app
# Bağımlılıklar kilit dosyasından, SHA-256 doğrulamalı kurulur (tedarik zinciri, ADR-0027);
# uygulama tekerleği ardından bağımlılık çözümlemesi yapılmadan (--no-deps) eklenir.
COPY requirements.lock /tmp/requirements.lock
COPY --from=build /dist/*.whl /tmp/
RUN pip install --no-cache-dir --require-hashes -r /tmp/requirements.lock \
 && pip install --no-cache-dir --no-deps /tmp/*.whl && rm /tmp/*.whl /tmp/requirements.lock \
 && useradd --create-home --uid 1000 smarthome \
 && mkdir -p /data && chown smarthome /data
USER smarthome
VOLUME ["/data"]
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health')" || exit 1
CMD ["smarthome", "--host", "0.0.0.0", "--port", "8000"]
