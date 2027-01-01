# Enshrouded Server

A Linux amd64 dedicated server image for Enshrouded. The image starts from Ubuntu 24.04 with SteamCMD. This repository supplies the launcher, configuration handling, update scheduler, save guard, backup rotation and Steam query health check. Game files download at runtime.

## Start with Docker Compose or Portainer

Use [compose.yaml](compose.yaml). Set the stack variables below in Portainer or a local `.env`. Use a dedicated writable host directory and match its numeric owner. The bind mount refuses to create a missing directory. A development tag can change between pulls.

```dotenv
DATA_DIR=/absolute/path/to/enshrouded-data
PUID=1000
PGID=1000
SERVER_NAME=My Enshrouded Server
SERVER_SLOT_COUNT=6
```

**Existing world.** Stop the original writer before making a final copy. Keep a rollback copy of the entire directory. Test with a separate copy, unique port and network before changing an existing deployment. Bring the server JSON, saves and optionally the Steam installation. Do not import another host's private role configuration when transferring just a world.

```text
DATA_DIR/
  server/
    enshrouded_server.json
    savegame/world0.ksd
    logs/
    steamapps/
  backups/
  .runtime/
```

The default guard expects a nonempty `server/savegame/world0.ksd`. It checks presence and size. Only an in-game visit can verify the intended world. Use the standard save path. An older pre-KSD save needs conversion before use. A separate Wine prefix lives in `.runtime/wine`. Leave any old Proton prefix untouched for rollback.

**New world.** Create the data directory. Set `REQUIRE_WORLD=false` for initial creation only. Supply the admin password in a separate file readable by the configured UID, for example by mounting a host secrets directory read-only alongside the data bind. Set `ADMIN_PASSWORD_FILE=/run/game-secrets/admin` in Compose. For a one-time new config, you can also place the file in the data directory and use `/opt/enshrouded/admin.txt`. Never commit that directory. The launcher refuses to create an unprotected admin role. Once the first world has saved, restore `REQUIRE_WORLD=true` and redeploy.

Deploy the stack or run `docker compose up -d` on a standalone host. Allow time for the first Steam download and Wine initialization. Confirm the Steam query and a client join before inviting players. The default port is UDP 15637. If an existing config uses a different query port, set the matching `SERVER_QUERYPORT` for the port mapping. Allow two minutes for shutdown. Never run two servers against the same data.

## Configuration

The [Compose example](compose.yaml) passes variables to the launcher at startup. A container recreation applies new environment values. The launcher drops privileges to `PUID` and `PGID` before running SteamCMD or Wine. It initializes ownership on an empty directory only. Existing directories must already be writable by that identity.

| Setting | Behavior |
| --- | --- |
| `CONFIG_MODE=merge` | Writes explicit nonempty overrides, retaining unknown fields and existing groups. Use `manual` to skip all launcher edits to an existing JSON file. The game may still update it. |
| `SERVER_NAME`, `SERVER_SLOT_COUNT`, `SERVER_QUERYPORT` | New configs default to Enshrouded Server, six players (1–16) and UDP 15637. |
| `SERVER_TAGS` | JSON string array. Use `[]` to clear tags. |
| `SERVER_VOICE_CHAT`, `SERVER_TEXT_CHAT`, `SERVER_VOICE_CHAT_MODE` | Optional booleans and either `Global` or `Proximity`. |
| `MANAGE_ROLES=false` | Preserve existing groups. Set true only to **replace the full group list** on each startup. New configs generate roles once regardless of this flag. |
| `ADMIN_PASSWORD_FILE`, `ADMIN_RESERVED_SLOTS` | Full admin access and optional reserved capacity. |
| `VIP_PASSWORD_FILE`, `VIP_CAN_PLACE_ALTARS=true` | A distinct password adds a builder with inventory and base access but no moderation. The altar flag covers placing, upgrading and removing altars together. |
| `PUBLIC_ACCESS=false` | Explicitly enable a passwordless group for world play without base storage, construction, altar or moderation permissions. |
| `UPDATE_ENABLED=true`, `UPDATE_ON_STARTUP=true` | Install missing binaries and check for a newer public Steam build. Disable updates for offline operation with existing binaries. |
| `UPDATE_CRON`, `UPDATE_CHECK_PLAYERS=true` | Check every 30 minutes. Defer scheduled updates on occupied or inconclusive Steam queries. Empty cron disables scheduling. |
| `UPDATE_VALIDATE_FILES=false` | Force SteamCMD file validation on startup with updates enabled. Disable again after repairs. |
| `TZ=Etc/UTC`, `BACKUP_CRON=0 4 * * 0` | Five-field cron in container local time. Sunday at 04:00 by default, only while running. |
| `BACKUP_ENABLED=true`, `BACKUP_ON_UPDATE=true` | Scheduled and pre-update archives are independently controlled. |
| `BACKUP_DIR=/opt/enshrouded/backups`, `BACKUP_MAX_COUNT=3` | Keep three verified ZIP files **per category** (scheduled, preupdate, manual). Zero disables rotation. Older third-party ZIPs are left alone. Use an absolute writable path on persistent storage. |
| `BACKUP_INCLUDE_CONFIG=false` | Enabling this stores passwords in ZIPs. Restrict access to archives and keep independent off-host copies. |

