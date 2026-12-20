"""Tarayıcı eklentisi ile masaüstü uygulaması arasındaki yerel köprü.

Uygulama 127.0.0.1 üzerinde küçük bir HTTP dinleyicisi açar. Eklenti yakaladığı
videoyu (adres, referer, çerezler) buraya JSON olarak gönderir. Aynı dinleyici
uygulamanın tek kopya çalışmasını da sağlar: ikinci kopya işini ilkine iletir.
"""

import json
import os
import secrets
import socket
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

APP_ID = "videoindirici"
from version import __version__ as VERSION  # noqa: E402  tek kaynak: version.py
DEFAULT_PORT = int(os.environ.get("VI_PORT") or 47613)  # VI_PORT yalnız geliştirme/test içindir
MAX_BODY = 2 * 1024 * 1024
EXTENSION_ORIGINS = ("chrome-extension://", "moz-extension://")


def config_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    path = Path(base) / "VideoIndirici"
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return config_dir() / "config.json"


def load_config() -> dict:
    cfg = {}
    try:
        cfg = json.loads(config_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    changed = False
    if not cfg.get("token"):
        cfg["token"] = secrets.token_urlsafe(24)
        changed = True
    cfg.setdefault("rclone_remote", "gdrive")
    cfg.setdefault("drive_folder", "Omreel")  # mevcut kurulumlar kendi klasörünü (VideoIndirici) korur
    cfg.setdefault("last_target", "local")
    # indirme ve görünüm varsayılanları (Ayarlar)
    cfg.setdefault("language", "tr")
    cfg.setdefault("max_height", 1080)
    cfg.setdefault("container", "mp4")
    cfg.setdefault("mode", "video")
    cfg.setdefault("audio_format", "mp3")
    if changed:
        save_config(cfg)
    return cfg


def save_config(cfg: dict) -> None:
    try:
        config_path().write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
    except OSError:
        pass


def is_authorized(headers, token: str) -> bool:
    origin = (headers.get("Origin") or "").strip()
    if origin:
        # Tarayıcıdaki bir web sayfası Origin'i taklit edemez; yalnız eklentiler geçer.
        return origin.startswith(EXTENSION_ORIGINS)
    supplied = headers.get("X-Token") or ""
    return bool(token) and secrets.compare_digest(supplied, token)


def _make_handler(on_job, token, info=None):
    class Handler(BaseHTTPRequestHandler):
        server_version = "VideoIndirici"

        def log_message(self, *args):  # sessiz: başlıklar/çerezler loga düşmesin
            return

        def _send(self, code, payload):
            body = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/ping":
                extra = info() if info else {}
                self._send(200, {"app": APP_ID, "version": VERSION, **extra})
            else:
                self._send(404, {"error": "bulunamadi"})

        def do_POST(self):
            if self.path != "/download":
                self._send(404, {"error": "bulunamadi"})
                return
            if not is_authorized(self.headers, token):
                self._send(403, {"error": "yetkisiz"})
                return
            if not (self.headers.get("Content-Type") or "").startswith("application/json"):
                self._send(415, {"error": "json bekleniyor"})
                return
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = 0
            if length <= 0:
                self._send(400, {"error": "bos govde"})
                return
            if length > MAX_BODY:
                self._send(413, {"error": "govde cok buyuk"})
                return
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, UnicodeDecodeError):
                self._send(400, {"error": "gecersiz json"})
                return
            if not isinstance(payload, dict) or not (payload.get("pageUrl") or payload.get("mediaUrl")):
                self._send(400, {"error": "adres yok"})
                return
            try:
                on_job(payload)
            except Exception:
                self._send(500, {"error": "uygulama isi alamadi"})
                return
            self._send(200, {"ok": True})

    return Handler


class _ExclusiveServer(ThreadingHTTPServer):
    # Windows'ta SO_REUSEADDR aynı portun ikinci kez açılmasına izin verir;
    # tek kopya kontrolü bozulmasın diye portu özel kullanıma alıyoruz.
    allow_reuse_address = False

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()


def start_server(on_job, token: str, port: int = DEFAULT_PORT, info=None):
    """Dinleyiciyi arka planda başlatır. Port doluysa None döner."""
    try:
        server = _ExclusiveServer(("127.0.0.1", port), _make_handler(on_job, token, info))
    except OSError:
        return None
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def ping(port: int = DEFAULT_PORT, timeout: float = 1.0) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/ping", timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8")).get("app") == APP_ID
    except (OSError, ValueError, urllib.error.URLError):
        return False


