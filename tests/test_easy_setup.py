"""'Super easy setup' features: Find my games, one-press installs, GitHub fallback. No network."""
from __future__ import annotations

import io
import json
import time
import unittest
from pathlib import Path
from unittest import mock

from test_core import Base


def wait_for(pred, timeout=10.0):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(0.05)
    return False


class FindMyGamesTests(Base):
    def make(self, rel, size=200_000):
        p = self.src / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"\0" * size)
        return p

    def test_scan_matches_and_skips(self):
        from coinblock.api import Api
        self.make("NES/Super Mario Bros. 3 (USA).nes")
        self.make("NES/Super Mario Bros. 3 (USA) [b].nes", 1000)         # smaller copy -> counted as 'others'
        self.make("SNES/Super Mario World (USA).sfc")
        self.make("GC/GMSE01.rvz")
        self.make("Switch/Super Mario Odyssey [0100000000010000].nsp")
        self.make("Switch/prod.keys", 100)
        self.make("Other/Mario Kart 8.nsp")
        self.make("Other/readme.txt")
        api = Api(emit_js=lambda s: None)
        r = api.scan_folder(str(self.src))
        self.assertTrue(r["ok"], r)
        got = {m["game_id"]: m for m in r["matches"]}
        self.assertEqual(set(got), {"smb3", "smw", "sms", "smo"})
        self.assertEqual(got["smb3"]["others"], 1)
        self.assertTrue(got["smb3"]["name"].endswith("(USA).nes"))
        self.assertEqual(r["needs_keys"], ["smo"])
        self.assertEqual(len(r["keys"]), 1)

    def test_scan_bad_folder(self):
        from coinblock.api import Api
        r = Api(emit_js=lambda s: None).scan_folder(str(self.src / "nope"))
        self.assertFalse(r["ok"])

    def test_link_many_links_everything_and_keys(self):
        from coinblock.api import Api
        ev = []
        api = Api(emit_js=lambda s: ev.append(json.loads(s)))
        a = self.fake_dump("Super Mario World (USA).sfc")
        b = self.fake_dump("Super Mario Odyssey.nsp")
        k = self.src / "prod.keys"
        k.write_text("\n".join(f"key_{i} = {'ab' * 16}" for i in range(8)))
        r = api.link_many([{"game_id": "smw", "path": str(a)}, {"game_id": "smo", "path": str(b)},
                           {"game_id": "nope", "path": "x"}], str(k))
        self.assertEqual(r["started"], 2)
        self.assertTrue(wait_for(lambda: any(e["type"] == "batch_done" for e in ev)))
        lib = {g["id"]: g for g in api.get_library()["games"]}
        self.assertTrue(lib["smw"]["linked"])
        self.assertTrue(lib["smo"]["linked"])
        self.assertTrue(lib["smo"]["keys_ok"])
        self.assertFalse(any(e["type"] == "need_keys" for e in ev))

    def test_link_many_empty(self):
        from coinblock.api import Api
        self.assertFalse(Api(emit_js=lambda s: None).link_many([])["ok"])


class OnePressInstallTests(Base):
    def test_needed_only_for_linked_games(self):
        from coinblock.api import Api
        api = Api(emit_js=lambda s: None)
        self.assertEqual(api.get_needed("linked")["needed"]["labels"], [])
        allneed = api.get_needed("all")["needed"]
        # native first: emulators only for games with no one-click port (or a port that needs extracted files)
        self.assertEqual(set(allneed["runners"]), {"retroarch", "dolphin", "cemu", "azahar", "ryujinx"})
        self.assertEqual(len(allneed["ports"]), 19)
        api._state.update_game("smw", file={"path": "x"})
        n = api.get_needed("linked")["needed"]
        self.assertEqual(n["runners"], [])
        self.assertEqual([p["game_id"] for p in n["ports"]], ["smw"])
        # proven ports only -> SMW falls back to RetroArch
        self.assertEqual(api._needed("linked", community=False)["runners"], ["retroarch"])
        # player chose emulator for this game -> emulator
        api._state.update_game("smw", mode="emulator")
        self.assertEqual(api.get_needed("linked")["needed"]["runners"], ["retroarch"])

    def test_core_needed_when_retroarch_present(self):
        from coinblock.api import Api
        api = Api(emit_js=lambda s: None)
        ra = self.tmp / "emulators" / "RA" / "retroarch.exe"
        ra.parent.mkdir(parents=True)
        ra.write_bytes(b"x")
        api.set_runner_path("retroarch", str(ra))
        api._state.update_game("sm64", file={"path": "x"})
        api._state.update_game("sm64", mode="emulator")
        need = api.get_needed("linked")["needed"]
        self.assertEqual(need["runners"], [])
        self.assertEqual(need["cores"], ["mupen64plus_next_libretro.dll"])

    def test_install_needed_starts_each(self):
        from coinblock.api import Api
        api = Api(emit_js=lambda s: None)
        api._state.update_game("smw", file={"path": "x"})
        api._state.update_game("smg", file={"path": "x"})
        api._state.update_game("smo", file={"path": "x"})
        with mock.patch.object(api._installs, "install_runner", side_effect=lambda rt: f"runner:{rt}") as m, \
             mock.patch.object(api._installs, "install_port", side_effect=lambda g, i: f"native:{g}") as mp:
            r = api.install_needed("linked", True)
        # SMW: port. Galaxy: Nebula is a setup program, so Dolphin. Odyssey: port + Ryujinx backup (needs ExeFS/RomFS).
        self.assertEqual(sorted(r["keys"]), ["native:smo", "native:smw", "runner:dolphin", "runner:ryujinx"])
        self.assertEqual(m.call_count, 2)
        self.assertEqual(mp.call_count, 2)

    def test_install_needed_defaults_to_proven_only(self):
        from coinblock.api import Api
        api = Api(emit_js=lambda s: None)
        api._state.update_game("smw", file={"path": "x"})
        api._state.update_game("smo", file={"path": "x"})
        with mock.patch.object(api._installs, "install_runner", side_effect=lambda rt: f"runner:{rt}"), \
             mock.patch.object(api._installs, "install_port", side_effect=lambda g, i: f"native:{g}") as mp:
            r = api.install_needed("linked")
        self.assertEqual(mp.call_count, 0)  # both games only have unreviewed one-click ports
        self.assertEqual(sorted(r["keys"]), ["runner:retroarch", "runner:ryujinx"])


