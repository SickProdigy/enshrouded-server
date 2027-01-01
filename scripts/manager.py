"""Single-process lifecycle manager for Steam app 2278520."""
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import zipfile
from datetime import datetime
from zoneinfo import ZoneInfo

import a2s
from croniter import croniter
from settings import atomic, configure, flag, number

DATA = Path("/opt/enshrouded")
GAME = DATA / "server"
EXE = GAME / "enshrouded_server.exe"
CONFIG = GAME / "enshrouded_server.json"
SAVE = GAME / "savegame"
WORLD = SAVE / "world0.ksd"
MANIFEST = GAME / "steamapps/appmanifest_2278520.acf"
STOP = threading.Event()


def check_world():
    if WORLD.is_file() and WORLD.stat().st_size:
        return
    if flag("REQUIRE_WORLD", True) or (SAVE.exists() and any(SAVE.iterdir())):
        raise ValueError("Missing or empty world0.ksd. Verify the mount. Only use REQUIRE_WORLD=false with a fresh save directory.")


def backup(directory, retain, reason):
    if not WORLD.is_file() or not WORLD.stat().st_size:
        raise ValueError("No nonempty world to back up")
    directory.mkdir(parents=True, exist_ok=True)
    prefix = f"enshrouded-{reason}-"
    final = directory / (prefix + datetime.now().strftime("%Y%m%d-%H%M%S-%f.zip"))
    files = sorted(SAVE.glob("world*.ksd"))
    if flag("BACKUP_INCLUDE_CONFIG") and CONFIG.is_file():
        files.append(CONFIG)
    with tempfile.NamedTemporaryFile(dir=directory) as tmp:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as archive:
            for file in files:
                before = file.stat()
                archive.write(file, file.relative_to(GAME))
                after = file.stat()
                if (before.st_ino, before.st_mtime_ns) != (after.st_ino, after.st_mtime_ns):
                    raise RuntimeError("Save changed while archiving")
        tmp.flush()
        os.fsync(tmp.fileno())
        with zipfile.ZipFile(tmp) as archive:
            if archive.testzip() or not archive.getinfo("savegame/world0.ksd").file_size:
                raise RuntimeError("Invalid archive")
        os.link(tmp.name, final)
    if retain:
        managed = [item for item in directory.glob(prefix + "*.zip")
                   if re.fullmatch(prefix + r"\d{8}-\d{6}-\d{6}\.zip", item.name)]
        for old in sorted(managed, reverse=True)[retain:]:
            old.unlink()
    print("Verified backup", final.name)


def installed():
    if not MANIFEST.is_file():
        return None
    fields = dict(re.findall(r'"(\w+)"\s+"(\d+)"', MANIFEST.read_text()))
    if fields.get("StateFlags") == "4" and EXE.is_file():
        return fields.get("buildid")
    return None


def latest():
    with urllib.request.urlopen("https://api.steamcmd.net/v1/info/2278520", timeout=10) as res:
        build = json.load(res)["data"]["2278520"]["depots"]["branches"]["public"]["buildid"]
    if not str(build).isdigit():
        raise ValueError("Invalid Steam build ID")
    return str(build)


def upgrade_needed():
    current = installed()
    return not current or int(latest()) > int(current)


def startup_update():
    if not installed() or flag("UPDATE_VALIDATE_FILES"):
        return True
    if not flag("UPDATE_ON_STARTUP", True):
        return False
    try:
        return upgrade_needed()
    except Exception as exc:
        print("Steam metadata unavailable, keeping installed build:", type(exc).__name__)
        return False


def child_env():
    return {k: v for k, v in os.environ.items() if not k.endswith(("_PASSWORD", "_PASSWORD_FILE"))}


def install():
    args = ["steamcmd", "+@sSteamCmdForcePlatformType", "windows",
            "+force_install_dir", str(GAME), "+login", "anonymous",
            "+app_info_update", "1", "+app_update", "2278520"]
    if flag("UPDATE_VALIDATE_FILES"):
        args.append("validate")
    for attempt in range(3):
        if STOP.is_set():
            return
        proc = subprocess.Popen(args + ["+quit"], env=child_env())
        while proc.poll() is None:
            if STOP.wait(1):
                proc.terminate()
                proc.wait(timeout=20)
                return
        version = installed()
        if proc.returncode == 0 and version:
            atomic(DATA / "current_version", version + "\n")
            print("Installed Steam build", version)
            return
        print("SteamCMD update failed, attempt", attempt + 1)
        STOP.wait(5)
    raise RuntimeError("SteamCMD did not return a complete install")


def address():
    config = json.loads(CONFIG.read_text(encoding="utf-8-sig"))
    ip = config.get("ip", "0.0.0.0")
    return ("127.0.0.1" if ip == "0.0.0.0" else ip, config.get("queryPort", 15637))


def empty():
    addr = address()
    return a2s.info(addr, timeout=3).player_count == 0 and not a2s.players(addr, timeout=3)


