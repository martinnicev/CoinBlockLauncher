"""Native-first setup: port config after install, builders, ROM placement. No network."""
from __future__ import annotations

import json
import unittest
from pathlib import Path
from unittest import mock

from test_core import Base


class NativeFirstTests(Base):
    def api(self, ev=None):
        from mariohub.api import Api
        return Api(emit_js=(lambda s: ev.append(json.loads(s))) if ev is not None else (lambda s: None))

    def test_builder_port_runs_build_then_switches_to_built_exe(self):
        from mariohub import catalog, installer, launcher
        api = self.api()
        folder = self.tmp / "native_ports" / "sm3dl"
        folder.mkdir(parents=True)
        (folder / "build.cmd").write_text("@echo off")
        idx = catalog.best_port("sm3dl")
        installer.configure_port(api._state, "sm3dl", idx, catalog.ports("sm3dl")[idx], folder)
        api._state.update_game("sm3dl", file={"path": str(self.fake_dump("game.3ds"))})
        g = api._game("sm3dl")
        st = launcher.compute_status(g, api._state)
        self.assertEqual((st["mode"], st["status"]), ("native", "needs_setup"))
        n = api._state.native_override("sm3dl")
        self.assertIn("-Cartridge", n["build_args_template"])
        # the build makes dist/SuperMario3DLandRecompiled.exe
        built = folder / "dist" / "SuperMario3DLandRecompiled.exe"
        built.parent.mkdir(); built.write_bytes(b"MZ")
        api._emit({"type": "build_done", "game_id": "sm3dl", "code": 0})
        st = launcher.compute_status(g, api._state)
        self.assertEqual((st["mode"], st["status"]), ("native", "ready"))
        self.assertNotIn("build_tool_path", api._state.native_override("sm3dl"))

    def test_rom_placed_next_to_port(self):
        from mariohub import catalog, installer, launcher, runners
        api = self.api()
        folder = self.tmp / "native_ports" / "sm64ds"
        folder.mkdir(parents=True)
        exe = folder / "SuperMario64DSRecomp.exe"; exe.write_bytes(b"MZ")
        installer.configure_port(api._state, "sm64ds", 0, catalog.ports("sm64ds")[0], folder)
        api._state.update_native("sm64ds", executable_path=str(exe))
        dump = self.fake_dump("mine.nds")
        api._state.update_game("sm64ds", file={"path": str(dump)})
        sec = runners.effective_native(api._game("sm64ds"), api._state)
        self.assertEqual(sec["launch_args_template"], [])
        dest = launcher.place_rom_for_port(api._game("sm64ds"), api._state, sec)
        self.assertEqual(dest.name, "Super Mario 64 DS.nds")
        self.assertEqual(dest.read_bytes(), dump.read_bytes())

    def test_single_file_port_install(self):
        from mariohub import installer
        api = self.api()
        port = installer.catalog.ports("sms")[0]
        def fake_dl(key, url, dest, label):
            dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(b"MZ"); return dest
        with mock.patch.object(installer, "resolve_url", return_value="https://github.com/x/y/releases/download/v1/SMS-Launcher-1.2.0-win-portable.exe"), \
             mock.patch.object(api._installs, "_download", side_effect=fake_dl):
            res = api._installs._do_port("native:sms", "sms", port, 0)
        self.assertTrue(res["path"].endswith("win-portable.exe"))
        self.assertIn("First start", res["message"])
        self.assertTrue(api._state.native_override("sms")["executable_path"])

    def test_installer_port_opens_setup(self):
        from mariohub import installer
        api = self.api()
        port = installer.catalog.ports("smg")[0]
        def fake_dl(key, url, dest, label):
            dest.parent.mkdir(parents=True, exist_ok=True); dest.write_bytes(b"MZ"); return dest
        with mock.patch.object(installer, "resolve_url", return_value="https://github.com/x/y/releases/download/v1/Nebula-Beta-Setup.exe"), \
             mock.patch.object(api._installs, "_download", side_effect=fake_dl), \
             mock.patch.object(installer, "open_program") as op:
            res = api._installs._do_port("native:smg", "smg", port, 0)
        self.assertTrue(res["needs_pick"]); op.assert_called_once()

    def test_quick_start_needs_only_picked_games(self):
        api = self.api()
        need = api._needed(["sm64", "smg"])
        self.assertEqual([p["game_id"] for p in need["ports"]], ["sm64"])
        self.assertEqual(need["runners"], ["dolphin"])  # Galaxy's port is a setup program, so Dolphin
        self.assertEqual(api._needed(["smb2_usa"])["ports"], [])
        self.assertFalse(api._state.settings["show_advanced"])

    def test_already_have_tools_folder(self):
        api = self.api()
        tools = self.tmp / "MyTools"
        for rel in ("Dolphin-x64/Dolphin.exe", "ports/sm64/sm64coopdx.exe", "ports/allstars/SuperMarioAllStars.exe",
                    "ports/allstars/updater.exe"):
            f = tools / rel; f.parent.mkdir(parents=True, exist_ok=True); f.write_bytes(b"MZ")
        r = api.scan_tools_folder(str(tools))
        self.assertTrue(r["ok"])
        kinds = {(f["kind"], f["id"]) for f in r["found"]}
        self.assertIn(("runner", "dolphin"), kinds)
        self.assertIn(("native", "sm64"), kinds)
        self.assertIn(("native", "smas"), kinds)
        self.assertEqual(api._state.native_override("smas")["port_index"], 0)
        self.assertFalse(api.scan_tools_folder(str(self.tmp / "nope"))["ok"])

    def test_public_ports_carry_first_run(self):
        from mariohub import catalog
        for gid in catalog.PORTS:
            for p in catalog.public_ports(gid):
                self.assertTrue(p["first_run"], (gid, p["name"]))


if __name__ == "__main__":
    unittest.main()
