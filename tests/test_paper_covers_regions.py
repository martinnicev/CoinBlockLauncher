"""Tests for 1.8: Paper Mario games, manifest upgrades, automatic covers, dump regions.

No network: cover downloads go through a fake fetch function.
"""
from __future__ import annotations

import io
import json
import os
import struct
import sys
import time
import unittest
import urllib.error
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_core import Base  # noqa: E402


def tiny_png(w=8, h=12, rgb=(200, 30, 30)) -> bytes:
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    raw = b"".join(b"\x00" + bytes(rgb) * w for _ in range(h))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))


def wait_for(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.02)
    return False


class PaperMarioManifestTests(Base):
    def test_paper_games_and_eras(self):
        from coinblock.manifest import load
        g = {x["id"]: x for x in load().games}
        self.assertEqual(g["paper_mario"]["platform"], "Nintendo 64")
        self.assertEqual(g["ttyd"]["era_group"], "n64_gc")
        self.assertEqual(g["super_paper_mario"]["emulator_fallback"]["runner_type"], "dolphin")
        self.assertEqual(g["sticker_star"]["emulator_fallback"]["runner_type"], "azahar")
        self.assertEqual(g["color_splash"]["emulator_fallback"]["runner_type"], "cemu")
        self.assertTrue(g["origami_king"]["requires_prod_keys"])
        self.assertTrue(g["ttyd_nx"]["requires_prod_keys"])
        self.assertEqual(g["smw"]["series"], "mario")

    def test_paper_ports_are_pinned(self):
        from coinblock import catalog
        for gid, repo in (("paper_mario", "HarbourMasters/PaperBoat"), ("ttyd", "LLCOOLT/paper-cut")):
            p = catalog.ports(gid)[0]
            self.assertEqual(p["repo"], repo)
            self.assertEqual(len(p["install"]["sha256"]), 64)
            self.assertTrue(p["regions"])
        self.assertEqual(catalog.ports("paper_mario")[0]["regions"], ["USA"])
        self.assertIsNotNone(catalog.best_port("paper_mario"))  # vetted: chosen without opting in
        self.assertIsNone(catalog.best_port("ttyd"))           # newer community port: opt-in only
        self.assertEqual(catalog.best_port("ttyd", allow_unvetted=True), 0)

    def test_find_my_games_matches_paper_titles(self):
        from coinblock.manifest import load
        from coinblock.scan import match_file
        games = load().games
        cases = {
            "Paper Mario (USA).z64": "paper_mario",
            "Paper Mario - The Thousand-Year Door (USA).rvz": "ttyd",
            "G8ME01.iso": "ttyd",
            "Super Paper Mario (Europe) (En,Fr,De,Es,It).wbfs": "super_paper_mario",
            "Paper Mario - Sticker Star (USA) (En,Fr,Es).3ds": "sticker_star",
            "Paper Mario - Color Splash (USA).wua": "color_splash",
            "Paper Mario The Origami King [0100A3900C3E2000].nsp": "origami_king",
            "Paper Mario The Thousand-Year Door [0100ECD018EBE000].nsp": "ttyd_nx",
            "Super Mario Sunshine (USA).iso": "sms",
            "Super Mario 64 (USA).z64": "sm64",
        }
        for name, want in cases.items():
            self.assertEqual(match_file(Path(name), games), want, name)


