FROM steamcmd/steamcmd:ubuntu-24@sha256:c1aa1bb18f84f8ea1bda91a296fcaace459b89a6e0d99b0c9e2efea9fcd4b4e9 AS base
WORKDIR /opt/runtime
USER root
SHELL ["/bin/bash", "-eo", "pipefail", "-c"]

FROM base AS packages
RUN apt-get update && apt-get install -y --no-install-recommends curl ca-certificates python3-pip
# Enshrouded is x86-64. Extract the WineHQ common files and amd64 runtime
# without pulling in the desktop, scanner, multimedia or 32-bit Wine stacks.
ARG WINE_VERSION=11.0.0.0~noble-1
RUN for pkg in wine-stable wine-stable-amd64; do \
      curl -fsSL --retry 3 "https://dl.winehq.org/wine-builds/ubuntu/pool/main/w/wine/${pkg}_${WINE_VERSION}_amd64.deb" -o "$pkg.deb"; \
    done && \
    echo "04e7b4b995262c734019099d93277d8f219f7d180ebb65b5ccb3df7f97be1078  wine-stable.deb" | sha256sum -c - && \
    echo "6cb835e2171b5572b17f1c06729735c2c7e40178239d7fa6c29ef14bd9b40d16  wine-stable-amd64.deb" | sha256sum -c - && \
    for f in *.deb; do dpkg-deb -x "$f" /stage; done
RUN echo 'python-a2s==1.3.0 --hash=sha256:ddcc148f1a2104c73b5478e513bef4643f91803a0db21954591c6152e0590df0' | \
    python3 -m pip install --target /modules --only-binary=:all: --require-hashes -r /dev/stdin

# Only the SteamCMD bootstrap and license leave the donor stage. Its
# pre-populated root home would be dead weight for an unprivileged server.
FROM ubuntu:24.04@sha256:541f4bc68ba6724c7bbf055e3f8e9fd1be134f690a5521a22e7904249ed82f09 AS runtime
WORKDIR /opt/runtime
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    ca-certificates python3 python3-croniter tini libgnutls30t64 libfontconfig1 libfreetype6 libasound2t64 \
    libunwind8 lib32gcc-s1 lib32stdc++6 tzdata \
    && rm -rf /var/lib/apt/lists/*
COPY --from=base /usr/games/steamcmd /usr/local/bin/steamcmd
COPY --from=base /usr/lib/games/steam/ /usr/lib/games/steam/
COPY --from=base /usr/share/doc/steamcmd/ /usr/share/doc/steamcmd/
COPY --from=packages /stage/opt/wine-stable /opt/wine-stable
COPY --from=packages /stage/usr/share/doc/ /usr/share/doc/
COPY --from=packages /modules/ /opt/runtime/
ENV PATH="/opt/wine-stable/bin:${PATH}" WINEDEBUG=-all WINEDLLOVERRIDES="mscoree,mshtml=" TZ=Etc/UTC
RUN wine --version && command -v steamcmd && python3 -c 'import croniter,a2s'

FROM runtime AS server
ARG VERSION=dev
LABEL org.opencontainers.image.title="SickProdigy Enshrouded Server" \
      org.opencontainers.image.source="https://github.com/SickProdigy/enshrouded-server" \
      org.opencontainers.image.version="$VERSION" \
      org.opencontainers.image.description="Headless Enshrouded runtime with Wine, SteamCMD, protected worlds and scheduled backups"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
COPY scripts/settings.py scripts/manager.py ./
EXPOSE 15637/udp
HEALTHCHECK --interval=30s --timeout=6s --start-period=10m --retries=4 CMD ["python3","/opt/runtime/manager.py","health"]
ENTRYPOINT ["/usr/bin/tini","--","python3","/opt/runtime/manager.py"]
CMD []