Use `true` or `false` for switches. The runtime also accepts direct `ADMIN_PASSWORD` and `VIP_PASSWORD` environment entries when explicitly added to the service. File-based settings avoid putting their contents in Docker metadata. The game stores role passwords in clear text in its JSON.

## Operations

- Run `docker compose exec enshrouded python3 /opt/runtime/manager.py backup` for a manual backup. Extract to a staging directory and verify `savegame/world0.ksd` before restoring to a stopped instance. Preserve the current save directory first.
- The launcher compares the installed Steam manifest with public branch metadata from api.steamcmd.net for app 2278520. SteamCMD handles installation and updates. Metadata failures defer checks on complete installations. Inspect logs if SteamCMD cannot complete an update.
- The health check uses a local A2S query. It cannot confirm external reachability or gameplay. Keep access rules, gateway routing and resource limits in your deployment.

## Build and test

Use a Buildx builder named `server-isolated` on the deployment host.

```sh
DATA_DIR=/tmp/example docker compose config -q
docker buildx build --builder server-isolated --platform linux/amd64 --load -t sickprodigy/enshrouded-server:dev .
bash tests/image.sh sickprodigy/enshrouded-server:dev
```

The build pins the final Ubuntu 24.04 base and [SteamCMD donor](https://github.com/steamcmd/docker) by digest and verifies WineHQ 11.0 packages and python-a2s by SHA-256. Only the Wine common and amd64 runtime files are copied out of the package stage. The image copies the SteamCMD bootstrap and notices without the donor’s populated root home. Ubuntu supplies its 32-bit libraries. No Proton distribution, desktop, Python package manager, cron daemon or Supervisor is added to the final layer. Tini reaps orphan processes. Python handles the lifecycle and timers.

### Real game acceptance test

Run `bash tests/game.sh /absolute/path/to/staged/server image:tag` only when you want a temporary **online** Steam registration. Provide the installation directory on the Docker host containing the binaries, manifest and `savegame/world0.ksd`. It mounts the source read-only, copies selected game files and the world to a disposable volume and generates a random admin password. Allow space for another copy of the installation. It publishes no host ports. It verifies world deserialization, password protection, the Steam query, backup and shutdown, then removes the temporary container and volume. This does not verify an external player join.

## Development test notes

On the same amd64 Docker host, the independent image measured about 1.02 GB versus 1.77 GB for the earlier derived image (Docker image size, excluding persistent data). These figures do not measure RAM or CPU improvements. The online pilot with Steam build 27410843 loaded a copied world, answered A2S, produced a verified ZIP and reloaded the save after a stop. No human player joined during this test.

During Ctrl+C teardown, Steam logged worker-thread assertions and the game returned status 41 after writing the save. The launcher reports nonzero exits and fails if it cannot confirm a nonempty world write during that shutdown. A file timestamp alone cannot prove game-level integrity. When the Steam network was disabled the pilot needed the termination fallback. Keep separate snapshots and test restores before moving production.

## Release automation

Gitea is the source repository. Mirror main and release tags to GitHub. GitHub Actions builds and tests pushes and pull requests with read-only repository access. It needs no registry secrets.

Gitea Actions uses the existing isolated BuildKit container. On main, it builds and tests the image, checks that the package organization is private, logs in and reads the existing private `dev` manifest. Keep that development tag available. A manual workflow run builds and tests only.

Configure the Gitea repository variable `PRIVATE_REGISTRY` with the registry hostname and the Actions secret `PRIVATE_REGISTRY_TOKEN` with a dedicated sickprodigy token scoped to `read:organization` and `write:package`. These permissions apply across accessible organizations and packages. Keep the token on Gitea and restrict workflow and tag changes to trusted maintainers.

### Publishing a release

1. After testing, push a new stable tag in the form `v1.2.3` to Gitea. The Gitea workflow publishes the version and `latest` under `sickprodigy-private/enshrouded-server`.
2. Verify the Gitea publish and mirrored GitHub build succeeded. On the Debian host with the sickprodigy Docker Hub login, run `bash tools/dockerhub.sh --publish v1.2.3` with that same tag. The helper verifies the local tag against origin, builds from the tagged files, runs smoke tests, then pushes the version and `latest` to Docker Hub. Publishing an older tag would move `latest` back.
3. Verify both registry tags before deploying. These builds run independently. Publishing leaves live stacks unchanged.

Run `bash tools/dockerhub.sh --check` to build and test the current commit locally without publishing.
