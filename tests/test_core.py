"""Core tests - run with:  python -m pytest tests  (or python tests/test_core.py)

Uses a temporary COINBLOCK_HOME and tiny fake "dumps" made of random bytes.
No real game data is involved.
"""
from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="coinblock_test_")).resolve()
        os.environ["COINBLOCK_HOME"] = str(self.tmp)
        (self.tmp / "manifest").mkdir()
        shutil.copy(ROOT / "manifest" / "games_manifest.json", self.tmp / "manifest" / "games_manifest.json")
        from coinblock import paths
        paths.ensure_layout()
        self.src = self.tmp / "src"
        self.src.mkdir()

    def tearDown(self):
        os.environ.pop("COINBLOCK_HOME", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_dump(self, name, size=300_000):
        p = self.src / name
        p.write_bytes(os.urandom(size))
        return p

    def write_manifest(self, mutate):
        mp = self.tmp / "manifest" / "games_manifest.json"
        data = json.loads(mp.read_text())
        mutate(data)
        mp.write_text(json.dumps(data))


class ManifestTests(Base):
    def test_manifest_valid_and_complete(self):
        from coinblock.manifest import load, ERA_GROUPS
        m = load()
        self.assertEqual(len(m.games), 33)
        ids = {g["id"] for g in m.games}
        self.assertEqual(len(ids), 33)
        for g in m.games:
            self.assertIn(g["era_group"], ERA_GROUPS)
            self.assertEqual(g["expected_sha256"], "")
            for k in ("executable_path", "build_tool_path", "build_args_template", "launch_args_template", "mod_folder"):
                self.assertIn(k, g["native_port"])
            for k in ("runner_type", "executable_path", "core_path", "args_template"):
                self.assertIn(k, g["emulator_fallback"])
        switch = [g for g in m.games if g["era_group"] == "switch"]
        self.assertEqual(len(switch), 7)
        self.assertTrue(all(g["requires_prod_keys"] for g in switch))
        counts = {e: sum(1 for g in m.games if g["era_group"] == e) for e in ERA_GROUPS}
        self.assertEqual(counts, {"2d_classics": 10, "n64_gc": 4, "ds_3ds": 4, "wii_wiiu": 8, "switch": 7})
        paper = [g["id"] for g in m.games if g.get("series") == "paper_mario"]
        self.assertEqual(paper, ["paper_mario", "ttyd", "super_paper_mario", "sticker_star", "color_splash",
                                 "origami_king", "ttyd_nx"])
        self.assertTrue(all(g.get("series") in ("mario", "paper_mario") for g in m.games))

    def test_validation_catches_errors(self):
        from coinblock.manifest import validate
        bad = {"games": [{"id": "x", "era_group": "nope", "accepted_extensions": ["sfc"], "expected_sha256": "abc"}]}
        problems = validate(bad)
        self.assertTrue(any("era_group" in p for p in problems))
        self.assertTrue(any("accepted_extensions" in p for p in problems))
        self.assertTrue(any("sha256" in p for p in problems))


class HashTests(Base):
    def test_sha256_progress_and_value(self):
        from coinblock.hashing import sha256_file
        p = self.fake_dump("a.sfc", 9 * 1024 * 1024 + 7)
        seen = []
        digest = sha256_file(p, progress=lambda d, t: seen.append((d, t)), min_interval=0)
        self.assertEqual(digest, hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(seen[-1][0], seen[-1][1])
        self.assertGreaterEqual(len(seen), 3)

    def test_cancel(self):
        from coinblock.hashing import sha256_file, HashCancelled
        p = self.fake_dump("a.sfc", 1024)
        ev = threading.Event(); ev.set()
        with self.assertRaises(HashCancelled):
            sha256_file(p, cancel=ev)


class IngestTests(Base):
    def setUp(self):
        super().setUp()
        from coinblock.state import State
        from coinblock.manifest import load
        self.state = State()
        self.m = load()

    def test_rejects_wrong_extension(self):
        from coinblock.ingest import ingest_game_file, IngestError
        p = self.fake_dump("game.iso")
        with self.assertRaises(IngestError):
            ingest_game_file(self.m.get("smw"), p, self.state)

    def test_ingest_copy_no_reference(self):
        from coinblock.ingest import ingest_game_file
        p = self.fake_dump("My SMW.sfc")
        events = []
        r = ingest_game_file(self.m.get("smw"), p, self.state, events.append)
        self.assertTrue(r.ok)
        self.assertEqual(r.hash_status, "no_reference")
        self.assertEqual(r.link_mode, "copy")
        self.assertTrue(Path(r.path).exists())
        self.assertIn(str(self.tmp / "user_files" / "smw"), r.path)
        self.assertEqual(r.sha256, hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertTrue(any(e["type"] == "ingest_progress" for e in events))
        self.assertEqual(self.state.game("smw")["file"]["sha256"], r.sha256)

    def test_hash_match_mismatch_and_bypass(self):
        from coinblock.ingest import ingest_game_file, IngestError
        from coinblock.manifest import load
        good = self.fake_dump("good.nes")
        good_hash = hashlib.sha256(good.read_bytes()).hexdigest()
        self.write_manifest(lambda d: [g.update(expected_sha256=[good_hash]) for g in d["games"] if g["id"] == "smb1"])
        game = load().get("smb1")
        self.assertEqual(ingest_game_file(game, good, self.state).hash_status, "match")
        bad = self.fake_dump("hack.nes")
        with self.assertRaises(IngestError):
            ingest_game_file(game, bad, self.state)
        self.state.update_game("smb1", bypass_hash_check=True)
        self.assertEqual(ingest_game_file(game, bad, self.state).hash_status, "mismatch_bypassed")
        # re-link removed the older copy we owned
        files = list((self.tmp / "user_files" / "smb1").glob("*.nes"))
        self.assertEqual([f.name for f in files], ["hack.nes"])

    def test_zip_extraction(self):
        from coinblock.ingest import ingest_game_file
        rom = os.urandom(50_000)
        z = self.src / "sml.zip"
        with zipfile.ZipFile(z, "w") as zf:
            zf.writestr("readme.txt", "hi")
            zf.writestr("sub/../Super Land.gb", rom)
        r = ingest_game_file(self.m.get("sml"), z, self.state)
        self.assertEqual(r.link_mode, "extracted")
        self.assertEqual(Path(r.path).name, "Super Land.gb")
        self.assertEqual(Path(r.path).parent, self.tmp / "user_files" / "sml")
        self.assertEqual(r.sha256, hashlib.sha256(rom).hexdigest())

    def test_large_file_hardlink_or_reference(self):
        from coinblock.ingest import ingest_game_file
        self.state.update_settings({"copy_size_limit_mb": 0})
        p = self.fake_dump("galaxy.rvz", 2048)
        r = ingest_game_file(self.m.get("smg"), p, self.state)
        self.assertIn(r.link_mode, ("hardlink", "reference"))

    def test_rpx_always_reference(self):
        from coinblock.ingest import ingest_game_file
        p = self.fake_dump("Redrock.rpx", 2048)
        r = ingest_game_file(self.m.get("sm3dw"), p, self.state)
        self.assertEqual(r.link_mode, "reference")
        self.assertEqual(Path(r.path), p.resolve())

    def test_keys(self):
        from coinblock.ingest import ingest_game_file, ingest_keys, IngestError
        from coinblock.launcher import compute_status
        r = ingest_game_file(self.m.get("smo"), self.fake_dump("odyssey.nsp"), self.state)
        self.assertTrue(r.needs_keys)
        self.assertEqual(compute_status(self.m.get("smo"), self.state)["status"], "needs_keys")
        bad = self.src / "prod.keys"; bad.write_text("nonsense")
        with self.assertRaises(IngestError):
            ingest_keys(self.m.get("smo"), bad, self.state)
        # fake key file with the right *shape* (random values, not real keys)
        bad.write_text("\n".join(f"fake_key_{i:02d} = {os.urandom(16).hex()}" for i in range(10)))
        ingest_keys(self.m.get("smo"), bad, self.state)
        self.assertNotEqual(compute_status(self.m.get("smo"), self.state)["status"], "needs_keys")

    def test_manager_async(self):
        from coinblock.ingest import IngestManager
        events = []
        mgr = IngestManager(self.state, events.append)
        p = self.fake_dump("sm64.z64", 6 * 1024 * 1024)
        self.assertTrue(mgr.start(self.m.get("sm64"), str(p)))
        self.assertTrue(mgr.busy("sm64"))   # returns immediately, work on a thread
        for _ in range(200):
            if any(e["type"] in ("ingest_done", "ingest_error") for e in events):
                break
            time.sleep(0.02)
        self.assertTrue(any(e["type"] == "ingest_done" for e in events), events[-3:])


class LauncherTests(Base):
    def setUp(self):
        super().setUp()
        from coinblock.state import State
        from coinblock.manifest import load
        self.state = State()
        self.m = load()

    def make_exe(self, rel):
        p = self.tmp / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("#!/bin/sh\necho ran \"$@\"\n")
        p.chmod(0o755)
        return p

    def test_render_args(self):
        from coinblock.launcher import render_args
        out = render_args(["-L", "{core}", "{rom}", "-f", "{unknown}"], {"core": "C:/a b/core.dll", "rom": "C:/x y/r.sfc"})
        self.assertEqual(out, ["-L", "C:/a b/core.dll", "C:/x y/r.sfc", "-f", "{unknown}"])
        self.assertEqual(render_args('-g "{rom}" -f', {"rom": "a b.wud"}), ["-g", "a b.wud", "-f"])

    def test_status_and_native_first(self):
        from coinblock.ingest import ingest_game_file
        from coinblock.launcher import compute_status, build_launch_command
        smw = self.m.get("smw")
        self.assertEqual(compute_status(smw, self.state)["status"], "needs_file")
        ingest_game_file(smw, self.fake_dump("smw.sfc"), self.state)
        st = compute_status(smw, self.state)
        self.assertEqual((st["mode"], st["status"]), ("emulator", "no_runner"))
        self.make_exe("emulators/RetroArch/retroarch.exe")
        self.make_exe("emulators/RetroArch/cores/snes9x_libretro.dll")
        st = compute_status(smw, self.state)
        self.assertEqual((st["mode"], st["status"]), ("emulator", "ready"))
        cmd = build_launch_command(smw, self.state)
        self.assertEqual(cmd["argv"][1:3], ["-L", str(self.tmp / "emulators/RetroArch/cores/snes9x_libretro.dll")])
        self.assertTrue(cmd["argv"][3].endswith("smw.sfc"))
        # native port appears -> native-first takes over
        self.make_exe("native_ports/smw/smw.exe")
        st = compute_status(smw, self.state)
        self.assertEqual((st["mode"], st["status"]), ("native", "ready"))
        # user override
        self.state.update_game("smw", mode="emulator")
        self.assertEqual(compute_status(smw, self.state)["mode"], "emulator")

    def test_process_lifecycle_and_setup_log(self):
        if os.name == "nt":
            self.skipTest("posix shell script fixture")
        from coinblock.ingest import ingest_game_file
        from coinblock.launcher import ProcessManager, build_launch_command, build_setup_command
        events = []
        started, exited = threading.Event(), threading.Event()
        pm = ProcessManager(events.append, started.set, exited.set)
        smw = self.m.get("smw")
        ingest_game_file(smw, self.fake_dump("smw.sfc"), self.state)
        self.make_exe("native_ports/smw/smw.exe")
        pm.launch(smw, build_launch_command(smw, self.state))
        self.assertTrue(exited.wait(5))
        self.assertTrue(started.is_set())
        self.assertTrue(any(e["type"] == "game_exited" and e["code"] == 0 for e in events))

        # background setup step with live log lines
        self.write_manifest(lambda d: [g["native_port"].update(build_tool_path="native_ports/smw/build.sh",
                                                               build_args_template=["--rom", "{rom}"])
                                       for g in d["games"] if g["id"] == "smw"])
        from coinblock.manifest import load
        smw = load().get("smw")
        tool = self.make_exe("native_ports/smw/build.sh")
        tool.write_text("#!/bin/sh\necho step1\necho step2 \"$2\"\n")
        done = threading.Event()
        pm.run_setup(smw, build_setup_command(smw, self.state), on_done=lambda c: done.set())
        self.assertTrue(done.wait(5))
        time.sleep(0.05)
        lines = [e["line"] for e in events if e["type"] == "build_log"]
        self.assertIn("step1", lines)
        self.assertTrue(any(l.startswith("step2 ") and l.endswith("smw.sfc") for l in lines))
        self.assertTrue(any(e["type"] == "build_done" and e["code"] == 0 for e in events))

    def test_keys_install(self):
        from coinblock.ingest import ingest_game_file, ingest_keys
        from coinblock.launcher import install_keys
        smo = self.m.get("smo")
        ingest_game_file(smo, self.fake_dump("smo.xci"), self.state)
        k = self.src / "prod.keys"
        k.write_text("\n".join(f"fake_{i} = {os.urandom(16).hex()}" for i in range(8)))
        ingest_keys(smo, k, self.state)
        install_keys(smo, self.state, smo["emulator_fallback"])
        self.assertTrue((self.tmp / "emulators/Ryujinx/portable/system/prod.keys").exists())


class ApiTests(Base):
    def test_library_payload_is_json(self):
        from coinblock.api import Api
        events = []
        api = Api(emit_js=events.append)
        lib = api.get_library()
        self.assertTrue(lib["ok"], lib)
        self.assertEqual(len(lib["games"]), 33)
        json.dumps(lib)
        self.assertTrue(all(g["status"] == "needs_file" for g in lib["games"]))
        self.assertIsNone(api.get_cover("smw"))
        r = api.set_mode("smw", "native"); self.assertTrue(r["ok"])
        self.assertTrue(api.play("smw")["ok"] is False)

    def test_drop_flow(self):
        from coinblock.api import Api
        events = []
        api = Api(emit_js=lambda s: events.append(json.loads(s)))
        p = self.fake_dump("drop.sfc")
        api.set_drop_target("smw")
        api._handle_native_drop({"dataTransfer": {"files": [{"name": "drop.sfc", "pywebviewFullPath": str(p)}]}})
        for _ in range(200):
            if any(e["type"] == "library_changed" for e in events):
                break
            time.sleep(0.02)
        self.assertTrue(any(e["type"] == "ingest_done" for e in events), events)
        self.assertTrue(api.get_library()["games"][4]["linked"])

    def test_no_copyrighted_payload_shipped(self):
        banned = {".nes", ".fds", ".sfc", ".smc", ".gb", ".gbc", ".z64", ".n64", ".v64", ".iso", ".gcm", ".rvz",
                  ".wbfs", ".wia", ".gcz", ".ciso", ".nds", ".3ds", ".cci", ".cxi", ".wud", ".wux", ".wua", ".rpx",
                  ".nsp", ".xci", ".nsz", ".xcz", ".keys", ".bin", ".rom"}
        hits = [p for p in ROOT.rglob("*") if p.is_file() and p.suffix.lower() in banned and ".git" not in p.parts]
        self.assertEqual(hits, [])


class RunnerSettingsTests(Base):
    """Emulators / cores / native ports picked in the UI (stored in state.json)."""

    def setUp(self):
        super().setUp()
        from coinblock.state import State
        from coinblock.manifest import load
        self.state = State()
        self.m = load()
        # a folder outside the CoinBlock Launcher folder, like C:\\Emulators (absolute picks)
        self.ext = Path(tempfile.mkdtemp(prefix="coinblock_ext_")).resolve()
        self.addCleanup(shutil.rmtree, self.ext, True)

    def make_file(self, path, text="x"):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)
        return p

    def test_validate_pick(self):
        from coinblock.runners import validate_pick, PickError
        exe = self.make_file(self.ext / "Dolphin" / "Dolphin.exe")
        self.assertEqual(validate_pick(str(exe), "exe"), exe)
        self.assertEqual(validate_pick(f'"{exe}"', "exe"), exe)          # quotes from "Copy as path"
        with self.assertRaises(PickError):
            validate_pick(str(self.ext / "nope.exe"), "exe")             # missing
        with self.assertRaises(PickError):
            validate_pick(str(self.ext / "Dolphin"), "exe")              # folder
        with self.assertRaises(PickError):
            validate_pick(str(self.make_file(self.ext / "readme.txt")), "exe")
        with self.assertRaises(PickError):
            validate_pick(str(exe), "core")                               # cores must be .dll
        with self.assertRaises(PickError):
            validate_pick("", "exe")
        core = self.make_file(self.ext / "snes9x_libretro.dll")
        self.assertEqual(validate_pick(str(core), "core"), core)
        bat = self.make_file(self.ext / "build.bat")
        self.assertEqual(validate_pick(str(bat), "tool"), bat)
        with self.assertRaises(PickError):
            validate_pick(str(bat), "exe")

    def test_storable_relative_inside_base_absolute_outside(self):
        from coinblock.runners import storable
        inside = self.make_file(self.tmp / "emulators" / "Cemu" / "Cemu.exe")
        outside = self.make_file(self.ext / "Cemu.exe")
        self.assertEqual(storable(inside), "emulators/Cemu/Cemu.exe")
        self.assertEqual(storable(outside), str(outside.resolve()))

    def test_parse_and_format_args(self):
        from coinblock.runners import parse_args, format_args, PickError
        self.assertEqual(parse_args('-b -e "{rom}" --dir C:\\Games\\x'), ["-b", "-e", "{rom}", "--dir", "C:\\Games\\x"])
        self.assertEqual(parse_args('--path "C:\\My Games\\a b" ""'), ["--path", "C:\\My Games\\a b", ""])
        self.assertEqual(parse_args('["-f", "{rom}"]'), ["-f", "{rom}"])
        self.assertEqual(parse_args("   "), [])
        with self.assertRaises(PickError):
            parse_args('-f "{rom}')
        tpl = ["-L", "{core}", "C:\\a b\\c.sfc", "", "-f"]
        self.assertEqual(parse_args(format_args(tpl)), tpl)

    def test_resolution_order_user_then_manifest_then_none(self):
        from coinblock.ingest import ingest_game_file
        from coinblock.launcher import compute_status, build_launch_command
        from coinblock.runners import effective_emulator
        smg = self.m.get("smg")
        ingest_game_file(smg, self.fake_dump("smg.rvz"), self.state)
        # nothing anywhere -> not configured
        eff = effective_emulator(smg, self.state)
        self.assertEqual(eff["_exe_source"], "manifest_missing")
        self.assertEqual(compute_status(smg, self.state)["status"], "no_runner")
        # manifest relative path present -> used
        manifest_exe = self.make_file(self.tmp / "emulators" / "Dolphin" / "Dolphin.exe")
        self.assertEqual(effective_emulator(smg, self.state)["_exe_source"], "manifest")
        # user pick (absolute, outside the folder) wins over the manifest path
        picked = self.make_file(self.ext / "Dolphin-x64" / "Dolphin.exe")
        self.state.update_runner("dolphin", executable_path=str(picked))
        eff = effective_emulator(smg, self.state)
        self.assertEqual((eff["_exe_source"], eff["executable_path"]), ("user", str(picked)))
        cmd = build_launch_command(smg, self.state)
        self.assertEqual(cmd["argv"][0], str(picked))
        self.assertEqual(cmd["cwd"], str(picked.parent))
        # picked file disappears -> falls back to the manifest path
        picked.unlink()
        self.assertEqual(effective_emulator(smg, self.state)["_exe_source"], "manifest")
        # ...and with neither present the missing pick is reported
        manifest_exe.unlink()
        self.assertEqual(effective_emulator(smg, self.state)["_exe_source"], "user_missing")
        self.assertEqual(compute_status(smg, self.state)["status"], "no_runner")

    def test_retroarch_cores_follow_picked_runner_and_explicit_core(self):
        from coinblock.ingest import ingest_game_file
        from coinblock.launcher import compute_status, build_launch_command
        smw = self.m.get("smw")
        ingest_game_file(smw, self.fake_dump("smw.sfc"), self.state)
        ra = self.make_file(self.ext / "RetroArch-Win64" / "retroarch.exe")
        self.state.update_runner("retroarch", executable_path=str(ra))
        st = compute_status(smw, self.state)
        self.assertEqual(st["status"], "no_runner")          # core still missing
        self.assertFalse(st["emulator"]["core_found"])
        core = self.make_file(ra.parent / "cores" / "snes9x_libretro.dll")
        self.assertEqual(compute_status(smw, self.state)["status"], "ready")
        self.assertEqual(build_launch_command(smw, self.state)["argv"][1:3], ["-L", str(core)])
        # an explicitly picked core wins over the runner's cores folder
        other = self.make_file(self.ext / "mycores" / "snes9x_libretro.dll")
        self.state.set_core("snes9x_libretro.dll", str(other))
        self.assertEqual(build_launch_command(smw, self.state)["argv"][2], str(other))

    def test_native_override_exe_args_and_build_tool(self):
        from coinblock.ingest import ingest_game_file
        from coinblock.launcher import compute_status, build_launch_command, build_setup_command
        nsmbu = self.m.get("nsmbu")
        ingest_game_file(nsmbu, self.fake_dump("Game.wud"), self.state)
        self.assertEqual(compute_status(nsmbu, self.state)["mode"], "emulator")
        # a build tool alone -> native mode, SETUP until the exe exists
        tool = self.make_file(self.ext / "port" / "prepare.bat")
        self.state.update_native("nsmbu", build_tool_path=str(tool), build_args_template=["--in", "{rom}"])
        st = compute_status(nsmbu, self.state)
        self.assertEqual((st["mode"], st["status"]), ("native", "needs_setup"))
        cmd = build_setup_command(nsmbu, self.state)
        self.assertIn(str(tool), cmd["argv"])
        self.assertEqual(cmd["argv"][-2], "--in")
        # pick the exe + custom launch args
        exe = self.make_file(self.ext / "port" / "nsmbu-pc.exe")
        self.state.update_native("nsmbu", executable_path=str(exe), launch_args_template=["--rom", "{rom}", "--fullscreen"])
        st = compute_status(nsmbu, self.state)
        self.assertEqual((st["mode"], st["status"]), ("native", "ready"))
        argv = build_launch_command(nsmbu, self.state)["argv"]
        self.assertEqual(argv[0], str(exe))
        self.assertEqual(argv[1], "--rom")
        self.assertTrue(argv[2].endswith("Game.wud"))
        self.assertEqual(argv[3], "--fullscreen")
        # reset -> back to the manifest (exe not present) -> emulator fallback
        self.state.update_native("nsmbu", executable_path=None, build_tool_path=None,
                                 launch_args_template=None, build_args_template=None)
        self.assertEqual(compute_status(nsmbu, self.state)["mode"], "emulator")
        self.assertNotIn("native", self.state.game("nsmbu"))

    def test_keys_dir_follows_picked_switch_emulator(self):
        from coinblock.ingest import ingest_game_file, ingest_keys
        from coinblock.launcher import install_keys
        from coinblock.runners import effective_emulator
        smo = self.m.get("smo")
        ingest_game_file(smo, self.fake_dump("smo.nsp"), self.state)
        k = self.src / "prod.keys"
        k.write_text("\n".join(f"fake_{i} = {os.urandom(16).hex()}" for i in range(8)))
        ingest_keys(smo, k, self.state)
        exe = self.make_file(self.ext / "Ryujinx" / "Ryujinx.exe")
        (exe.parent / "portable").mkdir()
        self.state.update_runner("ryujinx", executable_path=str(exe))
        sec = effective_emulator(smo, self.state)
        self.assertEqual(Path(sec["keys_install_dir"]), exe.parent / "portable" / "system")
        install_keys(smo, self.state, sec)
        self.assertTrue((exe.parent / "portable" / "system" / "prod.keys").exists())

    def test_settings_persist_and_manifest_untouched(self):
        from coinblock.state import State
        mpath = self.tmp / "manifest" / "games_manifest.json"
        before = hashlib.sha256(mpath.read_bytes()).hexdigest()
        exe = self.make_file(self.ext / "melonDS.exe")
        self.state.update_runner("melonds", executable_path=str(exe), args_template=["{rom}"])
        self.state.set_core("mesen_libretro.dll", "emulators/x/mesen_libretro.dll")
        self.state.update_native("sm64", executable_path="native_ports/sm64/sm64ex.exe")
        again = State()
        self.assertEqual(again.runner("melonds"), {"executable_path": str(exe), "args_template": ["{rom}"]})
        self.assertEqual(again.core("mesen_libretro.dll")["path"], "emulators/x/mesen_libretro.dll")
        self.assertEqual(again.native_override("sm64")["executable_path"], "native_ports/sm64/sm64ex.exe")
        self.assertEqual(hashlib.sha256(mpath.read_bytes()).hexdigest(), before)
        self.assertTrue(str(again.path).startswith(str(self.tmp / "user_files" / "_coinblock")))

    def test_auto_detect(self):
        from coinblock.runners import auto_detect, effective_emulator, effective_native
        self.make_file(self.tmp / "emulators" / "dolphin-2506-x64" / "Dolphin-x64" / "Dolphin.exe")
        ra = self.make_file(self.tmp / "emulators" / "RA" / "retroarch.exe")
        self.make_file(ra.parent / "cores" / "gambatte_libretro.dll")
        self.make_file(self.tmp / "emulators" / "loose" / "mesen_libretro.dll")
        self.make_file(self.tmp / "native_ports" / "sm64" / "build" / "sm64.us.f3dex2e.exe")
        self.make_file(self.tmp / "native_ports" / "sm64" / "unins000.exe")      # ignored
        self.make_file(self.tmp / "native_ports" / "smw" / "a.exe")              # two candidates:
        self.make_file(self.tmp / "native_ports" / "smw" / "b.exe")              # ambiguous, skipped
        # an existing working pick must not be overridden
        cemu = self.make_file(self.ext / "Cemu" / "Cemu.exe")
        self.make_file(self.tmp / "emulators" / "Cemu" / "Cemu.exe")
        self.state.update_runner("cemu", executable_path=str(cemu))
        found = auto_detect(self.m.games, self.state, search_common=False)
        kinds = {(f["kind"], f["id"]) for f in found}
        self.assertIn(("runner", "dolphin"), kinds)
        self.assertIn(("runner", "retroarch"), kinds)
        self.assertIn(("core", "mesen_libretro.dll"), kinds)
        self.assertIn(("native", "sm64"), kinds)
        self.assertNotIn(("native", "smw"), kinds)
        self.assertNotIn(("runner", "cemu"), kinds)
        self.assertNotIn(("core", "gambatte_libretro.dll"), kinds)   # already found via RetroArch's cores folder
        self.assertEqual(self.state.runner("dolphin")["executable_path"], "emulators/dolphin-2506-x64/Dolphin-x64/Dolphin.exe")
        self.assertEqual(effective_emulator(self.m.get("sml"), self.state)["_core_source"], "runner_folder")
        self.assertEqual(effective_emulator(self.m.get("smb1"), self.state)["_core_source"], "user")
        self.assertTrue(effective_native(self.m.get("sm64"), self.state)["executable_path"].endswith("sm64.us.f3dex2e.exe"))
        self.assertEqual(self.state.runner("cemu")["executable_path"], str(cemu))
        self.assertEqual(auto_detect(self.m.games, self.state, search_common=False), [])   # idempotent


class SetupApiTests(Base):
    def test_setup_flow_updates_badges(self):
        from coinblock.api import Api
        events = []
        api = Api(emit_js=lambda s: events.append(json.loads(s)))
        setup = api.get_setup()
        self.assertTrue(setup["ok"], setup)
        json.dumps(setup)
        rts = [r["runner_type"] for r in setup["setup"]["runners"]]
        self.assertEqual(rts, ["retroarch", "dolphin", "cemu", "melonds", "azahar", "ryujinx"])
        ra = setup["setup"]["runners"][0]
        self.assertEqual(sorted(c["name"] for c in ra["cores"]),
                         ["gambatte_libretro.dll", "mesen_libretro.dll", "mupen64plus_next_libretro.dll", "snes9x_libretro.dll"])
        self.assertFalse(setup["setup"]["any_configured"])
        self.assertFalse(setup["setup"]["setup_complete"])
        # link a dump, then set the emulator from the UI -> NO RUNNER becomes READY
        from coinblock.ingest import ingest_game_file
        ingest_game_file(api._game("smg"), self.fake_dump("smg.rvz"), api._state)
        status = lambda gid: next(g for g in api.get_library()["games"] if g["id"] == gid)["status"]
        self.assertEqual(status("smg"), "no_runner")
        bad = api.set_runner_path("dolphin", str(self.src / "missing.exe"))
        self.assertFalse(bad["ok"])
        exe = self.src / "Dolphin.exe"; exe.write_text("x")
        r = api.set_runner_path("dolphin", str(exe))
        self.assertTrue(r["ok"], r)
        self.assertTrue(any(e["type"] == "library_changed" for e in events))
        self.assertEqual(status("smg"), "ready")
        self.assertTrue(r["setup"]["any_configured"])
        self.assertFalse(api.set_runner_path("notarunner", str(exe))["ok"])
        # launch args override + reset
        self.assertTrue(api.set_runner_args("dolphin", '-e "{rom}"')["ok"])
        self.assertEqual(api._state.runner("dolphin")["args_template"], ["-e", "{rom}"])
        self.assertFalse(api.set_runner_args("dolphin", '-e "{rom}')["ok"])
        api.set_runner_args("dolphin", None)
        self.assertNotIn("args_template", api._state.runner("dolphin"))
        api.clear_runner("dolphin")
        self.assertEqual(status("smg"), "no_runner")
        # cores
        dll = self.src / "mesen_libretro.dll"; dll.write_text("x")
        self.assertTrue(api.set_core_path("mesen_libretro.dll", str(dll))["ok"])
        self.assertFalse(api.set_core_path("mesen_libretro.dll", str(exe))["ok"])
        self.assertFalse(api.set_core_path("unknown_libretro.dll", str(dll))["ok"])
        self.assertTrue(api.clear_core("mesen_libretro.dll")["ok"])
        # wizard flag
        api.complete_setup(True)
        self.assertTrue(api.get_setup()["setup"]["setup_complete"])

    def test_native_config_api(self):
        from coinblock.api import Api
        api = Api(emit_js=lambda s: None)
        cfg = api.get_native_config("smo")["native"]
        self.assertEqual(cfg["launch_args"], "{rom}")
        self.assertEqual(cfg["build_args"], "--input {rom} --keys {keys} --out {exe_dir}")
        self.assertFalse(cfg["executable_found"])
        exe = self.src / "smo-recomp.exe"; exe.write_text("x")
        r = api.set_native_config("smo", {"executable_path": str(exe), "launch_args": '"{rom}" --fs'})
        self.assertTrue(r["ok"], r)
        self.assertTrue(r["native"]["executable_found"])
        self.assertEqual(r["native"]["launch_args"], "{rom} --fs")
        self.assertTrue(r["native"]["launch_args_overridden"])
        self.assertEqual(r["status"]["mode"], "native")
        # saving the default text again is not an override
        r = api.set_native_config("smo", {"launch_args": "{rom}"})
        self.assertFalse(r["native"]["launch_args_overridden"])
        self.assertFalse(api.set_native_config("smo", {"executable_path": str(self.src)})["ok"])
        self.assertFalse(api.set_native_config("smo", {"bogus": 1})["ok"])
        r = api.set_native_config("smo", {"executable_path": None})
        self.assertFalse(r["native"]["executable_found"])


class PathsTests(unittest.TestCase):
    """First-run seeding and the frozen (PyInstaller onefile / onedir) layout."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="coinblock_paths_")).resolve()
        self._env = os.environ.pop("COINBLOCK_HOME", None)
        self._saved = {k: getattr(sys, k) for k in ("frozen", "_MEIPASS") if hasattr(sys, k)}
        self._exe = sys.executable

    def tearDown(self):
        for k in ("frozen", "_MEIPASS"):
            if k in self._saved:
                setattr(sys, k, self._saved[k])
            elif hasattr(sys, k):
                delattr(sys, k)
        sys.executable = self._exe
        if self._env is not None:
            os.environ["COINBLOCK_HOME"] = self._env
        shutil.rmtree(self.tmp, ignore_errors=True)

    def fake_bundle(self):
        meipass = self.tmp / "_MEI12345"
        (meipass / "default_manifest").mkdir(parents=True)
        shutil.copy(ROOT / "manifest" / "games_manifest.json", meipass / "default_manifest" / "games_manifest.json")
        shutil.copytree(ROOT / "ui", meipass / "ui")
        (meipass / "default_data" / "emulators").mkdir(parents=True)
        (meipass / "default_data" / "emulators" / "README.txt").write_text("emulators readme")
        return meipass

    def freeze(self, exe_path, meipass):
        sys.frozen = True
        sys._MEIPASS = str(meipass)
        sys.executable = str(exe_path)

    def test_first_run_from_source_home(self):
        from coinblock import paths
        os.environ["COINBLOCK_HOME"] = str(self.tmp / "lib")
        try:
            info = paths.ensure_layout()
            self.assertTrue(info["manifest_created"])
            for d in paths.USER_DATA_DIRS:
                self.assertTrue((self.tmp / "lib" / d).is_dir())
            mp = self.tmp / "lib" / "manifest" / "games_manifest.json"
            self.assertTrue(mp.is_file())
            mp.write_text('{"games": []}')                       # player's edits are never overwritten
            self.assertFalse(paths.ensure_layout()["manifest_created"])
            self.assertEqual(mp.read_text(), '{"games": []}')
        finally:
            os.environ.pop("COINBLOCK_HOME", None)

    def test_frozen_onefile_layout(self):
        from coinblock import paths
        from coinblock.manifest import load
        meipass = self.fake_bundle()
        exe_dir = self.tmp / "Downloads" / "CoinBlock Launcher"
        exe_dir.mkdir(parents=True)
        self.freeze(exe_dir / "CoinBlockLauncher.exe", meipass)
        self.assertEqual(paths.base_dir(), exe_dir.resolve())
        self.assertEqual(paths.resource_dir(), meipass)
        self.assertEqual(paths.ui_dir(), meipass / "ui")
        self.assertTrue((paths.ui_dir() / "index.html").is_file())
        self.assertEqual(paths.bundled_manifest_path(), meipass / "default_manifest" / "games_manifest.json")
        self.assertTrue(paths.ensure_layout()["manifest_created"])
        for d in paths.USER_DATA_DIRS:
            self.assertTrue((exe_dir / d).is_dir(), d)
        self.assertEqual(len(load().games), 33)
        self.assertEqual((exe_dir / "emulators" / "README.txt").read_text(), "emulators readme")
        self.assertEqual(paths.state_path(), exe_dir.resolve() / "user_files" / "_coinblock" / "state.json")
        self.assertFalse(any(p.name == "manifest" for p in meipass.iterdir()))   # nothing written into the bundle

    def test_frozen_onedir_uses_parent_folder(self):
        from coinblock import paths
        meipass = self.fake_bundle()
        root = self.tmp / "CoinBlock Launcher"
        (root / "manifest").mkdir(parents=True)
        app = root / "CoinBlockLauncher_app"
        app.mkdir()
        self.freeze(app / "CoinBlockLauncher.exe", meipass)
        self.assertEqual(paths.base_dir(), root.resolve())
        # a stray "manifest" folder above a onefile exe is NOT adopted
        other = self.tmp / "Games" / "CoinBlock Launcher"
        other.mkdir(parents=True)
        (self.tmp / "Games" / "manifest").mkdir()
        self.freeze(other / "CoinBlockLauncher.exe", meipass)
        self.assertEqual(paths.base_dir(), other.resolve())


    def test_frozen_onedir_old_mariohub_folder_still_works(self):
        from coinblock import paths
        meipass = self.fake_bundle()
        root = self.tmp / "Old"
        (root / "manifest").mkdir(parents=True)
        app = root / "MarioHub_app"          # folder build from MarioHub 1.11 and older
        app.mkdir()
        self.freeze(app / "MarioHub.exe", meipass)
        self.assertEqual(paths.base_dir(), root.resolve())


class RenameCompatTests(unittest.TestCase):
    """A MarioHub library keeps working after the rename to CoinBlock Launcher."""

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="coinblock_compat_")).resolve()
        self._env = {k: os.environ.pop(k, None) for k in ("COINBLOCK_HOME", "MARIOHUB_HOME")}

    def tearDown(self):
        for k, v in self._env.items():
            os.environ.pop(k, None)
            if v is not None:
                os.environ[k] = v
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_old_home_variable_is_honoured(self):
        from coinblock import paths
        os.environ["MARIOHUB_HOME"] = str(self.tmp / "old")
        self.assertEqual(paths.base_dir(), (self.tmp / "old").resolve())
        os.environ["COINBLOCK_HOME"] = str(self.tmp / "new")
        self.assertEqual(paths.base_dir(), (self.tmp / "new").resolve())

    def test_old_internal_folder_is_moved_with_settings_and_covers(self):
        from coinblock import paths
        from coinblock.state import State
        os.environ["COINBLOCK_HOME"] = str(self.tmp)
        old = self.tmp / "user_files" / "_mariohub"
        (old / "covers").mkdir(parents=True)
        (old / "covers" / "smb1.png").write_bytes(b"png")
        (old / "state.json").write_text(json.dumps({"settings": {"theme": "light"}}))
        self.assertEqual(paths.state_path(), old / "state.json")     # read in place before the move
        paths.ensure_layout()
        new = self.tmp / "user_files" / "_coinblock"
        self.assertFalse(old.exists())
        self.assertEqual(paths.internal_dir(), new)
        self.assertEqual((new / "covers" / "smb1.png").read_bytes(), b"png")
        self.assertEqual(State().settings.get("theme"), "light")

    def test_both_folders_keep_the_new_one_and_delete_nothing(self):
        from coinblock import paths
        os.environ["COINBLOCK_HOME"] = str(self.tmp)
        old = self.tmp / "user_files" / "_mariohub"
        new = self.tmp / "user_files" / "_coinblock"
        old.mkdir(parents=True); new.mkdir(parents=True)
        self.assertFalse(paths.migrate_internal_dir())
        self.assertTrue(old.exists())
        self.assertEqual(paths.internal_dir(), new)

    def test_failed_move_falls_back_to_the_old_folder(self):
        from unittest import mock
        from coinblock import paths
        os.environ["COINBLOCK_HOME"] = str(self.tmp)
        old = self.tmp / "user_files" / "_mariohub"
        old.mkdir(parents=True)
        with mock.patch("coinblock.paths.os.replace", side_effect=PermissionError("in use")):
            self.assertFalse(paths.migrate_internal_dir())
        self.assertEqual(paths.internal_dir(), old)



class VersionTests(unittest.TestCase):
    """Date-based versions (CalVer YYYY.MM.DD[.N]) and the exe's Windows version resource."""

    def test_calver_and_exe_metadata_agree(self):
        import re
        from coinblock import APP_NAME, __version__
        self.assertEqual(APP_NAME, "CoinBlock Launcher")
        self.assertRegex(__version__, r"^\d{4}\.\d{2}\.\d{2}(\.\d+)?$")
        parts = tuple(int(x) for x in __version__.split("."))
        self.assertGreater(parts, (1, 11, 1))                      # newer than the last semver release
        info = (ROOT / "packaging" / "version_info.txt").read_text(encoding="utf-8")
        self.assertIn(f"filevers=({', '.join(str(x) for x in (parts + (0,))[:4])})", info)
        self.assertIn(f"StringStruct('ProductVersion', '{__version__}')", info)
        self.assertIn("StringStruct('ProductName', 'CoinBlock Launcher')", info)


if __name__ == "__main__":
    unittest.main(verbosity=2)
