# Enshrouded Server roadmap

## Independent runtime

Keep the server lifecycle in this repository. Audit each SteamCMD base digest and both WineHQ package hashes together. Test on a copy of a real server installation before adopting a new Wine version. Keep the previous image digest and a verified world snapshot available for rollback.

## Release acceptance

1. Verify anonymous SteamCMD installation on empty storage and validate an existing install. Test interrupted downloads and re-run the updater.
2. Confirm offline game launch with an imported world. Check that the process runs under the selected UID/GID, writes the expected world on shutdown and reloads after container recreation.
3. Test invitations on an isolated online server. Check public, VIP and admin permissions with real clients. Confirm that an occupied server defers a scheduled update and that the server resumes after the last player leaves and an update is due.
4. Restore an archive into a separate directory. Verify the expected base, inventory, map and progress. Test insufficient disk space, invalid settings and unreadable mounts.
5. Compare startup time, idle and active CPU, peak RAM and shutdown latency on the same host, Steam build, save and player load. Evaluate optional NTSync only on compatible hosts. Measure before choosing performance defaults.

## Production migration

Keep the existing deployment until the replacement passes an isolated trial. Use separate ports and directories. Never point both writers at one world. For cutover, confirm the server is empty, stop it through its stack manager and snapshot the final data. Start the independent image on a fresh copy. Retain existing network aliases, UID/GID, access settings and backup policy. Verify connectivity and a join from outside the host.

If validation fails, stop the replacement and preserve its saves before returning to the original image and directory. Returning to an old snapshot loses later progress.
