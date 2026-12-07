FROM python:3.12-slim

ARG BUILD_SHA=dev

LABEL org.opencontainers.image.title="Stonkarr" \
      org.opencontainers.image.description="Self-hosted daily equity intelligence & briefing assistant (5D/20D) powered by Google Gemini & NVIDIA NIM" \
      org.opencontainers.image.url="https://github.com/imoDDomi/stonkarr" \
      org.opencontainers.image.source="https://github.com/imoDDomi/stonkarr" \
      org.opencontainers.image.documentation="https://github.com/imoDDomi/stonkarr#readme" \
      org.opencontainers.image.licenses="MIT" \
      net.unraid.docker.webui="http://[IP]:[PORT:8080]" \
      net.unraid.docker.icon="https://raw.githubusercontent.com/imoDDomi/stonkarr/main/app/static/icon.png"

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    APP_ENV=production \
    DATA_DIR=/data \
    SECRETS_DIR=/secrets \
    IMPORT_DIR=/import \
    TZ=Europe/Berlin \
    BUILD_SHA=${BUILD_SHA}

# Install IANA timezone database and up-to-date root CA certificates only
RUN apt-get update \
    && apt-get install -y --no-install-recommends tzdata ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Unraid-compatible non-root user (UID 99 / GID 100 = nobody:users)
RUN mkdir -p /opt/app /data /secrets /import \
    && chown -R 99:100 /opt/app /data /secrets /import

WORKDIR /opt/app

COPY --chown=99:100 LICENSE THIRD_PARTY_NOTICES.md PRIVACY.md SECURITY.md /opt/app/
COPY --chown=99:100 app /opt/app/app

USER 99:100

EXPOSE 8080

VOLUME ["/data", "/secrets", "/import"]

STOPSIGNAL SIGTERM

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
    CMD python3 -c "import urllib.request; r = urllib.request.urlopen('http://127.0.0.1:8080/health/live', timeout=4); assert r.status == 200" || exit 1

CMD ["python3", "-m", "app.server", "--host", "0.0.0.0", "--port", "8080"]
