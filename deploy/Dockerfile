FROM python:3.12-slim

ARG BUILD_SHA=dev

LABEL org.opencontainers.image.title="Stonkarr" \
      org.opencontainers.image.description="Self-hosted taeglicher Aktien- & Evidenz-Assistent (5T/20T) fuer Unraid" \
      org.opencontainers.image.licenses="MIT"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    DATA_DIR=/data \
    SECRETS_DIR=/secrets \
    IMPORT_DIR=/import \
    TZ=Europe/Berlin \
    BUILD_SHA=${BUILD_SHA}

# Nur System-Zeitzonen (IANA Europe/Berlin & America/New_York) und aktuelle Root-CA-Zertifikate
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Unraid-kompatibler nicht-privilegierter Benutzer (UID 99 / GID 100 = nobody:users)
RUN mkdir -p /opt/app /data /secrets /import \
    && chown -R 99:100 /opt/app /data /secrets /import

WORKDIR /opt/app

COPY --chown=99:100 LICENSE THIRD_PARTY_NOTICES.md /opt/app/
COPY --chown=99:100 app /opt/app/app

USER 99:100

EXPOSE 8080

VOLUME ["/data", "/secrets", "/import"]

STOPSIGNAL SIGTERM

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python3 -c "import urllib.request; r = urllib.request.urlopen('http://127.0.0.1:8080/health/live', timeout=4); assert r.status == 200" || exit 1

CMD ["python3", "-m", "app.server", "--host", "0.0.0.0", "--port", "8080"]
