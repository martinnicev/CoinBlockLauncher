"""System files checklist (BIOS / keys / firmware) and controller auto-setup. No network."""
from __future__ import annotations

import json
import time
import unittest
from pathlib import Path

from test_core import Base


def wait(pred, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.05)
    return False


class ChecklistTests(Base):
    def api(self):
        from coinblock.api import Api
        return Api(emit_js=lambda s: None)

    def emu(self, rel):
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"MZ")
        return p

    def link(self, api, gid, name):
        r = api.ingest_path(gid, str(self.fake_dump(name)))
        self.assertTrue(r["ok"], r)
        ext = Path(name).suffix
        self.assertTrue(wait(lambda: ((api._state.game(gid) or {}).get("file") or {}).get("path", "").endswith(ext)
                             and not api._ingest.busy(gid)))

    def items(self, api, rt):
        return {i["id"]: i for i in api.get_checklist(rt)["checklist"]["items"]}

    def test_fds_needs_disksys_nes_does_not(self):
        api = self.api()
        self.emu("emulators/RetroArch/retroarch.exe")
        self.link(api, "smb_lost_levels", "Super Mario Bros. 2 (Japan).nes")
        self.assertFalse(self.items(api, "retroarch")["disksys"]["needed_now"])
        self.link(api, "smb_lost_levels", "Super Mario Bros. 2 (Japan).fds")
        it = self.items(api, "retroarch")["disksys"]
        self.assertTrue(it["needed_now"] and not it["present"] and it["can_add"])
        self.assertIn("disksys", [f["id"] for f in api.get_needed("linked")["needed"]["files"]])
        bad = self.src / "x.rom"; bad.write_bytes(b"\0" * 100)
        r = api.add_system_file("retroarch", "disksys", str(bad))
        self.assertFalse(r["ok"]); self.assertIn("8,192", r["error"])
        good = self.src / "disksys.rom"; good.write_bytes(b"\1" * 8192)
        r = api.add_system_file("retroarch", "disksys", str(good))
        self.assertTrue(r["ok"], r)
        self.assertTrue((self.tmp / "emulators/RetroArch/system/disksys.rom").is_file())
        self.assertTrue(self.items(api, "retroarch")["disksys"]["present"])
        self.assertEqual(api.get_needed("linked")["needed"]["files"], [])

    def test_prod_keys_added_once_for_all_switch_games(self):
        api = self.api()
        self.emu("emulators/Ryujinx/Ryujinx.exe")
        (self.tmp / "emulators/Ryujinx/portable").mkdir()
        self.link(api, "smo", "Super Mario Odyssey.nsp")
        it = self.items(api, "ryujinx")
        self.assertTrue(it["prod_keys"]["needed_now"] and not it["prod_keys"]["present"])
        self.assertFalse(it["firmware"]["present"]); self.assertTrue(it["firmware"]["manual"])
        k = self.src / "prod.keys"
        k.write_text("\n".join(f"key_{i} = {'ab' * 16}" for i in range(8)))
        r = api.add_system_file("ryujinx", "prod_keys", str(k))
        self.assertTrue(r["ok"], r)
        self.assertEqual(r["added"]["games"], 7)  # 5 Mario + 2 Paper Mario Switch games
        self.assertTrue((self.tmp / "emulators/Ryujinx/portable/system/prod.keys").is_file())
        lib = {g["id"]: g for g in api.get_library()["games"]}
        self.assertTrue(lib["smb_wonder"]["keys_ok"])
        self.assertTrue(lib["smo"]["keys_ok"])
        fw = self.tmp / "emulators/Ryujinx/portable/bis/system/Contents/registered/x.nca"
        fw.parent.mkdir(parents=True); fw.write_bytes(b"0")
        self.assertTrue(self.items(api, "ryujinx")["firmware"]["present"])

    def test_cemu_keys_only_for_wud(self):
        api = self.api()
        self.emu("emulators/Cemu/Cemu.exe")
        (self.tmp / "emulators/Cemu/portable").mkdir()
        self.link(api, "nsmbu", "nsmbu.wua")
        self.assertFalse(self.items(api, "cemu")["keys_txt"]["needed_now"])
        self.link(api, "sm3dw", "sm3dw.wux")
        self.assertTrue(self.items(api, "cemu")["keys_txt"]["needed_now"])
        bad = self.src / "keys.txt"; bad.write_text("hello")
        self.assertFalse(api.add_system_file("cemu", "keys_txt", str(bad))["ok"])
        bad.write_text("0123456789abcdef0123456789abcdef # my console\n")
        self.assertTrue(api.add_system_file("cemu", "keys_txt", str(bad))["ok"])
        self.assertTrue((self.tmp / "emulators/Cemu/portable/keys.txt").is_file())

    def test_add_without_emulator_explains(self):
        api = self.api()
        good = self.src / "disksys.rom"; good.write_bytes(b"\1" * 8192)
        r = api.add_system_file("retroarch", "disksys", str(good))
        self.assertFalse(r["ok"]); self.assertIn("emulator first", r["error"])

    def test_game_checklist_in_library(self):
        api = self.api()
        lib = {g["id"]: g for g in api.get_library()["games"]}
        self.assertEqual([i["id"] for i in lib["smo"]["checklist"]], ["prod_keys", "firmware"])
        self.assertEqual([i["id"] for i in lib["smb_lost_levels"]["checklist"]], ["disksys"])
        self.assertEqual(lib["smb1"]["checklist"], [])
        self.assertEqual(lib["sms"]["checklist"], [])
        setup = api.get_setup()["setup"]
        dol = next(r for r in setup["runners"] if r["runner_type"] == "dolphin")
        self.assertTrue(dol["checklist"]["nothing"]); self.assertTrue(dol["controller"]["auto"])


