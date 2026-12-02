"""Catalog + installer checks (no network)."""
import os, re, shutil, tempfile, unittest, urllib.parse, zipfile
from pathlib import Path

from coinblock import catalog, installer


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


class DownloadQueueTests(unittest.TestCase):
    def test_at_most_three_downloads_at_once(self):
        import io
        import tempfile
        import threading
        import time
        from pathlib import Path
        from unittest import mock
        from coinblock import installer

        live, peak, lock = [0], [0], threading.Lock()

        class Slow(io.BytesIO):
            headers = {"Content-Length": "4"}
            def __enter__(self):
                with lock:
                    live[0] += 1
                    peak[0] = max(peak[0], live[0])
                time.sleep(0.15)
                return self
            def __exit__(self, *a):
                with lock:
                    live[0] -= 1

        events = []
        m = installer.InstallManager(state=None, emit=events.append)
        with tempfile.TemporaryDirectory() as d, mock.patch.object(installer, "_open", lambda url, t: Slow(b"data")):
            ts = [threading.Thread(target=m._download, args=(f"k{i}", "https://x/y", Path(d) / f"f{i}", f"f{i}"))
                  for i in range(7)]
            [t.start() for t in ts]
            [t.join() for t in ts]
            self.assertEqual(sum(1 for i in range(7) if (Path(d) / f"f{i}").exists()), 7)
        self.assertLessEqual(peak[0], installer.MAX_PARALLEL_DOWNLOADS)
        self.assertTrue(any("Waiting to download" in e.get("message", "") for e in events))
