FROM mornedhels/enshrouded-server@sha256:c46293faed2563989e9f216687f79e5affc93f1453dffc093e82d39b109bfa94
ARG VERSION=dev
LABEL org.opencontainers.image.title="Enshrouded Server" \
      org.opencontainers.image.version="$VERSION" \
      org.opencontainers.image.description="Persistent Enshrouded server with save checks and Steam query health monitoring"
ENV UPDATE_CHECK_PLAYERS=true BACKUP_CRON="0 4 * * 0" BACKUP_MAX_COUNT=3 \
    BACKUP_DIR=/opt/enshrouded/backups TZ=Etc/UTC REQUIRE_WORLD=true
COPY --chmod=755 scripts/ /usr/local/bin/
HEALTHCHECK --interval=30s --timeout=6s --start-period=10m --retries=4 CMD ["steam-health"]
ENTRYPOINT ["world-check"]
CMD ["/usr/local/etc/enshrouded/bootstrap"]