class ManifestUpgradeTests(Base):
    def bundled(self):
        return json.loads((ROOT / "manifest" / "games_manifest.json").read_text())

    def old_manifest(self):
        """A 1.7.0-style manifest: 26 games, no series / cover_art / known_ids."""
        d = self.bundled()
        d["games"] = [g for g in d["games"] if g.get("series") != "paper_mario"]
        for g in d["games"]:
            g.pop("series", None)
            g.pop("cover_art", None)
        d["_meta"].pop("series", None)
        d["_meta"].pop("cover_art", None)
        return d

    def test_adds_new_games_in_place_and_keeps_edits(self):
        from coinblock.manifest import merge_new_games, validate
        old = self.old_manifest()
        old["games"][0]["title"] = "My SMB"                       # a player edit
        old["games"] = [g for g in old["games"] if g["id"] != "sml"]  # a game they removed
        merged, added = merge_new_games(old, self.bundled())
        self.assertEqual(added, ["paper_mario", "ttyd", "super_paper_mario", "sticker_star", "color_splash",
                                 "origami_king", "ttyd_nx"])
        ids = [g["id"] for g in merged["games"]]
        self.assertNotIn("sml", ids)                               # removed stays removed
        self.assertEqual(merged["games"][0]["title"], "My SMB")
        self.assertEqual(ids.index("paper_mario"), ids.index("sm3das") + 1)
        self.assertEqual(validate(merged), [])
        self.assertEqual(merged["games"][0]["series"], "mario")    # backfilled
        self.assertIn("cover_art", merged["games"][0])
        self.assertIn("ttyd_nx", merged["_meta"]["known_ids"])
        # second run: nothing new
        again, added2 = merge_new_games(merged, self.bundled())
        self.assertEqual(added2, [])
        self.assertEqual(again, merged)

    def test_removed_paper_game_is_not_readded(self):
        from coinblock.manifest import merge_new_games
        merged, _ = merge_new_games(self.old_manifest(), self.bundled())
        merged["games"] = [g for g in merged["games"] if g["id"] != "ttyd_nx"]
        _, added = merge_new_games(merged, self.bundled())
        self.assertEqual(added, [])

    def test_upgrade_on_start_writes_backup(self):
        from coinblock import paths
        mp = self.tmp / "manifest" / "games_manifest.json"
        mp.write_text(json.dumps(self.old_manifest()))
        info = paths.ensure_layout()
        self.assertFalse(info["manifest_created"])
        self.assertEqual(len(info["manifest_added"]), 7)
        self.assertEqual(len(json.loads(mp.read_text())["games"]), 33)
        self.assertTrue((self.tmp / "manifest" / "games_manifest.before-update.json").is_file())
        self.assertEqual(paths.ensure_layout()["manifest_added"], [])

    def test_broken_manifest_is_left_alone(self):
        from coinblock import paths
        mp = self.tmp / "manifest" / "games_manifest.json"
        mp.write_text('{"games": [')
        self.assertEqual(paths.ensure_layout()["manifest_added"], [])
        self.assertEqual(mp.read_text(), '{"games": [')

    def test_library_reports_new_games(self):
        from coinblock.api import Api
        mp = self.tmp / "manifest" / "games_manifest.json"
        mp.write_text(json.dumps(self.old_manifest()))
        lib = Api(emit_js=lambda s: None).get_library()
        self.assertEqual(len(lib["new_games"]), 7)
        g = {x["id"]: x for x in lib["games"]}
        self.assertEqual(g["ttyd"]["series_label"], "Paper Mario")
        self.assertEqual(g["smw"]["series_label"], "Super Mario")