class ControllerTests(Base):
    def test_retroarch_cfg_keeps_other_settings(self):
        from coinblock import autoconfig
        exe = self.tmp / "RA/retroarch.exe"; exe.parent.mkdir(); exe.write_bytes(b"MZ")
        cfg = exe.parent / "retroarch.cfg"
        cfg.write_text('video_fullscreen = "false"\nmenu_driver = "ozone"\n')
        autoconfig.configure("retroarch", exe)
        txt = cfg.read_text()
        self.assertIn('video_fullscreen = "true"', txt)
        self.assertIn('input_autodetect_enable = "true"', txt)
        self.assertIn('menu_driver = "ozone"', txt)
        self.assertTrue((exe.parent / "retroarch.cfg.coinblock.bak").exists())

    def test_backup_from_mariohub_is_kept_as_the_original(self):
        from coinblock import autoconfig
        exe = self.tmp / "RA2/retroarch.exe"; exe.parent.mkdir(); exe.write_bytes(b"MZ")
        cfg = exe.parent / "retroarch.cfg"
        cfg.write_text('video_fullscreen = "true"\n')
        (exe.parent / "retroarch.cfg.mariohub.bak").write_text('video_fullscreen = "false"\n')
        autoconfig.configure("retroarch", exe)
        self.assertFalse((exe.parent / "retroarch.cfg.coinblock.bak").exists())
        self.assertIn('"false"', (exe.parent / "retroarch.cfg.mariohub.bak").read_text())

    def test_dolphin_portable_only(self):
        from coinblock import autoconfig
        exe = self.tmp / "D/Dolphin.exe"; exe.parent.mkdir(); exe.write_bytes(b"MZ")
        r = autoconfig.configure("dolphin", exe, owned=False)
        self.assertFalse(r["auto"]); self.assertFalse((exe.parent / "User").exists())
        r = autoconfig.configure("dolphin", exe, owned=True)
        gc = exe.parent / "User/Config/GCPadNew.ini"
        self.assertTrue(r["done"] and gc.exists() and (exe.parent / "portable.txt").exists())
        gc.write_text("[GCPad1]\nDevice = mine\n")
        r = autoconfig.configure("dolphin", exe, owned=True)          # keeps the player's own
        self.assertEqual(gc.read_text(), "[GCPad1]\nDevice = mine\n")
        autoconfig.configure("dolphin", exe, owned=True, overwrite=True)
        self.assertIn("XInput/0/Gamepad", gc.read_text())
        self.assertIn("Device = mine", (gc.parent / "GCPadNew.ini.coinblock.bak").read_text())

    def test_install_done_runs_autoconfig(self):
        from coinblock.api import Api
        ev = []
        api = Api(emit_js=lambda s: ev.append(json.loads(s)))
        exe = self.tmp / "emulators/Dolphin/Dolphin.exe"; exe.parent.mkdir(parents=True); exe.write_bytes(b"MZ")
        api._on_install_event({"type": "install_done", "key": "runner:dolphin", "ok": True,
                               "message": "Dolphin installed.", "path": str(exe)})
        self.assertTrue((exe.parent / "User/Config/WiimoteNew.ini").exists())
        done = [e for e in ev if e.get("type") == "install_done"][-1]
        self.assertIn("controller layout", done["message"])

    def test_guided_for_others(self):
        from coinblock.api import Api
        api = Api(emit_js=lambda s: None)
        self.assertFalse(api.setup_controller("cemu")["ok"])  # not installed yet
        exe = self.tmp / "emulators/Cemu/Cemu.exe"; exe.parent.mkdir(parents=True); exe.write_bytes(b"MZ")
        r = api.setup_controller("cemu")
        self.assertTrue(r["ok"]); self.assertFalse(r["result"]["auto"]); self.assertTrue(r["result"]["steps"])


if __name__ == "__main__":
    unittest.main()
