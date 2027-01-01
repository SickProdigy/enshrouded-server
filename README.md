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

Gitea is the source repository. Mirror main and release tags to GitHub. GitHub Actions builds and tests pushes and pull requests with read-only repository access. It needs no registry secrets.

Gitea Actions uses the existing isolated BuildKit container. On main, it builds and tests the image, checks that the package organization is private, logs in and reads the existing private `dev` manifest. Keep that development tag available. A manual workflow run builds and tests only.

Configure the Gitea repository variable `PRIVATE_REGISTRY` with the registry hostname and the Actions secret `PRIVATE_REGISTRY_TOKEN` with a dedicated sickprodigy token scoped to `read:organization` and `write:package`. These permissions apply across accessible organizations and packages. Keep the token on Gitea and restrict workflow and tag changes to trusted maintainers.

### Publishing a release

1. After testing, push a new stable tag in the form `v1.2.3` to Gitea. The Gitea workflow publishes the version and `latest` under `sickprodigy-private/enshrouded-server`.
2. Verify the Gitea publish and mirrored GitHub build succeeded. On the Debian host with the sickprodigy Docker Hub login, run `bash tools/dockerhub.sh --publish v1.2.3` with that same tag. The helper verifies the local tag against origin, builds from the tagged files, runs smoke tests, then pushes the version and `latest` to Docker Hub. Publishing an older tag would move `latest` back.
3. Verify both registry tags before deploying. These builds run independently. Publishing leaves live stacks unchanged.

Run `bash tools/dockerhub.sh --check` to build and test the current commit locally without publishing.