class CoverTests(Base):
    def game(self, gid):
        from coinblock.manifest import load
        return next(g for g in load().games if g["id"] == gid)

    def test_urls_point_at_libretro_thumbnails_only(self):
        from coinblock import covers
        urls = covers.candidate_urls(self.game("yoshis_island")["cover_art"])
        self.assertTrue(urls[0].startswith("https://raw.githubusercontent.com/libretro-thumbnails/"
                                           "Nintendo_-_Super_Nintendo_Entertainment_System/master/Named_Boxarts/"))
        self.assertIn("Yoshi%27s%20Island", urls[0])
        smo = covers.candidate_urls(self.game("smo").get("cover_art"))  # Switch: Wikipedia's cover file
        self.assertEqual(smo, ["https://upload.wikimedia.org/wikipedia/en/8/8d/Super_Mario_Odyssey.jpg"])
        covers._check_url(smo[0])
        with self.assertRaises(covers.CoverError):
            covers._check_url("https://upload.wikimedia.org/wikipedia/commons/x.jpg")
        with self.assertRaises(covers.CoverError):
            covers._check_url("https://example.com/libretro-thumbnails/x.png")
        with self.assertRaises(covers.CoverError):
            covers._check_url("http://raw.githubusercontent.com/libretro-thumbnails/x.png")
        with self.assertRaises(covers.CoverError):
            covers._check_url("https://raw.githubusercontent.com/someone-else/x.png")
        # names with characters libretro replaces
        self.assertIn("Mario%20_%20Luigi", covers.candidate_urls({"system": "S", "names": ["Mario & Luigi"]})[0])

    def test_fetch_caches_and_get_cover_prefers_players_art(self):
        from coinblock import covers, paths
        from coinblock.api import Api
        png = tiny_png(900, 1200)
        p = covers.fetch_one(self.game("smw"), fetch=lambda url: png)
        self.assertTrue(p and p.is_file())
        self.assertEqual(covers.cached_path("smw"), p)
        api = Api(emit_js=lambda s: None)
        uri = api.get_cover("smw")
        self.assertTrue(uri.startswith("data:image/"))
        # big art is scaled down when pygame is around (it's a CoinBlock Launcher dependency)
        try:
            import pygame
            self.assertEqual(p.suffix, ".jpg")
            self.assertEqual(pygame.image.load(str(p)).get_size(), (covers.TARGET_WIDTH, 800))
        except ImportError:
            pass
        # the player's own cover wins
        own = paths.game_dir("smw")
        own.mkdir(parents=True, exist_ok=True)
        (own / "cover.png").write_bytes(tiny_png(2, 2))
        self.assertTrue(api.get_cover("smw").startswith("data:image/png"))
        # turning the setting off hides downloaded art
        (own / "cover.png").unlink()
        api.set_settings({"download_covers": False})
        self.assertIsNone(api.get_cover("smw"))

    def test_missing_thumbnail_is_remembered(self):
        from coinblock import covers

        def nf(url):
            raise urllib.error.HTTPError(url, 404, "nf", {}, io.BytesIO(b""))
        self.assertIsNone(covers.fetch_one(self.game("smb1"), fetch=nf))
        self.assertTrue(covers.recently_missed("smb1"))
        self.assertFalse(covers.recently_missed("smb1", now=time.time() + covers.MISS_TTL + 5))

    def test_non_png_is_rejected_and_next_name_tried(self):
        from coinblock import covers
        calls = []

        def fetch(url):
            calls.append(url)
            if len(calls) == 1:
                raise covers.CoverError("not a PNG")
            return tiny_png()
        p = covers.fetch_one(self.game("nsmbu"), fetch=fetch)  # nsmbu lists two names
        self.assertEqual(len(calls), 2)
        self.assertIsNotNone(p)

    def test_network_error_raises_and_is_not_cached_as_missing(self):
        from coinblock import covers

        def boom(url):
            raise urllib.error.HTTPError(url, 503, "busy", {}, io.BytesIO(b""))
        with self.assertRaises(covers.CoverError):
            covers.fetch_one(self.game("smw"), fetch=boom)
        self.assertFalse(covers.recently_missed("smw"))

    def test_fetcher_runs_in_background_and_emits(self):
        from coinblock import covers
        from coinblock.manifest import load
        ev = []
        f = covers.CoverFetcher(ev.append)
        games = [g for g in load().games if g["id"] in ("smw", "sm64", "smo")]
        n = f.start(games, fetch=lambda url: tiny_png())
        self.assertEqual(n, 3)  # smo's comes from Wikipedia
        self.assertTrue(wait_for(lambda: any(e["type"] == "covers_done" for e in ev)))
        self.assertEqual(sorted(e["game_id"] for e in ev if e["type"] == "cover_ready"), ["sm64", "smo", "smw"])
        self.assertEqual(f.start(games, fetch=lambda url: tiny_png()), 0)  # all cached now
        self.assertEqual(f.start(games, force=True, fetch=lambda url: tiny_png()), 3)

    def test_old_manifest_with_null_cover_gets_the_new_source(self):
        from coinblock import manifest
        bundled = manifest.load().data
        import copy
        user = copy.deepcopy(bundled)
        for g in user["games"]:
            if g["id"] == "smo":
                g["cover_art"] = None  # what 1.8-1.10 shipped for Switch games
        merged, _ = manifest.merge_new_games(user, bundled)
        smo = next(g for g in merged["games"] if g["id"] == "smo")
        self.assertEqual(smo["cover_art"]["system"], "wikipedia")

    def test_api_fetch_covers_respects_setting(self):
        from coinblock.api import Api
        api = Api(emit_js=lambda s: None)
        api.set_settings({"download_covers": False})
        self.assertEqual(api.fetch_covers()["started"], 0)


