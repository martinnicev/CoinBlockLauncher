"""Pinned port downloads, checksum checks, repo trust info and the proven-only default."""
import hashlib
import io
import json
import unittest
from unittest import mock

from coinblock import catalog, installer


class FakeResp(io.BytesIO):
    def __init__(self, data: bytes, url: str = "https://github.com/x"):
        super().__init__(data)
        self.headers = {"Content-Length": str(len(data))}
        self._url = url

    def geturl(self):
        return self._url

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class PinTests(unittest.TestCase):
    def test_every_one_click_port_is_pinned(self):
        for gid, lst in catalog.PORTS.items():
            for p in lst:
                if p["install"]:
                    ins = p["install"]
                    self.assertRegex(ins.get("sha256", ""), r"^[0-9a-f]{64}$", f"{gid}: {p['repo']}")
                    self.assertRegex(ins["asset_name"], ins["asset"], f"{gid}: pin doesn't match asset regex")

    def test_pinned_download_uses_exact_release(self):
        ins = catalog.ports("sm64")[0]["install"]
        url, sha = installer.resolve_download(ins)
        self.assertEqual(url, "https://github.com/coop-deluxe/sm64coopdx/releases/download/v1.5.1/sm64coopdx_Windows.zip")
        self.assertEqual(sha, ins["sha256"])

    def test_github_digest_used_for_unpinned(self):
        rel = [{"assets": [{"name": "cemu-9-windows-x64.zip", "browser_download_url": "https://github.com/c/c/r.zip",
                            "digest": "sha256:" + "ab" * 32}]}]
        with mock.patch.object(installer, "_open", return_value=FakeResp(json.dumps(rel).encode())):
            url, sha = installer.resolve_download({"kind": "github", "repo": "c/c", "asset": r"windows-x64\.zip$"})
        self.assertEqual((url, sha), ("https://github.com/c/c/r.zip", "ab" * 32))


class ChecksumTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from pathlib import Path
        self.tmp = Path(tempfile.mkdtemp())
        self.mgr = installer.InstallManager(state=None, emit=lambda e: None)

    def test_good_checksum_kept(self):
        data = b"hello port"
        with mock.patch.object(installer, "_open", return_value=FakeResp(data)):
            out = self.mgr._download("k", "https://github.com/x", self.tmp / "a.zip", "A",
                                     hashlib.sha256(data).hexdigest())
        self.assertEqual(out.read_bytes(), data)

    def test_bad_checksum_rejected_and_deleted(self):
        with mock.patch.object(installer, "_open", return_value=FakeResp(b"tampered")):
            with self.assertRaises(installer.InstallError):
                self.mgr._download("k", "https://github.com/x", self.tmp / "b.zip", "B", "0" * 64)
        self.assertFalse((self.tmp / "b.zip").exists())
        self.assertFalse((self.tmp / "b.zip.part").exists())


class TrustTests(unittest.TestCase):
    def test_repo_info_and_warning(self):
        installer._TRUST_CACHE.clear()
        body = {"created_at": "2020-01-01T00:00:00Z", "stargazers_count": 3, "pushed_at": "2026-01-01T00:00:00Z",
                "archived": False, "owner": {"login": "someone"}}
        with mock.patch.object(installer, "_open", return_value=FakeResp(json.dumps(body).encode())):
            info = installer.repo_info("someone/port")
        self.assertEqual(info["stars"], 3)
        self.assertGreater(info["age_days"], 365)
        self.assertIn("3 stars", installer.trust_warning(info))
        self.assertEqual(installer.trust_warning({"age_days": 900, "stars": 500, "archived": False}), "")


class DefaultTests(unittest.TestCase):
    def test_install_everything_skips_unreviewed_by_default(self):
        self.assertIsNone(catalog.best_port("smb3"))          # only an unreviewed port
        self.assertEqual(catalog.best_port("smb3", allow_unvetted=True), 0)
        self.assertEqual(catalog.best_port("sm64"), 0)        # sm64coopdx is established


if __name__ == "__main__":
    unittest.main()
