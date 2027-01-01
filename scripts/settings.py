"""Merge only explicit settings. Do not print the contents of role files."""
import json
import os
import tempfile
from pathlib import Path


def flag(key, default=False):
    value = os.getenv(key, "").strip().lower()
    if not value:
        return default
    if value not in ("true", "false"):
        raise ValueError(f"{key} must be true or false")
    return value == "true"


def number(key, default, low, high):
    value = os.getenv(key) or str(default)
    if not value.isdecimal() or not low <= int(value) <= high:
        raise ValueError(f"{key} must be in {low}..{high}")
    return int(value)


def atomic(path, text):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode="w") as tmp:
        tmp.write(text)
        tmp.flush()
        os.fsync(tmp.fileno())
    os.replace(tmp.name, path)


def password(role):
    key = role + "_PASSWORD"
    filename = os.getenv(key + "_FILE")
    if filename and os.getenv(key):
        raise ValueError(f"Choose either {key} or {key}_FILE")
    if filename:
        value = Path(filename).read_text().rstrip("\r\n")
        if not value.strip():
            raise ValueError(f"Empty {key}_FILE")
        return value
    return os.getenv(key) or None


def role(name, secret, admin=False, build=False, altars=False):
    return dict(name=name, password=secret, canKickBan=admin,
                canAccessInventories=build, canEditWorld=True,
                canEditBase=build, canExtendBase=altars, reservedSlots=0)


def configure(path):
    existing = path.exists()
    data = json.loads(path.read_text(encoding="utf-8-sig")) if existing else {}
    if not isinstance(data, dict):
        raise ValueError("Expected a JSON object")
    if data.get("saveDirectory", "./savegame").replace("\\", "/").rstrip("/") not in ("./savegame", "savegame"):
        raise ValueError("Use server/savegame so the backup and startup checks cover the active save")
    mode = os.getenv("CONFIG_MODE", "merge")
    if mode == "manual":
        if not existing:
            raise ValueError("Manual mode requires an existing enshrouded_server.json")
        return data
    if mode != "merge":
        raise ValueError("CONFIG_MODE must be merge or manual")
    if not existing:
        data.update(name="Enshrouded Server", saveDirectory="./savegame",
                    logDirectory="./logs", ip="0.0.0.0", queryPort=15637, slotCount=6,
                    gameSettingsPreset="Default")
    if os.getenv("SERVER_NAME"):
        data["name"] = os.environ["SERVER_NAME"]
    for key, field, limit in (("SERVER_SLOT_COUNT", "slotCount", 16),
                              ("SERVER_QUERYPORT", "queryPort", 65535)):
        if os.getenv(key):
            data[field] = number(key, 0, 1, limit)
    for key, field in (("SERVER_VOICE_CHAT", "enableVoiceChat"),
                       ("SERVER_TEXT_CHAT", "enableTextChat")):
        if os.getenv(key):
            data[field] = flag(key)
    if os.getenv("SERVER_VOICE_CHAT_MODE"):
        value = os.environ["SERVER_VOICE_CHAT_MODE"]
        if value not in ("Global", "Proximity"):
            raise ValueError("SERVER_VOICE_CHAT_MODE must be Global or Proximity")
        data["voiceChatMode"] = value
    if os.getenv("SERVER_TAGS"):
        tags = json.loads(os.environ["SERVER_TAGS"])
        if not isinstance(tags, list) or not all(isinstance(t, str) for t in tags):
            raise ValueError("SERVER_TAGS must be a JSON array of strings")
        data["tags"] = tags

    managed = flag("MANAGE_ROLES")
    if not existing or managed:
        admin, vip = password("ADMIN"), password("VIP")
        if not admin or not admin.strip():
            raise ValueError("Provide ADMIN_PASSWORD_FILE or ADMIN_PASSWORD for a new config or managed roles")
        if vip and (not vip.strip() or vip == admin):
            raise ValueError("VIP must have a distinct nonempty password")
        groups = [role("Admin", admin, True, True, True)]
        groups[0]["reservedSlots"] = number("ADMIN_RESERVED_SLOTS", 0, 0, data.get("slotCount", 16))
        if vip:
            groups.append(role("VIP", vip, build=True, altars=flag("VIP_CAN_PLACE_ALTARS", True)))
        if flag("PUBLIC_ACCESS"):
            groups.append(role("Public", ""))
        data["userGroups"] = groups
    return data