class RegionTests(Base):
    def test_detect_regions(self):
        from coinblock.scan import detect_regions, region_fits
        self.assertEqual(detect_regions("Super Mario 64 (USA).z64"), ["USA"])
        self.assertEqual(detect_regions("Super Mario 64 DS (Europe) (En,Fr,De,Es,It).nds"), ["Europe"])
        self.assertEqual(detect_regions("Super Mario Land 2 - 6 Golden Coins (USA, Europe).gb"), ["USA", "Europe"])
        self.assertEqual(detect_regions("GMSE01.iso"), ["USA"])
        self.assertEqual(detect_regions("Super Mario Sunshine [GMSP01].rvz"), ["Europe"])
        self.assertEqual(detect_regions("sm64.z64"), [])
        self.assertEqual(detect_regions("Super Mario Bros. (World).nes"), ["World"])
        self.assertTrue(region_fits(["USA", "Europe"], ["Europe"]))
        self.assertFalse(region_fits(["Japan"], ["USA"]))
        self.assertIsNone(region_fits([], ["USA"]))
        self.assertIsNone(region_fits(["USA"], None))
        self.assertTrue(region_fits(["World"], ["USA"]))

    def test_library_flags_wrong_region(self):
        from coinblock.api import Api
        api = Api(emit_js=lambda s: None)
        api._state.update_game("sm64", file={"path": str(self.fake_dump("x.z64")),
                                             "original": "C:/roms/Super Mario 64 (Japan).z64"})
        api._state.update_game("smw", file={"path": str(self.fake_dump("y.sfc")),
                                            "original": "C:/roms/Super Mario World (USA).sfc"})
        g = {x["id"]: x for x in api.get_library()["games"]}
        self.assertEqual(g["sm64"]["native_regions"], ["USA"])
        self.assertEqual(g["sm64"]["file_regions"], ["Japan"])
        self.assertIs(g["sm64"]["region_ok"], False)
        self.assertIs(g["smw"]["region_ok"], True)
        self.assertIsNone(g["smb1"]["region_ok"])  # nothing linked

    def test_set_them_up_uses_emulator_for_wrong_region(self):
        from coinblock.api import Api
        api = Api(emit_js=lambda s: None)
        api._state.update_game("sm64", file={"path": "x", "original": "Super Mario 64 (Japan).z64"})
        n = api._needed("linked")
        self.assertEqual(n["ports"], [])
        self.assertEqual(n["runners"], ["retroarch"])
        self.assertEqual(n["wrong_region"][0]["game_id"], "sm64")
        api._state.update_game("sm64", file={"path": "x", "original": "Super Mario 64 (USA).z64"})
        self.assertEqual([p["game_id"] for p in api._needed("linked")["ports"]], ["sm64"])

    def test_emulators_only_setup(self):
        from coinblock.api import Api
        api = Api(emit_js=lambda s: None)
        api.set_settings({"prefer_native": False})
        n = api._needed("all", community=True)
        self.assertEqual(n["ports"], [])
        self.assertEqual(set(n["runners"]), {"retroarch", "dolphin", "cemu", "melonds", "azahar", "ryujinx"})

    def test_scan_reports_regions(self):
        from coinblock.manifest import load
        from coinblock.scan import scan
        d = self.src / "roms"
        d.mkdir()
        (d / "Paper Mario (Europe) (En,Fr,De,Es).z64").write_bytes(os.urandom(1000))
        r = scan(d, load().games)
        m = r["matches"][0]
        self.assertEqual((m["game_id"], m["regions"]), ("paper_mario", ["Europe"]))


