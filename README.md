# Enshrouded Server

Plan for a public Linux amd64 Docker image that runs the Enshrouded dedicated server. This repository currently contains planning documents only.

## Goal

Make it easy to host a private world, keep its files accessible on the host and upgrade without losing progress. Publish versioned images on Docker Hub. Download the dedicated server through SteamCMD at runtime. Keep game files, worlds, passwords and deployment settings out of the public repository and image.

## Milestones

1. **Measure the existing server.** Record the Steam build, compatibility layer, CPU model, player count and world size. Measure cold startup, idle and active CPU, peak memory and time to save and stop. Verify a weekly backup restores into an isolated directory.
2. **Build a minimal runner.** Start with Debian, SteamCMD and Wine. Support configurable UID/GID, explicit host bind mounts, UDP 15637 and graceful shutdown. Document an editable JSON configuration and role passwords. Preserve unknown settings and existing roles on restart. Refuse to silently initialize a new world when an existing one is expected.
3. **Protect saves.** Support scheduled backups with configurable retention, a separate pre-upgrade snapshot and a restore command. Verify each archive before rotating older copies. Check for updates on startup and defer scheduled updates while occupied or when player status is unknown. Report readiness separately from process health.
4. **Test and publish.** Test a clean install, imported world, restart, failed download, full disk, role access and restore. Compare Wine and optional NTSync on compatible hosts under the same load. Publish measured results, a sample Compose file, migration instructions and tagged releases through Gitea Actions to Docker Hub.

## Migration rehearsal

Keep the existing deployment available until the replacement passes an isolated trial. Use a copy of the saved world and configuration with separate ports and directories. Confirm the expected base, inventory, permissions and persistence after a restart. Never run two writers against one save directory.

For cutover, stop the original server, snapshot the final state and import a fresh copy. Verify a real client can join and reconnect. Keep the previous image reference and untouched snapshot for rollback. Reverting to that snapshot discards subsequent progress, so preserve any newer saves separately first.
