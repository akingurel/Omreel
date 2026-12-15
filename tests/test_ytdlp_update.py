import os
import subprocess
import sys
import tempfile
import unittest
import zipfile

import ytdlp_update

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class VersionTests(unittest.TestCase):
    def test_newer(self):
        self.assertTrue(ytdlp_update.is_newer("2026.12.06", "2026.08.19"))
        self.assertTrue(ytdlp_update.is_newer("2026.12.06.1", "2026.12.06"))
        self.assertFalse(ytdlp_update.is_newer("2026.08.19", "2026.08.19"))
        self.assertFalse(ytdlp_update.is_newer("2025.01.01", "2026.08.19"))

    def test_expected_sha(self):
        sums = "aaa  yt-dlp.exe\nBBB123  yt-dlp\nccc  yt-dlp_linux\n"
        self.assertEqual(ytdlp_update.expected_sha256(sums), "bbb123")
        self.assertIsNone(ytdlp_update.expected_sha256("aaa  yt-dlp.exe\n"))


def run_loader(env_zip):
    """Yükleyiciyi temiz bir süreçte çalıştırıp (kaynak, yt_dlp yolu) döndürür."""
    code = ("import ytdlp_loader, yt_dlp; "
            "print(ytdlp_loader.SOURCE); print(yt_dlp.__file__)")
    env = dict(os.environ, VI_YTDLP_ZIP=env_zip, PYTHONIOENCODING="utf-8")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env,
                         capture_output=True, text=True, encoding="utf-8", timeout=120)
    return out.stdout.splitlines()


class LoaderTests(unittest.TestCase):
    def test_broken_package_falls_back_to_bundled(self):
        with tempfile.TemporaryDirectory() as d:
            bad = os.path.join(d, "yt-dlp.zip")
            with zipfile.ZipFile(bad, "w") as z:
                z.writestr("yt_dlp/__init__.py", "raise ImportError('bu surum bozuk')\n")
            source, path = run_loader(bad)
        self.assertEqual(source, "bundled")
        self.assertNotIn("yt-dlp.zip", path)

    def test_valid_package_is_used(self):
        with tempfile.TemporaryDirectory() as d:
            good = os.path.join(d, "yt-dlp.zip")
            with zipfile.ZipFile(good, "w") as z:
                z.writestr("yt_dlp/__init__.py", "__file__ = __file__\n")
                z.writestr("yt_dlp/version.py", "__version__ = '2099.01.01'\n")
            source, path = run_loader(good)
        self.assertEqual(source, "updated")
        self.assertIn("yt-dlp.zip", path)

    def test_already_imported_ytdlp_is_left_alone(self):
        with tempfile.TemporaryDirectory() as d:
            good = os.path.join(d, "yt-dlp.zip")
            with zipfile.ZipFile(good, "w") as z:
                z.writestr("yt_dlp/__init__.py", "")
                z.writestr("yt_dlp/version.py", "__version__ = '2099.01.01'\n")
            code = ("import yt_dlp, yt_dlp.extractor, ytdlp_loader; "
                    "print(ytdlp_loader.SOURCE); print('yt_dlp.extractor' in __import__('sys').modules)")
            env = dict(os.environ, VI_YTDLP_ZIP=good, PYTHONIOENCODING="utf-8")
            out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True,
                                 text=True, encoding="utf-8", timeout=120).stdout.splitlines()
        self.assertEqual(out, ["bundled", "True"])

    def test_missing_package_uses_bundled(self):
        source, _ = run_loader(os.path.join(tempfile.gettempdir(), "yok-boyle-bir-dosya.zip"))
        self.assertEqual(source, "bundled")


class RunningPackageTests(unittest.TestCase):
    """Güncelleme, çalışan sürecin yüklediği paketin üzerine yazmamalı."""

    def setUp(self):
        import json
        import ytdlp_loader
        self.json, self.loader = json, ytdlp_loader
        self.dir = tempfile.TemporaryDirectory()
        self.folder = os.path.join(self.dir.name, "VideoIndirici", "yt-dlp")
        os.makedirs(self.folder)
        self.old_appdata = os.environ.get("APPDATA")
        os.environ["APPDATA"] = self.dir.name
        self.legacy = os.path.join(self.folder, "yt-dlp.zip")
        with zipfile.ZipFile(self.legacy, "w") as z:
            z.writestr("yt_dlp/__init__.py", "")
        self.old_loaded = ytdlp_loader.LOADED
        ytdlp_loader.LOADED = self.legacy
        self.saved = (ytdlp_update._get, ytdlp_update.probe_package)
        import hashlib
        payload = b"yeni paket"
        release = {"tag_name": "2099.01.01", "assets": [
            {"name": "yt-dlp", "browser_download_url": "zip"},
            {"name": "SHA2-256SUMS", "browser_download_url": "sums"}]}
        answers = {ytdlp_update.API_LATEST: json.dumps(release).encode(), "zip": payload,
                   "sums": f"{hashlib.sha256(payload).hexdigest()}  yt-dlp\n".encode()}
        ytdlp_update._get = lambda url, timeout=30: answers[url]
        ytdlp_update.probe_package = lambda path: "2099.01.01"

    def tearDown(self):
        ytdlp_update._get, ytdlp_update.probe_package = self.saved
        self.loader.LOADED = self.old_loaded
        if self.old_appdata is None:
            os.environ.pop("APPDATA", None)
        else:
            os.environ["APPDATA"] = self.old_appdata
        self.dir.cleanup()

    def test_update_does_not_touch_loaded_package(self):
        before = open(self.legacy, "rb").read()
        self.assertEqual(ytdlp_update.check_and_update("2026.01.01", force=True), "2099.01.01")
        self.assertEqual(open(self.legacy, "rb").read(), before)
        new = os.path.join(self.folder, "yt-dlp-2099.01.01.zip")
        self.assertEqual(open(new, "rb").read(), b"yeni paket")
        self.assertEqual(str(self.loader.active_zip()), new)
        self.assertFalse([n for n in os.listdir(self.folder) if n.endswith(".tmp")])

    def test_cleanup_keeps_loaded_and_active_only(self):
        ytdlp_update.check_and_update("2026.01.01", force=True)
        stale = os.path.join(self.folder, "yt-dlp-2020.01.01.zip")
        open(stale, "wb").close()
        ytdlp_update.cleanup()
        self.assertFalse(os.path.exists(stale))
        self.assertTrue(os.path.exists(self.legacy))  # bu süreç hâlâ kullanıyor
        self.loader.LOADED = None  # sonraki açılış: eski paket artık yüklü değil
        ytdlp_update.cleanup()
        self.assertEqual(sorted(os.listdir(self.folder)), ["state.json", "yt-dlp-2099.01.01.zip"])


if __name__ == "__main__":
    unittest.main()
