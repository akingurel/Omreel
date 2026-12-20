import json
import os
import socket
import unittest
import urllib.error
import urllib.request

import bridge


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class AuthTests(unittest.TestCase):
    def test_extension_origin_allowed(self):
        self.assertTrue(bridge.is_authorized({"Origin": "chrome-extension://abc"}, "t"))

    def test_web_origin_rejected_even_with_token(self):
        self.assertFalse(bridge.is_authorized({"Origin": "https://evil.com", "X-Token": "t"}, "t"))

    def test_token_without_origin(self):
        self.assertTrue(bridge.is_authorized({"X-Token": "t"}, "t"))
        self.assertFalse(bridge.is_authorized({"X-Token": "x"}, "t"))
        self.assertFalse(bridge.is_authorized({}, "t"))


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.jobs = []
        self.port = free_port()
        self.server = bridge.start_server(self.jobs.append, "tok", port=self.port)
        self.assertIsNotNone(self.server)

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def post(self, body, headers):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/download", data=body, headers=headers, method="POST"
        )
        try:
            with urllib.request.urlopen(req, timeout=3) as r:
                return r.status
        except urllib.error.HTTPError as e:
            return e.code

    def test_ping(self):
        self.assertTrue(bridge.ping(self.port))

    def test_valid_job(self):
        body = json.dumps({"pageUrl": "https://example.com/v"}).encode()
        code = self.post(body, {"Content-Type": "application/json", "Origin": "chrome-extension://x"})
        self.assertEqual(code, 200)
        self.assertEqual(self.jobs[0]["pageUrl"], "https://example.com/v")

    def test_bad_json(self):
        code = self.post(b"{bozuk", {"Content-Type": "application/json", "X-Token": "tok"})
        self.assertEqual(code, 400)

    def test_web_origin_forbidden(self):
        body = json.dumps({"pageUrl": "https://example.com"}).encode()
        code = self.post(body, {"Content-Type": "application/json", "Origin": "https://evil.com"})
        self.assertEqual(code, 403)
        self.assertEqual(self.jobs, [])

    def test_too_large(self):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/download",
            data=b"x",
            headers={"Content-Type": "application/json", "X-Token": "tok",
                     "Content-Length": str(bridge.MAX_BODY + 1)},
            method="POST",
        )
        try:
            urllib.request.urlopen(req, timeout=3)
            code = 200
        except urllib.error.HTTPError as e:
            code = e.code
        except OSError:
            code = 413  # sunucu bağlantıyı erken kapatabilir
        self.assertEqual(code, 413)
        self.assertTrue(bridge.ping(self.port))

    def test_second_server_same_port_returns_none(self):
        self.assertIsNone(bridge.start_server(self.jobs.append, "tok", port=self.port))

    def test_forward_to_running(self):
        self.assertTrue(bridge.forward_to_running({"pageUrl": "https://a.test"}, "tok", port=self.port))
        self.assertEqual(self.jobs[-1]["pageUrl"], "https://a.test")


class OlderInstanceTests(unittest.TestCase):
    def test_legacy_and_missing_versions_are_older(self):
        self.assertTrue(bridge.is_older("2.0.0", "0.6.0"))
        self.assertTrue(bridge.is_older("", "0.6.0"))

    def test_semver_comparison(self):
        self.assertTrue(bridge.is_older("0.5.2", "0.6.0"))
        self.assertFalse(bridge.is_older("0.6.0", "0.6.0"))
        self.assertFalse(bridge.is_older("0.7.0", "0.6.0"))
        self.assertTrue(bridge.is_older("0.6", "0.6.1"))

    def test_running_version_none_when_nothing_listens(self):
        self.assertIsNone(bridge.running_version(free_port(), timeout=0.3))


@unittest.skipUnless(os.name == "nt", "Windows kayıt defteri")
class ProtocolTests(unittest.TestCase):
    KEY = r"Software\Classes\omreel-test-protokol"

    def tearDown(self):
        import winreg
        for sub in (r"\shell\open\command", r"\shell\open", r"\shell", ""):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, self.KEY + sub)
            except OSError:
                pass

    def test_stale_path_is_repaired(self):
        import winreg
        self.assertTrue(bridge.register_protocol(r"C:\eski\VideoIndirici.exe", self.KEY))
        self.assertTrue(bridge.register_protocol(r"C:\yeni\Omreel.exe", self.KEY))
        self.assertFalse(bridge.register_protocol(r"C:\yeni\Omreel.exe", self.KEY))
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, self.KEY + r"\shell\open\command") as k:
            self.assertEqual(winreg.QueryValueEx(k, "")[0], '"C:\\yeni\\Omreel.exe" "%1"')


if __name__ == "__main__":
    unittest.main()
