# Enshrouded Server

Development image for Linux amd64. This first version extends the [mornedhels server image](https://github.com/mornedhels/enshrouded-server) pinned by digest. It inherits Proton, SteamCMD and the upstream supervisor. The runtime downloads game files on the host bind mount. Performance comparisons and an independent runtime are future work. See [the roadmap](ROADMAP.md).

## Run with Docker Compose or Portainer

Use [compose.yaml](compose.yaml) with the following environment variables. The default image is `sickprodigy/enshrouded-server:dev`. Set `IMAGE` to override it. This development tag can change.

1. Create a dedicated host directory and set `DATA_DIR` to its absolute path. Set `PUID` and `PGID` for its owner and choose a `SERVER_NAME`. The directory holds the server install, saves, configuration and backups. Use a disposable copy for testing.
2. For an **existing world**, copy the stopped server's data so the save is at `$DATA_DIR/server/savegame/world0.ksd`. Keep the original offline and untouched. By default startup requires a nonempty file at that path. This check does not validate its contents. Older saves and custom save paths need separate migration.
3. For a **new world only**, set `REQUIRE_WORLD=false` on first launch. Once the world has saved, restore `REQUIRE_WORLD=true` and redeploy. Check role passwords in `server/enshrouded_server.json` before exposing UDP 15637. Keep private configuration outside Git.
4. Deploy the stack. Inspect logs and health, then join with a client to confirm the world and permissions. The health check uses a local Steam query. It cannot verify external connectivity or gameplay.

The example allows 90 seconds for shutdown. Scheduled updates check every 30 minutes and defer while occupied or when player status is unknown. The default backup schedule runs Sundays at 04:00 UTC while running and retains three archives under `$DATA_DIR/backups`. Keep separate off-host copies of saves and settings. Only store managed backup ZIPs in that directory.

## Build and test

Use a Docker Buildx builder named `server-isolated` on the deployment host.

```sh
DATA_DIR=/tmp/world docker compose config -q
docker buildx build --builder server-isolated --platform linux/amd64 --load -t sickprodigy/enshrouded-server:dev .
bash tests/image.sh sickprodigy/enshrouded-server:dev
```

Smoke tests run without networking or production files. They check startup guards and bundled dependencies. A full test still requires a disposable server, client join and restore rehearsal.

## Release automation

Push main to Gitea and configure the GitHub push mirror to include tags. Enable Actions on both forges. Both jobs build and test main. Only a push of a tag like `v1.2.3` publishes the version and `latest`. Run the GitHub workflow manually to test a new mirror without publishing. Create the mirror before tagging. A mirror of existing tags may not trigger workflows.

- **Gitea** uses an Ubuntu runner with Python 3, Docker Compose, Buildx and the existing isolated builder. Set the Actions variable `PRIVATE_REGISTRY` to the registry hostname and secret `PRIVATE_REGISTRY_TOKEN` to a dedicated publisher token for sickprodigy with organization read and package write access to the private organization. The workflow verifies organization visibility before pushing to `sickprodigy-private/enshrouded-server`.
- **GitHub** uses a hosted runner and needs the repository secret `DOCKERHUB_TOKEN` with write access to `sickprodigy/enshrouded-server`. Keep private registry credentials on Gitea.

The two jobs build independently. Verify both registry tags and complete gameplay testing before changing a live stack.
