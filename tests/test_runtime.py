import json
import os
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import manager as app
from settings import configure


class Runtime(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        save = root / "savegame"
        save.mkdir()
        self.world = save / "world0.ksd"
        self.config = root / "enshrouded_server.json"
        self.output = root / "backups"
        self.env = patch.dict(os.environ, {}, clear=True)
        self.env.start()
        self.addCleanup(self.env.stop)
        paths = patch.multiple(app, SAVE=save, WORLD=self.world, GAME=root,
                               CONFIG=self.config, EXE=root / "server.exe",
                               MANIFEST=root / "manifest")
        paths.start()
        self.addCleanup(paths.stop)

    def test_guard(self):
        with self.assertRaises(ValueError):
            app.check_world()
        os.environ["REQUIRE_WORLD"] = "false"
        app.check_world()
        self.world.touch()
        with self.assertRaises(ValueError):
            app.check_world()
        self.world.write_bytes(b"copy")
        app.check_world()

    def test_role_files_and_public(self):
        secret = self.config.parent / "secret"
        secret.write_text("test-only\n")
        os.environ.update(ADMIN_PASSWORD_FILE=str(secret), VIP_PASSWORD="fixture",
                          PUBLIC_ACCESS="true", ADMIN_RESERVED_SLOTS="1")
        admin, vip, public = configure(self.config)["userGroups"]
        self.assertTrue(admin["canKickBan"])
        self.assertEqual(admin["reservedSlots"], 1)
        self.assertTrue(vip["canExtendBase"])
        self.assertFalse(vip["canKickBan"])
        self.assertEqual(public["password"], "")
        self.assertFalse(public["canEditBase"] or public["canExtendBase"])
        os.environ["VIP_PASSWORD"] = "test-only"
        with self.assertRaises(ValueError):
            configure(self.config)

    def test_merge_preserves_unknown_and_roles(self):
        initial = dict(userGroups=[{"name": "custom"}], bannedAccounts=[1], slotCount=4)
        self.config.write_text(json.dumps(initial))
        os.environ.update(SERVER_SLOT_COUNT="7", SERVER_TEXT_CHAT="false", ADMIN_PASSWORD="ignored")
        self.assertEqual(configure(self.config), dict(initial, slotCount=7, enableTextChat=False))
        os.environ["CONFIG_MODE"] = "manual"
        self.assertEqual(configure(self.config), initial)
        self.assertEqual(json.loads(self.config.read_text()), initial)

    def test_bad_settings_fail_closed(self):
        with self.assertRaises(ValueError):
            configure(self.config)
        for field, value in (("SERVER_SLOT_COUNT", "17"), ("SERVER_QUERYPORT", "0"),
                             ("SERVER_TEXT_CHAT", "maybe"), ("SERVER_TAGS", "{}")):
            with patch.dict(os.environ, {field: value, "ADMIN_PASSWORD": "fixture"}):
                with self.assertRaises(ValueError):
                    configure(self.config)

    def test_backup_retention_and_restore(self):
        self.config.write_text("{}")
        self.world.write_bytes(b"original")
        app.backup(self.output, 1, "preupdate")
        other = self.output / "enshrouded-scheduled-custom.zip"
        other.touch()
        for i in range(4):
            self.world.write_text(str(i))
            app.backup(self.output, 3, "scheduled")
        files = sorted(self.output.glob("*scheduled-[0-9]*.zip"))
        self.assertEqual(len(files), 3)
        self.assertTrue(other.exists())
        self.assertEqual(len(list(self.output.glob("*preupdate*.zip"))), 1)
        with zipfile.ZipFile(files[-1]) as z:
            self.assertEqual(z.namelist(), ["savegame/world0.ksd"])
            self.assertEqual(z.read("savegame/world0.ksd"), b"3")
        with patch.object(zipfile.ZipFile, "testzip", return_value="broken"):
            with self.assertRaises(RuntimeError):
                app.backup(self.output, 1, "scheduled")
        self.assertEqual(sorted(self.output.glob("*scheduled-[0-9]*.zip")), files)

    def test_version(self):
        app.EXE.touch()
        for state, wanted in [(4, "123"), (6, None)]:
            app.MANIFEST.write_text(f'"StateFlags" "{state}"\n"buildid" "123"')
            self.assertEqual(app.installed(), wanted)

    def test_update_defers_if_query_fails_or_busy(self):
        with patch.object(app, "address"), patch.object(app.a2s, "info") as info, \
                patch.object(app.a2s, "players") as players:
            info.return_value.player_count = 1
            self.assertFalse(app.empty())
            info.return_value.player_count = 0
            players.return_value = []
            self.assertTrue(app.empty())
            players.side_effect = TimeoutError
            with self.assertRaises(TimeoutError):
                app.empty()

    def test_startup_updates(self):
        self.assertTrue(app.startup_update())
        with patch.object(app, "installed", return_value="123"), patch.object(app, "latest") as version:
            version.return_value = "123"
            self.assertFalse(app.startup_update())
            version.return_value = "124"
            self.assertTrue(app.startup_update())
            version.side_effect = TimeoutError
            self.assertFalse(app.startup_update())
            with patch.dict(os.environ, UPDATE_VALIDATE_FILES="true"):
                self.assertTrue(app.startup_update())

    def test_role_override_and_child_environment(self):
        self.config.write_text('{"userGroups": [{"name": "custom"}]}')
        os.environ.update(ADMIN_PASSWORD="fixture", MANAGE_ROLES="true")
        groups = configure(self.config)["userGroups"]
        self.assertEqual([g["name"] for g in groups], ["Admin"])
        self.assertNotIn("ADMIN_PASSWORD", app.child_env())

    @patch("manager.subprocess.run")
    def test_shutdown_checks_final_save(self, wait):
        from unittest.mock import Mock
        proc = Mock(returncode=41)
        proc.poll.return_value = None
        with self.assertRaises(RuntimeError):
            app.stop_game(proc)
        proc.wait.side_effect = lambda **kw: self.world.write_bytes(b"saved")
        app.stop_game(proc)
        wait.assert_called()

    def test_schedule(self):
        self.assertGreater(app.schedule("TEST", "0 4 * * 0"), 0)
        with self.assertRaises(ValueError):
            app.schedule("TEST", "invalid")


if __name__ == "__main__":
    unittest.main()