def stop_game(proc):
    if proc.poll() is not None:
        return
    print("Requesting server shutdown")
    forced = False
    previous = WORLD.stat().st_mtime_ns if WORLD.exists() else None
    proc.send_signal(signal.SIGINT)
    try:
        proc.wait(timeout=55)
    except subprocess.TimeoutExpired:
        forced = True
        print("Grace period expired, sending TERM")
        proc.terminate()
        proc.wait(timeout=10)
    subprocess.run(["wineserver", "-w"], timeout=10, check=True, env=child_env())
    if forced:
        raise RuntimeError("Game did not finish its graceful shutdown")
    if proc.returncode:
        print("Warning: game exited with status", proc.returncode, "after Ctrl+C")
        if not WORLD.is_file() or not WORLD.stat().st_size or WORLD.stat().st_mtime_ns == previous:
            raise RuntimeError("Cannot confirm a final world write after abnormal exit")
        print("World file updated during shutdown")
    else:
        print("Game exited normally")


def schedule(name, default):
    expr = os.getenv(name, default).strip()
    if not expr:
        return None
    if len(expr.split()) != 5:
        raise ValueError(f"Expected five fields in {name}")
    now = datetime.now(ZoneInfo(os.getenv("TZ") or "Etc/UTC"))
    return croniter(expr, now).get_next(float)


def serve():
    check_world()
    cfg = configure(CONFIG)
    update = flag("UPDATE_ENABLED", True)
    auto = flag("BACKUP_ENABLED", True)
    protect = flag("UPDATE_CHECK_PLAYERS", True)
    on_update = flag("BACKUP_ON_UPDATE", True)
    directory = Path(os.getenv("BACKUP_DIR", str(DATA / "backups")))
    if not directory.is_absolute():
        raise ValueError("BACKUP_DIR must be absolute")
    keep = number("BACKUP_MAX_COUNT", 3, 0, 10000)
    weekly = ("BACKUP_CRON", "0 4 * * 0")
    checks = ("UPDATE_CRON", "*/30 * * * *")
    due = schedule(*weekly) if auto else None
    poll = schedule(*checks) if update else None
    patch = update and startup_update()
    while not STOP.is_set():
        if patch:
            if WORLD.is_file() and on_update:
                backup(directory, keep, "preupdate")
            install()
        if STOP.is_set():
            return
        if not EXE.is_file():
            raise ValueError("Server absent. Enable updates to install it")
        if MANIFEST.exists() and not installed():
            raise RuntimeError("Incomplete Steam install. Enable updates to repair it")
        if os.getenv("CONFIG_MODE") != "manual":
            atomic(CONFIG, json.dumps(cfg, ensure_ascii=False, indent=2) + "\n")
        print("Starting Enshrouded", installed(), "query port", address()[1])
        proc = subprocess.Popen(["wine", EXE.name], cwd=GAME, env=child_env())
        patch = False
        try:
            while not STOP.wait(1):
                if proc.poll() is not None:
                    raise RuntimeError(f"Game exited unexpectedly ({proc.returncode})")
                if due and time.time() >= due:
                    due = schedule(*weekly)
                    try:
                        backup(directory, keep, "scheduled")
                    except Exception as exc:
                        print("Scheduled backup failed:", exc)
                if poll and time.time() >= poll:
                    poll = schedule(*checks)
                    try:
                        if upgrade_needed():
                            if protect and not empty():
                                print("Players connected, deferring update")
                                continue
                            print("New Steam build available")
                            patch = True
                            break
                    except Exception as exc:
                        print("Update check inconclusive, deferring:", type(exc).__name__)
        finally:
            stop_game(proc)
        if patch and not STOP.is_set():
            check_world()
            cfg = configure(CONFIG)


def main():
    os.umask(0o077)
    if os.getenv("TZ"):
        ZoneInfo(os.environ["TZ"])
    uid = number("PUID", 1000, 1, 2147483647)
    gid = number("PGID", 1000, 1, 2147483647)
    if os.getuid() == 0:
        DATA.mkdir(exist_ok=True)
        if not any(DATA.iterdir()):
            os.chown(DATA, uid, gid)
        os.setgroups([])
        os.setgid(gid)
        os.setuid(uid)
    if sys.argv[1:] == ["health"]:
        a2s.info(address(), timeout=3)
        return
    if sys.argv[1:] == ["backup"]:
        backup(Path(os.getenv("BACKUP_DIR", str(DATA / "backups"))),
               number("BACKUP_MAX_COUNT", 3, 0, 10000), "manual")
        return
    if sys.argv[1:]:
        raise ValueError("Valid commands are health or backup")
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: STOP.set())
    home = DATA / ".runtime"
    home.mkdir(exist_ok=True)
    os.environ.update(HOME=str(home), USER="enshrouded", WINEPREFIX=str(home / "wine"))
    GAME.mkdir(exist_ok=True)
    with (home / "lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        serve()


if __name__ == "__main__":
    main()