if __name__ == "__main__":
    unittest.main()


class RomPlacementTests(Base):
    def test_dump_is_placed_next_to_picker_ports(self):
        from coinblock import launcher
        from coinblock.api import Api
        from coinblock.manifest import load
        api = Api(emit_js=lambda s: None)
        dump = self.fake_dump("stored.z64")
        api._state.update_game("paper_mario", file={"path": str(dump), "original": "D:/roms/Paper Mario (USA).z64"})
        exe = self.tmp / "native_ports" / "paper_mario" / "Paperboat.exe"
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"MZ")
        game = next(g for g in load().games if g["id"] == "paper_mario")
        placed = launcher.place_rom_for_port(game, api._state, {"executable_path": str(exe)})
        self.assertEqual(placed, exe.parent / "Paper Mario (USA).z64")
        self.assertEqual(placed.read_bytes(), dump.read_bytes())
        self.assertTrue(launcher.port_for(game, api._state)["rom_pick"])
        # fixed-name ports still get their own name
        smas = next(g for g in load().games if g["id"] == "smas")
        api._state.update_game("smas", file={"path": str(self.fake_dump("a.sfc")), "original": "x.sfc"})
        exe2 = self.tmp / "native_ports" / "smas" / "SuperMarioAllStars.exe"
        exe2.parent.mkdir(parents=True)
        exe2.write_bytes(b"MZ")
        p2 = launcher.place_rom_for_port(smas, api._state, {"executable_path": str(exe2)})
        self.assertEqual(p2.name, "Super Mario All-Stars (USA).sfc")
        # ports that take the extracted game don't get a dump dropped next to them
        smo = next(g for g in load().games if g["id"] == "smo")
        api._state.update_game("smo", file={"path": str(self.fake_dump("b.nsp")), "original": "b.nsp"})
        self.assertIsNone(launcher.place_rom_for_port(smo, api._state, {"executable_path": str(exe2)}))


class RegionModeTests(Base):
    def test_wrong_region_plays_with_emulator_even_when_port_is_installed(self):
        from coinblock import launcher
        from coinblock.api import Api
        from coinblock.manifest import load
        api = Api(emit_js=lambda s: None)
        game = next(g for g in load().games if g["id"] == "sm64")
        exe = self.tmp / "native_ports" / "sm64" / "sm64coopdx.exe"
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"MZ")
        ra = self.tmp / "emulators" / "RetroArch" / "retroarch.exe"
        ra.parent.mkdir(parents=True)
        ra.write_bytes(b"MZ")
        api._state.update_game("sm64", file={"path": str(self.fake_dump("a.z64")), "original": "Super Mario 64 (USA).z64"})
        self.assertEqual(launcher.resolve_mode(game, api._state), "native")
        api._state.update_game("sm64", file={"path": str(self.fake_dump("b.z64")), "original": "Super Mario 64 (Japan).z64"})
        self.assertEqual(launcher.resolve_mode(game, api._state), "emulator")
        api._state.update_game("sm64", mode="native")  # the player's explicit choice still wins
        self.assertEqual(launcher.resolve_mode(game, api._state), "native")


@unittest.skipUnless(os.environ.get("COINBLOCK_LIVE") == "1", "set COINBLOCK_LIVE=1 to hit libretro-thumbnails")
class LiveCoverTests(Base):
    def test_every_cover_name_exists_upstream(self):
        from coinblock import covers
        from coinblock.manifest import load
        missing = [g["id"] for g in load().games
                   if covers.candidate_urls(g.get("cover_art")) and covers.fetch_one(g) is None]
        self.assertEqual(missing, [])


@unittest.skipUnless(sys.platform == "win32", "Windows clipboard")
class ClipboardTests(unittest.TestCase):
    def test_copy_to_clipboard(self):
        from coinblock import launcher
        self.assertTrue(launcher.copy_to_clipboard(r"C:\Games\Paper Mario (USA).z64"))