LEGACY_VERSION = "2.0.0"  # Omreel adından önceki "Video İndirici" kopyaları köprüde bu numarayı bildirirdi
OWN_IMAGES = ("omreel.exe", "videoindirici.exe")


def running_version(port: int = DEFAULT_PORT, timeout: float = 1.0):
    """Portta bizim uygulamamız varsa bildirdiği sürüm ('' = bildirmiyor), yoksa None."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/ping", timeout=timeout) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (OSError, ValueError, urllib.error.URLError):
        return None
    return str(data.get("version") or "") if data.get("app") == APP_ID else None


def is_older(running: str, own: str = VERSION) -> bool:
    """Çalışan kopya bu sürümden eski mi? Eski ad dönemindeki '2.0.0' ve sürümsüz kopyalar eskidir."""
    if not running or running == LEGACY_VERSION:
        return True
    try:
        return _vtuple(running) < _vtuple(own)
    except ValueError:
        return True


def _vtuple(version: str):
    return tuple((list(map(int, version.split("."))) + [0, 0, 0])[:3])


def _hidden():
    return {"creationflags": 0x08000000} if os.name == "nt" else {}  # CREATE_NO_WINDOW


def listener_pid(port: int = DEFAULT_PORT):
    """127.0.0.1:port'u dinleyen sürecin kimliği (Windows, netstat)."""
    import subprocess
    try:
        out = subprocess.run(["netstat", "-ano", "-p", "TCP"], capture_output=True, text=True,
                             timeout=10, **_hidden()).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in out.splitlines():
        cols = line.split()
        if len(cols) >= 5 and cols[1] == f"127.0.0.1:{port}" and cols[3].upper() == "LISTENING":
            return int(cols[4]) if cols[4].isdigit() else None
    return None


def replace_older_instance(port: int = DEFAULT_PORT, own: str = VERSION, wait: float = 8.0) -> bool:
    """Portta bu sürümden eski bir Omreel/Video İndirici çalışıyorsa kapatır.

    Eklenti işleri bu porta gönderdiği için eski kopya açık kaldıkça yeni sürüm hiç devreye
    girmez. Yalnız süreç adı bizim exe'lerimizden biriyse dokunulur. Kapatıldıysa True döner.
    """
    import subprocess
    import time
    running = running_version(port)
    if running is None or not is_older(running, own):
        return False
    pid = listener_pid(port)
    if not pid or pid == os.getpid():
        return False
    try:
        image = subprocess.run(["tasklist", "/fi", f"PID eq {pid}", "/fo", "csv", "/nh"], capture_output=True,
                               text=True, timeout=10, **_hidden()).stdout.split(",")[0].strip('"').lower()
    except (OSError, subprocess.SubprocessError):
        return False
    if image not in OWN_IMAGES:
        return False
    subprocess.run(["taskkill", "/PID", str(pid), "/T", "/F"], capture_output=True, timeout=15, **_hidden())
    deadline = time.time() + wait
    while time.time() < deadline:
        if running_version(port, timeout=0.5) is None:
            return True
        time.sleep(0.25)
    return False


PROTOCOL_KEY = r"Software\Classes\videoindirici"


def register_protocol(exe: str, key: str = PROTOCOL_KEY) -> bool:
    """videoindirici:// bağlantılarını bu exe'ye yönlendirir; eklenti kapalı uygulamayı böyle açar.

    Her açılışta denetlenir: exe taşınır ya da eski kopya silinirse kayıt olmayan bir dosyayı
    gösterir ve eklenti uygulamayı açamaz. Kayıt değiştiyse True döner.
    """
    if os.name != "nt":
        return False
    import winreg
    command = f'"{exe}" "%1"'
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key + r"\shell\open\command") as k:
            if winreg.QueryValueEx(k, "")[0] == command:
                return False
    except OSError:
        pass
    try:
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key) as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, "URL:Omreel Protocol")
            winreg.SetValueEx(k, "URL Protocol", 0, winreg.REG_SZ, "")
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key + r"\shell\open\command") as k:
            winreg.SetValueEx(k, "", 0, winreg.REG_SZ, command)
    except OSError:
        return False
    return True


def forward_to_running(payload: dict, token: str, port: int = DEFAULT_PORT) -> bool:
    """Çalışan kopyaya iş iletir. payload boşsa yalnız pencereyi öne getirmek için ping atar."""
    if not ping(port):
        return False
    if not payload:
        payload = {"focusOnly": True, "pageUrl": "about:focus"}
    request = urllib.request.Request(
        f"http://127.0.0.1:{port}/download",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "X-Token": token},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=3) as resp:
            return resp.status == 200
    except (OSError, urllib.error.URLError):
        return False
