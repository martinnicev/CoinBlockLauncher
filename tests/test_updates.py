"""Part B: update check + self-update, crash log redaction, the unreviewed-port gate. No network."""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import tempfile
import unittest
import urllib.error
import zipfile
from pathlib import Path
from unittest import mock

from test_core import Base

from coinblock import applog, paths, updater


class CalVerTests(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(updater.parse_version("v2026.12.02.1"), (2026, 12, 2, 1))
        self.assertEqual(updater.parse_version("2026.12.03"), (2026, 12, 3))
        self.assertEqual(updater.parse_version("2026.12.02-mock"), (2026, 12, 2))
        self.assertEqual(updater.parse_version("1.11.1"), (0, 1, 11, 1))
        self.assertIsNone(updater.parse_version("latest"))
        self.assertIsNone(updater.parse_version(""))

    def test_compare(self):
        c = updater.compare_versions
        self.assertEqual(c("2026.12.03", "2026.12.02"), 1)
        self.assertEqual(c("2026.12.02.1", "2026.12.02"), 1)
        self.assertEqual(c("2026.12.02.2", "2026.12.02.10"), -1)       # numbers, not strings
        self.assertEqual(c("2026.12.02", "2026.12.02.0"), 0)
        self.assertEqual(c("v2026.12.02", "2026.12.02"), 0)
        self.assertEqual(c("2027.01.01", "2026.12.31.9"), 1)
        self.assertEqual(c("2026.11.29", "1.11.1"), 1)                   # every CalVer beats old semver
        self.assertEqual(c("garbage", "2026.12.02"), -1)

    def test_is_newer(self):
        self.assertTrue(updater.is_newer("v2026.12.04", "2026.12.03"))
        self.assertFalse(updater.is_newer("v2026.12.03", "2026.12.03"))
        self.assertFalse(updater.is_newer("v2026.12.02.5", "2026.12.03"))
        self.assertFalse(updater.is_newer("nightly", "2026.12.03"))


class CheckLatestTests(unittest.TestCase):
    def rel(self, tag, **kw):
        base = "https://github.com/martinnicev/CoinBlockLauncher/releases/download/" + tag + "/"
        r = {"tag_name": tag, "name": "CoinBlock Launcher " + tag, "body": "notes", "draft": False, "prerelease": False,
             "html_url": "https://github.com/martinnicev/CoinBlockLauncher/releases/tag/" + tag,
             "assets": [{"name": n, "browser_download_url": base + n} for n in
                        (updater.ZIP_NAME, updater.SETUP_NAME, updater.SUMS_NAME)]
             + [{"name": "evil.zip", "browser_download_url": "https://evil.example/evil.zip"}]}
        r.update(kw)
        return r

    def test_newer_and_current(self):
        r = updater.check_latest("2026.12.03", fetch=lambda: self.rel("v2026.12.04"))
        self.assertEqual(r["status"], "newer")
        self.assertEqual(r["latest"], "2026.12.04")
        self.assertIn(updater.ZIP_NAME, r["assets"])
        self.assertNotIn("evil.zip", r["assets"])                  # off-host assets dropped
        self.assertEqual(updater.check_latest("2026.12.04", fetch=lambda: self.rel("v2026.12.04"))["status"], "current")

    def test_prerelease_ignored(self):
        r = updater.check_latest("2026.12.03", fetch=lambda: self.rel("v2099.01.01", prerelease=True))
        self.assertNotEqual(r["status"], "newer")

    def test_offline_and_rate_limit_never_raise(self):
        def offline():
            raise urllib.error.URLError("no network")
        self.assertEqual(updater.check_latest("2026.12.03", fetch=offline)["status"], "offline")

        def limited():
            raise urllib.error.HTTPError(updater.LATEST_URL, 403, "rate", {"X-RateLimit-Remaining": "0",
                                                                          "X-RateLimit-Reset": "0"}, io.BytesIO())
        r = updater.check_latest("2026.12.03", fetch=limited)
        self.assertEqual(r["status"], "rate_limited")
        self.assertFalse(r["ok"])

    def test_hosts(self):
        updater.check_host("https://api.github.com/repos/x/y")
        updater.check_host("https://objects.githubusercontent.com/a")
        for bad in ("http://github.com/x", "https://github.com.evil.example/x", "https://example.com/x"):
            with self.assertRaises(updater.UpdateError):
                updater.check_host(bad)


class ShaTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_parse_sums(self):
        h = "a" * 64
        sums = updater.parse_sums(f"{h}  CoinBlockLauncher.zip\n{'B' * 64} *CoinBlockLauncher-Setup.exe\njunk line\n")
        self.assertEqual(sums, {"CoinBlockLauncher.zip": h, "CoinBlockLauncher-Setup.exe": "b" * 64})

    def test_verify_ok(self):
        f = self.tmp / "CoinBlockLauncher.zip"
        f.write_bytes(b"hello")
        h = hashlib.sha256(b"hello").hexdigest()
        self.assertEqual(updater.verify(f, {f.name: h}), h)
        self.assertTrue(f.exists())

    def test_mismatch_aborts_and_deletes(self):
        f = self.tmp / "CoinBlockLauncher.zip"
        f.write_bytes(b"tampered")
        with self.assertRaises(updater.UpdateError):
            updater.verify(f, {f.name: hashlib.sha256(b"hello").hexdigest()})
        self.assertFalse(f.exists())

    def test_missing_line_aborts(self):
        f = self.tmp / "CoinBlockLauncher.zip"
        f.write_bytes(b"x")
        with self.assertRaises(updater.UpdateError):
            updater.verify(f, {})
        self.assertFalse(f.exists())

    def test_stage_aborts_on_mismatch_before_unpacking(self):
        zbytes = io.BytesIO()
        with zipfile.ZipFile(zbytes, "w") as z:
            z.writestr("CoinBlockLauncher/CoinBlockLauncher.exe", b"new")
        payload = zbytes.getvalue()
        files = {"sums": ("0" * 64 + "  CoinBlockLauncher.zip\n").encode(), "zip": payload}

        def fake_download(url, dest, progress=None, timeout=60):
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(files["sums"] if url.endswith("SUMS.txt") else files["zip"])
            return dest

        rel = {"latest": "2099.01.01", "assets": {updater.ZIP_NAME: "https://github.com/a/CoinBlockLauncher.zip",
                                                    updater.SUMS_NAME: "https://github.com/a/SHA256SUMS.txt"}}
        with mock.patch.object(updater, "download", fake_download):
            with self.assertRaises(updater.UpdateError):
                updater.stage(rel, "portable", base=self.tmp / "w")
            self.assertFalse((self.tmp / "w" / "new").exists())
            # the right hash goes through and unpacks
            files["sums"] = (hashlib.sha256(payload).hexdigest() + "  CoinBlockLauncher.zip\n").encode()
            plan = updater.stage(rel, "portable", base=self.tmp / "w")
        self.assertTrue((Path(plan["staged"]) / updater.EXE_NAME).is_file())

    def test_stage_refuses_unknown_mode(self):
        with self.assertRaises(updater.UpdateError):
            updater.stage({"assets": {}}, "source", base=self.tmp / "w")

    def test_zip_slip_refused(self):
        z = self.tmp / "u.zip"
        with zipfile.ZipFile(z, "w") as f:
            f.writestr("../evil.exe", b"x")
        with self.assertRaises(updater.UpdateError):
            updater.safe_extract(z, self.tmp / "out")
        self.assertFalse((self.tmp / "evil.exe").exists())


class ApplyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.app = self.tmp / "app"
        self.new = self.tmp / "new"
        self.app.mkdir()
        self.new.mkdir()
        (self.app / "CoinBlockLauncher.exe").write_bytes(b"old exe")
        (self.app / "README.txt").write_text("old readme")
        for d in paths.USER_DATA_DIRS:
            (self.app / d).mkdir()
            (self.app / d / "mine.txt").write_text(f"user {d}")
        (self.app / "user_files" / "saves").mkdir()
        (self.app / "user_files" / "saves" / "sm64.sav").write_bytes(b"save")
        (self.new / "CoinBlockLauncher.exe").write_bytes(b"new exe")
        (self.new / "README.txt").write_text("new readme")
        # a release that (wrongly) carried data folders must still never replace the user's
        for d in paths.USER_DATA_DIRS:
            (self.new / d).mkdir()
            (self.new / d / "mine.txt").write_text("FROM DOWNLOAD")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def assert_user_data_untouched(self):
        for d in paths.USER_DATA_DIRS:
            self.assertEqual((self.app / d / "mine.txt").read_text(), f"user {d}", d)
        self.assertEqual((self.app / "user_files" / "saves" / "sm64.sav").read_bytes(), b"save")

    def test_replaceable_skips_protected(self):
        self.assertEqual(updater.replaceable(self.new), ["CoinBlockLauncher.exe", "README.txt"])

    def test_portable_replace(self):
        names = updater.apply_portable(self.new, self.app)
        self.assertEqual(names, ["CoinBlockLauncher.exe", "README.txt"])
        self.assertEqual((self.app / "CoinBlockLauncher.exe").read_bytes(), b"new exe")
        self.assertEqual((self.app / "README.txt").read_text(), "new readme")
        prev = self.app / updater.PREVIOUS_DIR
        self.assertEqual((prev / "CoinBlockLauncher.exe").read_bytes(), b"old exe")
        self.assertEqual((prev / "README.txt").read_text(), "old readme")
        self.assert_user_data_untouched()
        self.assertFalse(any((prev / d).exists() for d in paths.USER_DATA_DIRS))

    def test_rollback_on_failure(self):
        real_copy = updater._copy

        def flaky(src, dst):
            if src.name == "README.txt":
                raise OSError("disk full")
            real_copy(src, dst)

        with mock.patch.object(updater, "_copy", flaky):
            with self.assertRaises(updater.UpdateError):
                updater.apply_portable(self.new, self.app)
        self.assertEqual((self.app / "CoinBlockLauncher.exe").read_bytes(), b"old exe")
        self.assertEqual((self.app / "README.txt").read_text(), "old readme")
        self.assert_user_data_untouched()

    def test_needs_exe(self):
        (self.new / "CoinBlockLauncher.exe").unlink()
        with self.assertRaises(updater.UpdateError):
            updater.apply_portable(self.new, self.app)
        self.assertEqual((self.app / "CoinBlockLauncher.exe").read_bytes(), b"old exe")

    def test_installer_mode_runs_setup_silently(self):
        calls = []

        def run(cmd, timeout=None):
            calls.append(cmd)
            return mock.Mock(returncode=0)

        setup = self.tmp / "CoinBlockLauncher-Setup.exe"
        setup.write_bytes(b"setup")
        updater.apply_installer(setup, self.app, run=run)
        self.assertIn("/VERYSILENT", calls[0])
        self.assertEqual((self.app / updater.PREVIOUS_DIR / "CoinBlockLauncher.exe").read_bytes(), b"old exe")
        with self.assertRaises(updater.UpdateError):
            updater.apply_installer(setup, self.app, run=lambda cmd, timeout=None: mock.Mock(returncode=5))

    def test_apply_from_plan_reports(self):
        work = self.tmp / (updater.WORK_PREFIX + "2099.01.01")
        work.mkdir()
        plan = {"mode": "portable", "version": "2099.01.01", "staged": str(self.new), "app_dir": str(self.app),
                "pid": 0, "relaunch": False, "result": str(work / "result.json"), "log": str(work / "update.log")}
        (work / "plan.json").write_text(json.dumps(plan))
        self.assertEqual(updater.apply_from_plan(work / "plan.json"), 0)
        res = updater.read_result(str(work / "result.json"))
        self.assertTrue(res["ok"])
        self.assert_user_data_untouched()
        self.assertIsNone(updater.read_result(str(self.tmp / "result.json")))   # only our own work folders


class RedactTests(unittest.TestCase):
    def test_windows_paths(self):
        home = r"C:\Users\Martin"
        r = applog.redact
        self.assertEqual(r(r"C:\Users\Martin\Games\sm64.z64", home), r"%USERPROFILE%\Games\sm64.z64")
        self.assertEqual(r("C:/Users/Martin/Games", home), "%USERPROFILE%/Games")
        self.assertEqual(r('"C:\\\\Users\\\\Martin\\\\x"', home), '"%USERPROFILE%\\\\x"')
        self.assertEqual(r(r"d:\users\SomeoneElse\file", home), r"%USERPROFILE%\file")
        self.assertNotIn("Martin", r(r"c:\USERS\martin\a", home))
        self.assertEqual(r(r"C:\Users\Martina\x", None).count("Martina"), 0)   # any user folder

    def test_diagnostics_redacted(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            (tmp / applog.LOG_NAME).write_text("opened C:\\Users\\Martin\\roms\\smw.sfc\n", encoding="utf-8")
            text = applog.diagnostics({"mode": "portable", "data_folder": r"C:\Users\Martin\CoinBlock",
                                       "pads": ["N64 pad"], "runners": []}, folder=tmp)
            self.assertNotIn("Martin", text)
            self.assertIn("%USERPROFILE%", text)
            self.assertIn("N64 pad", text)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)

    def test_crash_detection(self):
        tmp = Path(tempfile.mkdtemp())
        try:
            self.assertFalse(applog.start_session(tmp)["crashed"])
            s = applog.start_session(tmp)                 # flag left over: unclean exit
            self.assertTrue(s["crashed"])
            self.assertEqual(s["note"]["kind"], "unclean_exit")
            applog.end_session(tmp)
            self.assertFalse(applog.start_session(tmp)["crashed"])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class PortGateTests(Base):
    GAME, IDX = "smb3", 0   # gorigamia/mushroomrecompiled: vetted false

    def api(self):
        from coinblock.api import Api
        return Api(emit_js=lambda s: None)

    def test_unreviewed_needs_ack_once(self):
        from coinblock import catalog
        self.assertFalse(catalog.ports(self.GAME)[self.IDX]["vetted"])
        api = self.api()
        g = api.port_gate(self.GAME, self.IDX)
        self.assertTrue(g["needs_ack"])
        with mock.patch.object(api._installs, "install_port", return_value="native:smb3") as inst:
            r = api.install_port(self.GAME, self.IDX)
            self.assertFalse(r["ok"])
            self.assertTrue(r["needs_ack"])
            inst.assert_not_called()
            self.assertTrue(api.ack_port(self.GAME, self.IDX)["ok"])
            self.assertTrue(api.install_port(self.GAME, self.IDX)["ok"])
            inst.assert_called_once()
        # remembered across restarts
        self.assertFalse(self.api().port_gate(self.GAME, self.IDX)["needs_ack"])

    def test_hidden_blocks_install_and_list(self):
        api = self.api()
        api._state.update_settings({"hide_unreviewed_ports": True})
        with mock.patch.object(api._installs, "install_port") as inst:
            api.ack_port(self.GAME, self.IDX)
            r = api.install_port(self.GAME, self.IDX)
            self.assertFalse(r["ok"])
            inst.assert_not_called()
        ports = api.get_native_config(self.GAME)["native"]["ports"]
        self.assertTrue(all(p["vetted"] for p in ports))

    def test_vetted_port_needs_no_ack(self):
        from coinblock import catalog
        lst = catalog.ports("paper_mario")
        i = next(i for i, p in enumerate(lst) if p["vetted"])
        self.assertFalse(self.api().port_gate("paper_mario", i)["needs_ack"])

    def test_bad_index(self):
        self.assertFalse(self.api().port_gate(self.GAME, 99)["ok"])


class UiHtmlTests(unittest.TestCase):
    def test_no_duplicate_ids(self):
        """Two dialogs once shared id="pwCancel", so the port warning's Cancel did nothing."""
        import collections
        import re
        html = (Path(__file__).resolve().parent.parent / "ui" / "index.html").read_text(encoding="utf-8")
        dupes = [k for k, v in collections.Counter(re.findall(r'\bid="([^"]+)"', html)).items() if v > 1]
        self.assertEqual(dupes, [])


if __name__ == "__main__":
    unittest.main()