class GithubFallbackTests(unittest.TestCase):
    def test_html_fallback_when_api_refuses(self):
        from coinblock import installer

        class Resp(io.BytesIO):
            def __init__(self, body, url):
                super().__init__(body.encode())
                self._url = url
            def geturl(self):
                return self._url
            def __enter__(self):
                return self
            def __exit__(self, *a):
                return False

        def fake_open(url, timeout=30):
            if "api.github.com" in url:
                raise OSError("403 rate limit")
            if url.endswith("/releases/latest"):
                return Resp("", "https://github.com/o/r/releases/tag/v2.0")
            return Resp('<a href="/o/r/releases/download/v2.0/game-linux.zip"></a>'
                        '<a href="/o/r/releases/download/v2.0/game-Windows-x64.zip"></a>', url)

        with mock.patch.object(installer, "_open", fake_open):
            url = installer.resolve_url({"kind": "github", "repo": "o/r", "asset": r"Windows-x64\.zip$"})
        self.assertEqual(url, "https://github.com/o/r/releases/download/v2.0/game-Windows-x64.zip")

    def test_pinned_when_everything_fails(self):
        from coinblock import installer
        with mock.patch.object(installer, "_open", side_effect=OSError("offline")):
            self.assertEqual(installer.resolve_url({"kind": "github", "repo": "o/r", "asset": "x",
                                                    "pinned_url": "https://github.com/p.zip"}), "https://github.com/p.zip")
            with self.assertRaises(installer.InstallError):
                installer.resolve_url({"kind": "github", "repo": "o/r", "asset": "x"})


class LinkManyBadKeysTests(Base):
    def test_bad_keys_reported_not_swallowed(self):
        from coinblock.api import Api
        ev = []
        api = Api(emit_js=lambda s: ev.append(json.loads(s)))
        b = self.fake_dump("Super Mario Odyssey.nsp")
        k = self.fake_dump("prod.keys", 50)
        api.link_many([{"game_id": "smo", "path": str(b)}], str(k))
        self.assertTrue(wait_for(lambda: any(e["type"] == "batch_done" for e in ev)))
        self.assertTrue(any(e["type"] == "batch_note" and not e["ok"] for e in ev))
        self.assertTrue(any(e["type"] == "need_keys" for e in ev))


class DropAnywhereTests(Base):
    def test_drop_folder_and_files_off_card(self):
        from coinblock.api import Api
        ev = []
        api = Api(emit_js=lambda s: ev.append(json.loads(s)))
        d = self.src / "lib"
        d.mkdir()
        (d / "Super Mario 64 (USA).z64").write_bytes(b"\0" * 5000)
        f = self.fake_dump("Super Mario Land (World).gb")
        k = self.src / "prod.keys"
        k.write_text("x = 1")
        api.set_drop_target(None)
        api._handle_native_drop({"dataTransfer": {"files": [{"pywebviewFullPath": str(d)},
                                                             {"pywebviewFullPath": str(f)},
                                                             {"pywebviewFullPath": str(k)}]}})
        res = [e for e in ev if e["type"] == "scan_result"]
        self.assertEqual(len(res), 1)
        self.assertEqual([m["game_id"] for m in res[0]["matches"]], ["sml", "sm64"])
        self.assertEqual(res[0]["keys"], [str(k)])

    def test_drop_on_card_still_links(self):
        from coinblock.api import Api
        ev = []
        api = Api(emit_js=lambda s: ev.append(json.loads(s)))
        f = self.fake_dump("whatever.sfc")
        api.set_drop_target("smw")
        api._handle_native_drop({"dataTransfer": {"files": [{"pywebviewFullPath": str(f)}]}})
        self.assertTrue(wait_for(lambda: any(e["type"] == "ingest_done" for e in ev)))
        self.assertFalse(any(e["type"] == "scan_result" for e in ev))


if __name__ == "__main__":
    unittest.main()
