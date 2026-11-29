"""Catalog + installer checks (no network)."""
import os, re, shutil, tempfile, unittest, urllib.parse, zipfile
from pathlib import Path

from mariohub import catalog, installer


class CatalogTests(unittest.TestCase):
    def test_every_link_is_https_and_no_game_files(self):
        bad = re.compile(r"(rom|bios|firmware|prod\.keys|\.nsp|\.xci|\.iso)(\b|$)", re.I)
        for u in catalog.known_urls():
            self.assertTrue(u.startswith("https://"), u)
            self.assertIsNone(bad.search(urllib.parse.urlparse(u).path), u)

    def test_install_sources_are_on_allowed_hosts(self):
        urls = [e["install"].get("url") or e["install"].get("pinned_url") for e in catalog.EMULATORS.values()]
        urls += [c["url"] for c in catalog.CORES.values()]
        for u in filter(None, urls):
            installer._check_host(u)
        with self.assertRaises(installer.InstallError):
            installer._check_host("https://example.com/x.zip")
        with self.assertRaises(installer.InstallError):
            installer._check_host("http://github.com/x.zip")

    def test_requirements_never_blank(self):
        for rt, e in catalog.EMULATORS.items():
            for k in ("os", "cpu", "gpu", "ram"):
                self.assertTrue(e["requirements"][k], f"{rt}.{k}")
            self.assertTrue(e["requirements_source"].startswith("https://"))

    def test_port_regexes_compile(self):
        for lst in catalog.PORTS.values():
            for p in lst:
                if p["install"]:
                    re.compile(p["install"]["asset"])


class UnpackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_zip_and_find_exe(self):
        z = self.tmp / "a.zip"
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("App/Game.exe", b"x")
            f.writestr("App/unins000.exe", b"x")
        installer.unpack(z, self.tmp / "out", "zip")
        self.assertEqual([p.name for p in installer.find_exes(self.tmp / "out")], ["Game.exe"])
        self.assertEqual(len(installer.find_exes(self.tmp / "out", "game.exe")), 1)

    def test_zip_slip_refused(self):
        z = self.tmp / "b.zip"
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("../evil.exe", b"x")
        with self.assertRaises(installer.InstallError):
            installer.unpack(z, self.tmp / "out", "zip")
        self.assertFalse((self.tmp / "evil.exe").exists())


if __name__ == "__main__":
    unittest.main()
