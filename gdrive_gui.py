"""Omreel — masaüstü uygulaması.

Arayüz HTML/CSS ile çizilir (pywebview, Windows'un WebView2 bileşeni). Bütün durum burada, Python'da
tutulur; arayüz yalnız gösterir ve kısa aralıklarla olayları sorar. Böylece sayfa yenilense de bir
şey kaybolmaz ve web içeriğinden gelen metinler (başlık, adres, hata) hiçbir zaman kod olarak çalışmaz.
"""

import ytdlp_loader  # noqa: F401  yt-dlp'yi içe aktaran her modülden önce gelmeli

import ctypes
import ctypes.wintypes
import io
import json
import os
import queue
import subprocess
import sys
import threading
import time
import uuid
from collections import deque
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import bridge
import i18n
import jobs
import library
from i18n import tr_text
import ytdlp_update

from version import APP_NAME, __version__ as APP_VERSION  # noqa: E402
APP_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
RES_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
HISTORY_FILE = bridge.config_dir() / "history.json"
COVERS_DIR = bridge.config_dir() / "covers"

SUPPORTED_SOURCES = {
    "drive.google.com": "Google Drive", "docs.google.com": "Google Drive",
    "youtube.com": "YouTube", "youtu.be": "YouTube",
    "facebook.com": "Facebook", "fb.watch": "Facebook",
    "instagram.com": "Instagram", "x.com": "X", "twitter.com": "X",
    "tiktok.com": "TikTok", "vimeo.com": "Vimeo", "dailymotion.com": "Dailymotion",
    "twitch.tv": "Twitch", "reddit.com": "Reddit",
}


# --- Saf yardımcılar ---------------------------------------------------------

def detect_source(url):
    try:
        host = urlparse(url).netloc.lower()
    except ValueError:
        return "Bilinmeyen"
    if host.startswith("www."):
        host = host[4:]
    for domain, source in SUPPORTED_SOURCES.items():
        if host == domain or host.endswith(f".{domain}"):
            return source
    return host or "Bağlantı"


def extract_start_url(argv):
    for arg in argv[1:]:
        if arg.startswith("videoindirici://"):
            values = parse_qs(urlparse(arg).query)  # parse_qs zaten çözer; ikinci kez çözmek adresi bozar
            return values.get("url", [""])[0]
        if arg.startswith(("http://", "https://")):
            return arg
    return ""


def default_download_folder():
    downloads = Path.home() / "Downloads"
    if downloads.exists() and os.access(downloads, os.W_OK):
        return str(downloads)
    fallback = APP_DIR / "downloads"
    fallback.mkdir(exist_ok=True)
    return str(fallback)


def format_size(size):
    if not size:
        return None
    sep = "," if i18n.language() == "tr" else "."
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024:
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}".replace(".", sep)
        size /= 1024
    return f"{size:.1f} TB".replace(".", sep)


MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def file_date(ts):
    """Dosyalar ekranındaki tarih: TR '07.12.2026 09:10', EN 'Dec 7, 2026 09:10'."""
    d = datetime.fromtimestamp(ts)
    if i18n.language() == "en":
        return f"{MONTHS_EN[d.month - 1]} {d.day}, {d.year} {d:%H:%M}"
    return d.strftime("%d.%m.%Y %H:%M")


def describe_default(cfg):
    """Ayarlardaki varsayılanın kısa anlatımı: '1080p, MP4' / 'Yalnız ses, MP3'."""
    if cfg.get("mode") == "audio":
        return f"Yalnız ses, {str(cfg.get('audio_format', 'mp3')).upper()}"
    height = int(cfg.get("max_height") or 0)
    parts = [f"{height}p" if height else tr_text("En iyi kalite")]
    if cfg.get("container") in ("mp4", "mkv"):
        parts.append(cfg["container"].upper())
    return ", ".join(parts)


def default_choice(cfg):
    return jobs.preset_format(int(cfg.get("max_height") or 0), cfg.get("container", "auto"),
                              cfg.get("mode", "video"), cfg.get("audio_format", "mp3"))


def option(label, choice):
    return {"label": tr_text(label), "spec": choice["spec"], "merge": choice["merge"], "audio": choice["audio"]}


def build_format_options(info, cfg=None):
    """Kalite listesi: Ayarlardaki varsayılan, hazır seçenekler, ardından sitenin kendi biçimleri."""
    cfg = cfg or {}
    container = cfg.get("container", "auto")
    options = [option(f"Ayarlardaki varsayılan ({tr_text(describe_default(cfg))})", default_choice(cfg)),
               option("En iyi kalite", jobs.preset_format(0, container))]
    top = max([f.get("height") or 0 for f in info.get("formats") or []] or [0])
    for h in jobs.HEIGHTS:
        if not top or h < top:
            options.append(option(f"{h}p'ye kadar", jobs.preset_format(h, container)))
    for audio in jobs.AUDIO_FORMATS:
        options.append(option(f"Yalnız ses, {audio.upper()}", jobs.preset_format(mode="audio", audio_format=audio)))
    rows, seen = [], set()
    for item in info.get("formats") or []:
        fid = item.get("format_id")
        if not fid or item.get("vcodec") == "none":
            continue
        height = item.get("height")
        ext = (item.get("ext") or "?").lower()
        has_audio = item.get("acodec") not in (None, "none")
        parts = [f"{height}p" if height else tr_text("Kaynak")]
        if item.get("fps"):
            parts.append(f"{int(item['fps'])} fps")
        parts.append(ext.upper())
        size = format_size(item.get("filesize") or item.get("filesize_approx"))
        if size:
            parts.append(size)
        label = ", ".join(parts)
        if has_audio:
            spec = fid
        elif ext == "mp4":
            spec = f"{fid}+bestaudio[ext=m4a]/{fid}+bestaudio/best"
        else:
            spec = f"{fid}+bestaudio/best"
        merge = ext if ext in ("mp4", "webm", "mkv") and not has_audio else ""
        if label in seen:
            label = f"{label} ({fid})"
        seen.add(label)
        rows.append((height or 0, label, spec, merge))
    rows.sort(key=lambda r: r[0], reverse=True)
    options += [{"label": label, "spec": spec, "merge": merge, "audio": ""} for _, label, spec, merge in rows]
    return options


def load_history():
    for path in (HISTORY_FILE, APP_DIR / "history.json"):
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(data, list):
            for record in data:
                record.setdefault("id", uuid.uuid4().hex[:12])
            return data
    return []


def read_clipboard_text() -> str:
    """Windows panosundaki metni okur (tkinter gerektirmeden)."""
    if os.name != "nt":
        return ""
    user32, kernel32 = ctypes.windll.user32, ctypes.windll.kernel32
    user32.GetClipboardData.restype = ctypes.c_void_p
    kernel32.GlobalLock.restype = ctypes.c_void_p
    kernel32.GlobalLock.argtypes = [ctypes.c_void_p]
    kernel32.GlobalUnlock.argtypes = [ctypes.c_void_p]
    if not user32.OpenClipboard(None):
        return ""
    try:
        handle = user32.GetClipboardData(13)  # CF_UNICODETEXT
        if not handle:
            return ""
        pointer = kernel32.GlobalLock(handle)
        if not pointer:
            return ""
        try:
            return ctypes.wstring_at(pointer)[:4096]
        finally:
            kernel32.GlobalUnlock(handle)
    finally:
        user32.CloseClipboard()


def save_history_cover(item_id, data_uri):
    """Geçmiş için küçük kapak dosyası; data_uri None ise siler."""
    if not item_id or not all(c.isalnum() for c in str(item_id)):
        return
    path = COVERS_DIR / f"{item_id}.jpg"
    try:
        if not data_uri:
            path.unlink(missing_ok=True)
            return
        import base64
        from PIL import Image
        raw = base64.b64decode(data_uri.split(",", 1)[1])
        image = Image.open(io.BytesIO(raw)).convert("RGB")
        image.thumbnail((200, 200))
        COVERS_DIR.mkdir(parents=True, exist_ok=True)
        image.save(path, "JPEG", quality=78)
    except Exception:
        pass


def data_uri_of(path):
    try:
        import base64
        return "data:image/jpeg;base64," + base64.b64encode(Path(path).read_bytes()).decode("ascii")
    except OSError:
        return None


def file_cover(entry):
    """Dosyanın kapağı: indirme geçmişinden ya da videodan çekilmiş kare (yoksa None)."""
    cover = history_cover(entry.get("historyId")) if entry.get("historyId") else None
    return cover or data_uri_of(COVERS_DIR / f"f_{entry['id']}.jpg")


def localize(kind, data):
    """Arayüze giden olaydaki kullanıcı metinlerini seçili dile çevirir (kopya üzerinde)."""
    if not isinstance(data, dict) or i18n.language() == "tr":
        return data
    if kind == "item":
        return dict(data, note=tr_text(data.get("note")), source=tr_text(data.get("source")))
    if kind in ("preview_error", "drive", "ytdlp_check") and data.get("message"):
        return dict(data, message=tr_text(data["message"]))
    if kind == "incoming":
        return dict(data, source=tr_text(data.get("source")))
    return data


def history_cover(item_id):
    if not item_id or not all(c.isalnum() for c in str(item_id)):
        return None
    path = COVERS_DIR / f"{item_id}.jpg"
    try:
        import base64
        return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode("ascii")
    except OSError:
        return None


def reveal_in_explorer(path):
    try:
        if path and os.path.exists(path):
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])
        elif path and os.path.isdir(os.path.dirname(path)):
            os.startfile(os.path.dirname(path))
    except OSError:
        pass


def eta_text(seconds):
    if not seconds:
        return ""
    seconds = int(seconds)
    if seconds >= 3600:
        return f"{seconds // 3600} sa {seconds % 3600 // 60} dk"
    return f"{seconds // 60}:{seconds % 60:02d}"


# --- Çekirdek ---------------------------------------------------------------

class Core:
    def __init__(self, cfg):
        self.cfg = cfg
        self.download_folder = cfg.get("download_folder") or default_download_folder()
        self.history = load_history()
        self.items = {}          # kuyruk: id -> görünen kayıt
        self.jobs = {}           # id -> jobs.Job
        self.cancel = {}         # id -> threading.Event
        self.contexts = {}       # giriş alanındaki adres için bağlam: ctx -> jobs.Job
        self.formats = {}        # ctx -> [(etiket, spec, merge)]
        self.previews = {}       # ctx -> {title, cover, accent, ...}
        self.events = deque()
        self.lock = threading.Lock()
        self.work = queue.Queue()
        self.window = None
        self.tray = None
        self.in_background = False  # pencere kapalı, indirmeler bildirim alanından sürüyor
        self.background_failed = False
        self.quitting = False
        self.drive_state = "unknown"
        self.files = {}             # dosya kimliği -> tarama kaydı (yol yalnız burada)
        self.moves = {}             # kuyruk kimliği -> taşınacak yerel yol
        self.move_ids = {}          # kuyruk kimliği -> dosya kimliği
        self.cover_work = queue.Queue()
        self.cover_pending = set()
        self.cover_thread_started = False
        # /ping eklentiye yalnız varsayılan hedefi söyler (gizli bilgi yok).
        self.server = bridge.start_server(self.on_bridge_job, cfg["token"],
                                          info=lambda: {"defaultTarget": self.cfg.get("last_target", "local"),
                                                       "language": self.cfg.get("language", "tr")})
        threading.Thread(target=self.worker_loop, daemon=True).start()
        threading.Thread(target=self.update_ytdlp, daemon=True).start()
        threading.Thread(target=self.check_drive, daemon=True).start()

    # olaylar
    def raise_window(self):
        """Tarayıcıdan iş gelince pencereyi öne getir (küçültülmüşse geri aç)."""
        self.leave_background()
        hwnd = own_window(APP_NAME)
        if not hwnd or os.name != "nt":
            return
        user32 = ctypes.windll.user32
        h = ctypes.c_void_p(hwnd)
        if user32.IsIconic(h):
            user32.ShowWindow(h, 9)  # SW_RESTORE
        # Windows başka uygulamanın öne geçmesini kısıtlar: kısa süre en üste alıp bırakmak güvenilir yol.
        user32.SetWindowPos(h, ctypes.c_void_p(-1), 0, 0, 0, 0, 0x0003)   # HWND_TOPMOST, NOMOVE|NOSIZE
        user32.SetWindowPos(h, ctypes.c_void_p(-2), 0, 0, 0, 0, 0x0043)   # HWND_NOTOPMOST, +SHOWWINDOW
        user32.SetForegroundWindow(h)

    def emit(self, kind, data=None):
        if kind == "focus":
            threading.Thread(target=self.raise_window, daemon=True).start()
        data = localize(kind, data)
        with self.lock:
            self.events.append({"kind": kind, "data": data})
            while len(self.events) > 2000:
                self.events.popleft()

    def drain(self):
        with self.lock:
            out = list(self.events)
            self.events.clear()
        return out

    # durum anlık görüntüsü
    def snapshot(self):
        import yt_dlp.version
        return {
            "bridge": self.server is not None,
            "appVersion": APP_VERSION,
            "ytdlp": {"version": yt_dlp.version.__version__, "updated": ytdlp_loader.SOURCE == "updated"},
            "target": self.cfg.get("last_target", "local"),
            "folder": self.download_folder,
            "autoStart": bool(self.cfg.get("auto_start")),
            "drive": {"state": self.drive_state,
                      "where": f"{self.cfg['rclone_remote']}:{self.cfg['drive_folder']}"},
            "queue": [localize("item", i) for i in sorted(self.items.values(), key=lambda x: x["created"])],
            "settings": self.settings(),
            "history": [dict(r, cover=history_cover(r.get("id"))) for r in self.history[:120]],
        }

    # eklentiden / ikinci kopyadan gelen iş
    def on_bridge_job(self, payload):
        if payload.get("focusOnly"):
            self.emit("focus")
            return
        job = jobs.job_from_payload(payload)
        self.apply_default(job)
        from_protocol = bool(payload.get("fromProtocol"))
        # Tarayıcıdaki ad penceresinden gelen iş hemen başlar; protokol bağlantısı (her web sayfası
        # açabilir) asla kendiliğinden başlamaz.
        start_now = bool(payload.get("startNow")) and not from_protocol
        # Tarayıcıda o indirme için seçilen hedef varsayılanı değiştirmez, yalnız bu işe uygulanır.
        target = payload.get("target") if payload.get("target") in ("local", "drive") else self.cfg.get("last_target", "local")
        if (start_now or self.cfg.get("auto_start")) and not from_protocol:
            self.enqueue_job(job, target)
            self.emit("focus")
            return
        ctx = uuid.uuid4().hex[:10]
        self.contexts[ctx] = job
        self.emit("incoming", {"ctx": ctx, "url": job.display_url, "fileName": job.file_name,
                               "title": job.title, "source": detect_source(job.display_url),
                               "hasContext": bool(job.cookies or job.media_url)})
        self.emit("focus")
        self.fetch_preview(ctx, job.display_url)

    # giriş alanındaki adres için önizleme ve kaliteler
    def fetch_preview(self, ctx, url):
        job = self.contexts.get(ctx)
        if job is None or job.display_url != url:
            job = jobs.Job(page_url=url)
            self.contexts[ctx] = job

        def run():
            import media_meta  # PIL: yalnız arayüz yolunda yüklenir
            try:
                used, info = jobs.probe(job)
                job.resolved_url = used
                if not job.title:
                    job.title = info.get("title") or ""
                options = build_format_options(info, self.cfg)
                self.formats[ctx] = options
                cover, accent = media_meta.cover(media_meta.best_thumbnail(info) or job.poster, job.referer)
                preview = {
                    "ctx": ctx, "title": jobs.pick_stem(job, used, info), "source": detect_source(job.display_url),
                    "duration": info.get("duration"), "height": info.get("height"),
                    "cover": cover, "accent": accent, "formats": [o["label"] for o in options],
                }
                self.previews[ctx] = preview
                self.emit("preview", preview)
            except jobs.JobError as e:
                self.emit("preview_error", {"ctx": ctx, "message": str(e)})
            except Exception as e:
                self.emit("preview_error", {"ctx": ctx, "message": f"Beklenmedik hata: {e}"})

        threading.Thread(target=run, daemon=True).start()

    def enqueue(self, data):
        url = str(data.get("url") or "").strip()
        ctx = data.get("ctx")
        if not url.startswith(("http://", "https://")):
            return {"ok": False, "message": "Geçerli bir bağlantı girin."}
        job = self.contexts.get(ctx) if ctx else None
        if job is None or job.display_url != url:
            job = jobs.Job(page_url=url)
        job = jobs.Job(**{**job.__dict__})
        options = self.formats.get(ctx) or [option("Ayarlardaki varsayılan", default_choice(self.cfg))]
        index = data.get("format") if isinstance(data.get("format"), int) else 0
        chosen = options[index] if 0 <= index < len(options) else options[0]
        job.format_spec, job.merge_format, job.audio_format = chosen["spec"], chosen["merge"], chosen["audio"]
        if "fileName" in data:
            job.file_name = jobs.clean_file_name(data.get("fileName"))
        target = "drive" if data.get("target") == "drive" else "local"
        if target == "drive" and not jobs.rclone_path():
            return {"ok": False, "message": "Drive için rclone gerekli: PowerShell'de winget install Rclone.Rclone"}
        item_id = self.enqueue_job(job, target, self.previews.get(ctx))
        return {"ok": True, "id": item_id}

    def enqueue_job(self, job, target, preview=None):
        job.target = target
        item_id = uuid.uuid4().hex[:12]
        item = {
            "id": item_id, "title": job.file_name or (preview or {}).get("title") or job.title or job.display_url,
            "source": detect_source(job.display_url), "target": target, "status": "queued",
            "ratio": 0, "speed": 0, "eta": "", "note": "Sırada", "path": "",
            "cover": (preview or {}).get("cover"), "accent": (preview or {}).get("accent"),
            "duration": (preview or {}).get("duration"), "created": time.time(),
        }
        self.items[item_id] = item
        self.jobs[item_id] = job
        self.cancel[item_id] = threading.Event()
        self.emit("item", item)
        if not item["cover"]:
            threading.Thread(target=self.fill_cover, args=(item_id,), daemon=True).start()
        self.work.put(item_id)
        return item_id

    def fill_cover(self, item_id):
        import media_meta
        job = self.jobs.get(item_id)
        if not job:
            return
        try:
            used, info = jobs.probe(job)
            url = media_meta.best_thumbnail(info) or job.poster
            title = jobs.pick_stem(job, used, info)
        except Exception:
            url, title = job.poster, None
        cover, accent = media_meta.cover(url, job.referer) if url else (None, media_meta.DEFAULT_ACCENT)
        self.update_item(item_id, cover=cover, accent=accent,
                         **({"title": title} if title and not job.file_name else {}))

    def update_item(self, item_id, **changes):
        item = self.items.get(item_id)
        if not item:
            return
        item.update(changes)
        self.emit("item", item)

    def cancel_item(self, item_id):
        flag = self.cancel.get(item_id)
        if flag:
            flag.set()
            if self.items.get(item_id, {}).get("status") == "queued":
                self.update_item(item_id, status="cancelled", note="İptal edildi")

    def dismiss(self, item_id):
        item = self.items.get(item_id)
        if item and item["status"] in ("done", "failed", "cancelled"):
            del self.items[item_id]
            self.emit("removed", {"id": item_id})

    def worker_loop(self):
        while True:
            item_id = self.work.get()
            job, flag = self.jobs.get(item_id), self.cancel.get(item_id)
            if job is None or flag is None or flag.is_set():
                continue
            self.update_item(item_id, status="active", note="Başlıyor")
            try:
                if item_id in self.moves:
                    self.run_move(item_id, flag)
                    continue
                if job.target == "drive":
                    dest = jobs.stream_to_drive(
                        job, self.cfg["rclone_remote"], self.cfg["drive_folder"],
                        on_progress=lambda r, n, s=None, e=None, i=item_id: self.update_item(
                            i, ratio=r if r is not None else self.items[i]["ratio"],
                            note=n or "Drive'a aktarılıyor", speed=s or 0, eta=e or ""),
                        cancel_event=flag,
                    )
                    self.finish(item_id, dest, "Drive'a kaydedildi")
                else:
                    info, path = jobs.run_local(job, self.download_folder, hook=self.make_hook(item_id, flag),
                                                cancel_event=flag)
                    self.finish(item_id, path, "İndirildi", info.get("filesize") or info.get("filesize_approx"))
            except jobs.JobError as e:
                cancelled = flag.is_set()
                self.update_item(item_id, status="cancelled" if cancelled else "failed",
                                 note="İptal edildi" if cancelled else str(e), speed=0)
            except Exception as e:
                self.update_item(item_id, status="failed", note=f"Beklenmedik hata: {e}", speed=0)
            finally:
                try:
                    self.background_item_done(item_id)
                except Exception:
                    pass  # bildirim sorunu kuyruğu durdurmasın

    # --- Arka planda sürdürme ---------------------------------------------
    EXIT_DELAY = 20  # son bildirim görülebilsin, peş peşe gelen işler uygulamayı yeniden açtırmasın

    def busy_count(self):
        return sum(i["status"] in ("queued", "active") for i in list(self.items.values()))

    def busy_text(self):
        return f"Omreel: {tr_text(f'{self.busy_count()} indirme sürüyor')}"

    def enter_background(self):
        """Süren iş varsa pencereyi gizleyip bildirim alanına iner. İş yoksa False döner."""
        if self.quitting or self.tray is None or not self.busy_count():
            return False
        if not self.in_background:
            self.tray.show(self.busy_text())
            self.in_background, self.background_failed = True, False
            self.window.hide()
            self.tray.notify(tr_text("İndirme arka planda sürüyor"),
                             tr_text("Bitince bildirim gelir. Pencereyi açmak için simgeye tıkla."))
        return True

    def leave_background(self):
        if self.in_background:
            self.in_background = False
            self.tray.hide()
            self.window.show()

    def background_item_done(self, item_id):
        item = self.items.get(item_id)
        if not self.in_background or not item:
            return
        if item["status"] == "done":
            self.tray.notify(tr_text("İndirme bitti"), item["title"])
        elif item["status"] == "failed":
            self.background_failed = True
            self.tray.notify(tr_text("İndirme tamamlanamadı"), f"{item['title']}\n{tr_text(item['note'])}")
        if self.busy_count():
            self.tray.show(self.busy_text())
        else:
            self.tray.show("Omreel")
            threading.Timer(self.EXIT_DELAY, self.exit_if_idle).start()

    def exit_if_idle(self):
        """Arka planda iş kalmadıysa kapanır. Hata varsa açık kalır: nedeni pencerede görülebilsin."""
        if self.in_background and not self.background_failed and not self.busy_count():
            self.quit()

    def quit(self):
        self.quitting = True
        self.window.destroy()

    def on_closing(self):
        if self.enter_background():
            return False  # pywebview kapanışı iptal eder
        self.quitting = True
        self.shutdown()
        if self.tray:
            self.tray.hide()
        return True

    def attach_tray(self):
        """Pencere göründükten sonra çağrılır."""
        from tray import Tray
        import System.Windows.Forms as WinForms
        form = self.window.native

        def allow_session_end(_sender, args):
            # Oturum kapanırken arka plana inmek Windows'un kapanmasını engellerdi.
            if args.Cancel and args.CloseReason == WinForms.CloseReason.WindowsShutDown:
                self.quitting = True
                self.shutdown()
                args.Cancel = False

        form.FormClosing += allow_session_end
        self.tray = Tray(form, str(RES_DIR / "assets" / "icon.ico"),
                         on_open=lambda: self.emit("focus"), on_quit=self.quit, busy=self.busy_count)

    # --- Dosyalar --------------------------------------------------------
    def files_snapshot(self):
        """İndirme klasöründeki medya dosyaları, seri gruplarıyla. Yol arayüze gitmez."""
        entries = library.scan(self.download_folder, self.history)
        self.files = {e["id"]: e for e in entries}
        missing = []
        groups = []
        for g in library.group(entries):
            items = []
            for e in g["items"]:
                cover = file_cover(e)
                if cover is None and e["kind"] == "video":
                    missing.append(e)
                items.append({
                    "id": e["id"], "name": e["name"], "ext": e["ext"].upper(), "size": format_size(e["size"]) or "",
                    "bytes": e["size"], "mtime": e["mtime"], "date": file_date(e["mtime"]),
                    "series": e["series"], "number": e["number"], "source": e["source"], "kind": e["kind"],
                    "cover": cover, "moving": e["id"] in self.moving_ids(),
                })
            groups.append({"series": g["series"], "items": items})
        if missing:
            self.queue_covers(missing)
        return {"folder": self.download_folder, "count": len(entries),
                "total": format_size(sum(e["size"] for e in entries)) or "0 B", "groups": groups}

    def moving_ids(self):
        return {fid for item_id, fid in self.move_ids.items()
                if self.items.get(item_id, {}).get("status") in ("queued", "active")}

    def queue_covers(self, entries):
        for e in entries:
            if e["id"] not in self.cover_pending:
                self.cover_pending.add(e["id"])
                self.cover_work.put(e)
        if not self.cover_thread_started:
            self.cover_thread_started = True
            threading.Thread(target=self.cover_loop, daemon=True).start()

    def cover_loop(self):
        while True:
            e = self.cover_work.get()
            try:
                out = COVERS_DIR / f"f_{e['id']}.jpg"
                if library.make_cover(e["path"], str(out)):
                    self.emit("file_cover", {"id": e["id"], "cover": data_uri_of(out)})
            except Exception:
                pass
            finally:
                self.cover_pending.discard(e["id"])

    def file_path(self, fid):
        entry = self.files.get(str(fid))
        if not entry or not os.path.isfile(entry["path"]):
            raise jobs.JobError("Dosya bulunamadı; liste yenilendi.")
        return entry

    def file_rename(self, fid, name):
        entry = self.file_path(fid)
        new_path = library.rename(entry["path"], name)
        old_norm = os.path.normcase(os.path.abspath(entry["path"]))
        for record in self.history:
            if os.path.normcase(os.path.abspath(record.get("path", ""))) == old_norm:
                record["path"] = new_path
                record["title"] = os.path.splitext(os.path.basename(new_path))[0]
        self.save_history()
        old_cover = COVERS_DIR / f"f_{fid}.jpg"
        if old_cover.exists():
            try:
                old_cover.replace(COVERS_DIR / f"f_{library.file_id(new_path)}.jpg")
            except OSError:
                pass
        return os.path.splitext(os.path.basename(new_path))[0]

    def file_trash(self, fid):
        entry = self.file_path(fid)
        library.to_recycle_bin(entry["path"])
        try:
            (COVERS_DIR / f"f_{fid}.jpg").unlink(missing_ok=True)
        except OSError:
            pass

    def file_to_drive(self, fid):
        entry = self.file_path(fid)
        if fid in self.moving_ids():
            return None
        if self.drive_state != "ready":
            raise jobs.JobError("Önce Drive'a bağlan (alt çubuktaki Drive bağlantısı).")
        item_id = uuid.uuid4().hex[:12]
        self.items[item_id] = {
            "id": item_id, "title": entry["name"], "source": "Bilgisayardan", "target": "drive", "status": "queued",
            "ratio": 0, "speed": 0, "eta": "", "note": "Taşınmayı bekliyor", "path": "",
            "cover": file_cover(entry), "accent": None, "duration": None, "created": time.time(), "move": True,
        }
        self.moves[item_id] = entry["path"]
        self.move_ids[item_id] = fid
        self.cancel[item_id] = threading.Event()
        self.jobs[item_id] = jobs.Job(page_url="file:///" + entry["path"], target="drive")
        self.emit("item", self.items[item_id])
        self.work.put(item_id)
        return item_id

    def run_move(self, item_id, flag):
        path = self.moves[item_id]
        try:
            dest = library.move_to_drive(
                path, self.cfg["rclone_remote"], self.cfg["drive_folder"],
                on_progress=lambda r, n, sp=None, e=None: self.update_item(
                    item_id, ratio=r, note=n, speed=sp or 0, eta=e or ""),
                cancel_event=flag,
            )
        except jobs.JobError as e:
            cancelled = flag.is_set()
            self.update_item(item_id, status="cancelled" if cancelled else "failed",
                             note=str(e), speed=0)
            self.emit("files_changed")
            return
        norm = os.path.normcase(os.path.abspath(path))
        for record in self.history:
            if os.path.normcase(os.path.abspath(record.get("path", ""))) == norm:
                record["path"], record["target"] = dest, "drive"
        self.save_history()
        self.update_item(item_id, status="done", ratio=1, speed=0, eta="", path=dest,
                         note="Drive'a taşındı, bilgisayarda yer açıldı")
        self.emit("files_changed")

    def save_history(self):
        try:
            HISTORY_FILE.write_text(json.dumps(self.history, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass

    def finish(self, item_id, path, label, size=None):
        item = self.items.get(item_id)
        if not item:
            return
        if item["target"] == "local" and path and os.path.exists(path):
            size = os.path.getsize(path)
        self.update_item(item_id, status="done", ratio=1, speed=0, eta="", path=str(path),
                         note=label, size=format_size(size) or "")
        record = {
            "id": item_id, "title": item["title"], "path": str(path), "source": item["source"],
            "target": item["target"], "date": datetime.now().strftime("%Y-%m-%d %H:%M"),
            "size": format_size(size) or "",
        }
        save_history_cover(item_id, item.get("cover"))
        self.history.insert(0, record)
        for old in self.history[300:]:
            save_history_cover(old.get("id"), None)
        del self.history[300:]
        try:
            HISTORY_FILE.write_text(json.dumps(self.history, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
        self.emit("history", dict(record, cover=history_cover(item_id)))
        if item["target"] == "local":
            self.emit("files_changed")

    def make_hook(self, item_id, flag):
        last = [0.0]

        def hook(d):
            if flag.is_set():
                raise jobs.JobError("İptal edildi.")
            now = time.time()
            if d.get("status") == "downloading" and now - last[0] >= 0.25:
                last[0] = now
                total = d.get("total_bytes") or d.get("total_bytes_estimate")
                done = d.get("downloaded_bytes") or 0
                self.update_item(item_id, ratio=(done / total) if total else self.items[item_id]["ratio"],
                                 speed=d.get("speed") or 0, eta=eta_text(d.get("eta")),
                                 note=f"{format_size(done) or '0 B'} / {format_size(total) or '?'}")
            elif d.get("status") == "finished":
                job = self.jobs.get(item_id)
                note = "Ses dönüştürülüyor" if job and job.audio_format else "Birleştiriliyor"
                self.update_item(item_id, speed=0, eta="", note=note)
        return hook

    # ayarlar
    SETTING_RULES = {
        "language": lambda v: v in i18n.LANGS,
        "max_height": lambda v: v in (0,) + jobs.HEIGHTS,
        "container": lambda v: v in jobs.CONTAINERS,
        "mode": lambda v: v in ("video", "audio"),
        "audio_format": lambda v: v in jobs.AUDIO_FORMATS,
        "auto_start": lambda v: isinstance(v, bool),
        "last_target": lambda v: v in ("local", "drive"),
        "drive_folder": lambda v: isinstance(v, str) and 0 < len(v.strip()) <= 120 and not any(c in v for c in '\\:*?"<>|'),
    }

    def settings(self):
        keys = ("language", "max_height", "container", "mode", "audio_format", "auto_start", "last_target",
                "drive_folder", "rclone_remote")
        return {k: self.cfg.get(k) for k in keys} | {"folder": self.download_folder,
                                                    "defaultLabel": tr_text(describe_default(self.cfg))}

    def set_setting(self, key, value):
        rule = self.SETTING_RULES.get(key)
        if key == "max_height":
            try:
                value = int(value)
            except (TypeError, ValueError):
                return False
        if key == "drive_folder" and isinstance(value, str):
            value = value.strip().strip("/")
        if not rule or not rule(value):
            return False
        self.cfg[key] = value
        bridge.save_config(self.cfg)
        if key == "language":
            i18n.set_language(value)
        if key == "last_target" and value == "drive":
            threading.Thread(target=self.check_drive, daemon=True).start()
        self.emit("settings", self.settings())
        return True

    def apply_default(self, job):
        choice = default_choice(self.cfg)
        job.format_spec, job.merge_format, job.audio_format = choice["spec"], choice["merge"], choice["audio"]

    def check_ytdlp_now(self):
        def run():
            import yt_dlp.version
            try:
                new = ytdlp_update.check_and_update(yt_dlp.version.__version__, force=True)
            except Exception as e:
                self.emit("ytdlp_check", {"ok": False, "message": str(e)})
                return
            self.emit("ytdlp_check", {"ok": True, "downloaded": new})
        threading.Thread(target=run, daemon=True).start()

    def set_target(self, target):
        self.cfg["last_target"] = "drive" if target == "drive" else "local"
        bridge.save_config(self.cfg)
        if self.cfg["last_target"] == "drive":
            threading.Thread(target=self.check_drive, daemon=True).start()

    def set_auto(self, value):
        self.cfg["auto_start"] = bool(value)
        bridge.save_config(self.cfg)

    def set_folder(self, folder):
        if folder and os.path.isdir(folder):
            self.download_folder = folder
            self.cfg["download_folder"] = folder
            bridge.save_config(self.cfg)
            self.emit("settings", self.settings())

    def check_drive(self):
        if not jobs.rclone_path():
            state = "missing"
        elif jobs.remote_ready(self.cfg["rclone_remote"]):
            state = "ready"
        else:
            state = "noremote"
        self.drive_state = state
        self.emit("drive", {"state": state})

    def connect_drive(self):
        def run():
            self.emit("drive", {"state": "connecting"})
            try:
                jobs.connect_drive(self.cfg["rclone_remote"], self.cfg.get("google_client_id", ""),
                                   self.cfg.get("google_client_secret", ""))
                self.drive_state = "ready"
                self.emit("drive", {"state": "ready"})
            except jobs.JobError as e:
                self.drive_state = "noremote"
                self.emit("drive", {"state": "noremote", "message": str(e)})
        threading.Thread(target=run, daemon=True).start()

    def update_ytdlp(self):
        import yt_dlp.version
        try:
            new = ytdlp_update.check_and_update(yt_dlp.version.__version__)
        except Exception:
            return
        if new:
            self.emit("ytdlp", {"downloaded": new})

    def path_of(self, item_id):
        item = self.items.get(item_id)
        if item and item.get("path"):
            return item["path"]
        for record in self.history:
            if record.get("id") == item_id:
                return record.get("path")
        return None

    def shutdown(self):
        for flag in self.cancel.values():
            flag.set()
        jobs.kill_all_active()
        jobs.cleanup_stale_cookie_files()
        if self.server:
            try:
                self.server.shutdown()
            except Exception:
                pass


class Api:
    """Arayüzün çağırabildiği tek yüzey. Yalnız kimlik ve basit değerler alır; yol almaz."""

    def __init__(self, core):
        self._core = core
        self._maximized = False
        self._restore_rect = None
        self._dragging = False

    def init(self):
        return self._core.snapshot()

    def poll(self):
        return self._core.drain()

    def clipboard(self):
        text = read_clipboard_text().strip()
        return text if text.startswith(("http://", "https://")) and len(text) < 2048 else ""

    def preview(self, url, ctx=None):
        url = str(url or "").strip()
        if not url.startswith(("http://", "https://")):
            return None
        ctx = ctx if isinstance(ctx, str) and ctx in self._core.contexts else uuid.uuid4().hex[:10]
        self._core.fetch_preview(ctx, url)
        return ctx

    def source_of(self, url):
        return detect_source(str(url or ""))

    def enqueue(self, data):
        return self._core.enqueue(data if isinstance(data, dict) else {})

    def cancel(self, item_id):
        self._core.cancel_item(str(item_id))

    def dismiss(self, item_id):
        self._core.dismiss(str(item_id))

    def reveal(self, item_id):
        path = self._core.path_of(str(item_id))
        if path and not str(path).startswith(f"{self._core.cfg['rclone_remote']}:"):
            reveal_in_explorer(path)

    def files(self):
        return self._core.files_snapshot()

    def file_play(self, fid):
        try:
            os.startfile(self._core.file_path(fid)["path"])
            return {"ok": True}
        except (jobs.JobError, OSError) as e:
            return {"ok": False, "message": tr_text(str(e))}

    def file_reveal(self, fid):
        try:
            reveal_in_explorer(self._core.file_path(fid)["path"])
            return {"ok": True}
        except jobs.JobError as e:
            return {"ok": False, "message": tr_text(str(e))}

    def file_rename(self, fid, name):
        try:
            return {"ok": True, "name": self._core.file_rename(str(fid), str(name or ""))}
        except jobs.JobError as e:
            return {"ok": False, "message": tr_text(str(e))}

    def file_trash(self, fid):
        try:
            self._core.file_trash(str(fid))
            return {"ok": True}
        except jobs.JobError as e:
            return {"ok": False, "message": tr_text(str(e))}

    def file_to_drive(self, fid):
        try:
            return {"ok": True, "id": self._core.file_to_drive(str(fid))}
        except jobs.JobError as e:
            return {"ok": False, "message": tr_text(str(e))}

    def open_folder(self):
        try:
            os.startfile(self._core.download_folder)
        except OSError:
            pass

    def choose_folder(self):
        import webview
        result = self._core.window.create_file_dialog(webview.FileDialog.FOLDER,
                                                      directory=self._core.download_folder)
        if result:
            self._core.set_folder(result[0])
        return self._core.download_folder

    def set_target(self, target):
        self._core.set_target(str(target))

    def set_auto(self, value):
        self._core.set_auto(bool(value))

    def connect_drive(self):
        self._core.connect_drive()

    def get_settings(self):
        return self._core.settings()

    def set_setting(self, key, value):
        return self._core.set_setting(str(key), value)

    def check_ytdlp(self):
        self._core.check_ytdlp_now()

    def open_repo(self):
        import webbrowser
        webbrowser.open("https://github.com/akingurel/Omreel")

    def start_drag(self):
        """Başlık çubuğuna basıldı: sol tuş bırakılana kadar pencereyi imleçle taşı.

        WebView2 fareyi yakaladığı için Windows'un kendi taşıma döngüsü (WM_NCLBUTTONDOWN) başlamıyor;
        imleç konumu saniyede ~120 kez okunup pencere elle kaydırılır."""
        hwnd = own_window(APP_NAME)
        if not hwnd or os.name != "nt" or self._dragging:
            return
        self._dragging = True
        threading.Thread(target=self._drag_loop, args=(hwnd,), daemon=True).start()

    def _drag_loop(self, hwnd):
        user32 = ctypes.windll.user32
        h = ctypes.c_void_p(hwnd)
        try:
            cursor, rect = ctypes.wintypes.POINT(), ctypes.wintypes.RECT()
            user32.GetCursorPos(ctypes.byref(cursor))
            user32.GetWindowRect(h, ctypes.byref(rect))
            width, height = rect.right - rect.left, rect.bottom - rect.top
            if self._maximized and self._restore_rect:
                # Kaplanmış pencere sürüklenince eski boyutuna döner; imleç başlıkta aynı oranda kalır.
                l, t, r, b = self._restore_rect
                ratio = (cursor.x - rect.left) / max(width, 1)
                width, height = r - l, b - t
                rect.left, rect.top = int(cursor.x - width * ratio), cursor.y - 18
                user32.SetWindowPos(h, 0, rect.left, rect.top, width, height, 0x0014)
                self._maximized = False
            dx, dy = cursor.x - rect.left, cursor.y - rect.top
            last = (cursor.x, cursor.y)
            while user32.GetAsyncKeyState(0x01) & 0x8000:
                user32.GetCursorPos(ctypes.byref(cursor))
                if (cursor.x, cursor.y) != last:
                    last = (cursor.x, cursor.y)
                    user32.SetWindowPos(h, 0, cursor.x - dx, cursor.y - dy, 0, 0, 0x0015)  # NOSIZE|NOZORDER|NOACTIVATE
                time.sleep(1 / 120)
        finally:
            self._dragging = False

    def minimize(self):
        self._core.window.minimize()

    def toggle_maximize(self):
        """Çerçevesiz pencere sistemin 'ekranı kapla'sıyla görev çubuğunu örter; çalışma alanına elle sığdır."""
        hwnd = own_window(APP_NAME)
        if not hwnd or os.name != "nt":
            return self._maximized
        user32 = ctypes.windll.user32
        h = ctypes.c_void_p(hwnd)
        if self._maximized and self._restore_rect:
            l, t, r, b = self._restore_rect
            user32.SetWindowPos(h, 0, l, t, r - l, b - t, 0x0014)  # NOZORDER|NOACTIVATE
            self._maximized = False
            return False
        rect = ctypes.wintypes.RECT()
        user32.GetWindowRect(h, ctypes.byref(rect))
        self._restore_rect = (rect.left, rect.top, rect.right, rect.bottom)

        class MONITORINFO(ctypes.Structure):
            _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", ctypes.wintypes.RECT),
                        ("rcWork", ctypes.wintypes.RECT), ("dwFlags", ctypes.c_ulong)]

        monitor = user32.MonitorFromWindow(h, 2)  # MONITOR_DEFAULTTONEAREST
        info = MONITORINFO(cbSize=ctypes.sizeof(MONITORINFO))
        user32.GetMonitorInfoW(ctypes.c_void_p(monitor), ctypes.byref(info))
        w = info.rcWork
        user32.SetWindowPos(h, 0, w.left, w.top, w.right - w.left, w.bottom - w.top, 0x0014)
        self._maximized = True
        return True

    def close(self):
        if not self._core.enter_background():
            self._core.window.destroy()


def own_window(title):
    """Bu sürece ait, verilen başlıklı üst düzey pencere (aynı adlı başka uygulama penceresi değil)."""
    user32 = ctypes.windll.user32
    pid, found = os.getpid(), []
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def visit(hwnd, _):
        owner = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(owner))
        if owner.value == pid:
            buffer = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(ctypes.c_void_p(hwnd), buffer, 256)
            if buffer.value == title:
                found.append(hwnd)
                return False
        return True

    user32.EnumWindows(proc(visit), 0)
    return found[0] if found else 0


def style_window(title):
    """Çerçevesiz pencereye Windows'un kenardan boyutlandırma, yuvarlak köşe ve koyu temasını ver."""
    if os.name != "nt":
        return
    user32, dwm = ctypes.windll.user32, ctypes.windll.dwmapi
    hwnd = 0
    for _ in range(50):
        hwnd = own_window(title)
        if hwnd:
            break
        time.sleep(0.1)
    if not hwnd:
        return
    hwnd = ctypes.c_void_p(hwnd)
    style = user32.GetWindowLongW(hwnd, -16)
    user32.SetWindowLongW(hwnd, -16, style | 0x00040000 | 0x00020000 | 0x00010000)  # THICKFRAME|MIN|MAX
    user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x0027)  # FRAMECHANGED|NOMOVE|NOSIZE|NOZORDER
    for attr, value in ((20, 1), (33, 2)):  # koyu mod, yuvarlak köşe
        v = ctypes.c_int(value)
        dwm.DwmSetWindowAttribute(hwnd, attr, ctypes.byref(v), 4)


def run_ytdlp_worker(args):
    """Paketlenmiş exe içinde yt-dlp'yi alt süreç olarak çalıştırır (Drive akışı, güncelleyici)."""
    if sys.stdout is None:
        sys.stdout = io.TextIOWrapper(os.fdopen(1, "wb", buffering=0), encoding="utf-8", write_through=True)
    if sys.stderr is None:
        sys.stderr = io.TextIOWrapper(os.fdopen(2, "wb", buffering=0), encoding="utf-8", errors="replace",
                                      write_through=True)
    import yt_dlp
    try:
        yt_dlp.main(args)
    except SystemExit as e:
        sys.exit(e.code)


def main():
    if sys.argv[1:2] == ["--ytdlp-worker"]:
        run_ytdlp_worker(sys.argv[2:])
        return
    cfg = bridge.load_config()
    i18n.set_language(cfg.get("language", "tr"))
    url = extract_start_url(sys.argv)
    if getattr(sys, "frozen", False) and not os.environ.get("VI_PORT"):
        bridge.register_protocol(sys.executable)
    # Eski bir kopya (ör. önceki sürüm) portu tutuyorsa işleri o alır; önce onu kapat.
    bridge.replace_older_instance()
    if bridge.forward_to_running({"pageUrl": url, "fromProtocol": True} if url else {}, cfg["token"]):
        return
    jobs.cleanup_stale_cookie_files()

    import webview

    core = Core(cfg)
    if url:
        core.on_bridge_job({"pageUrl": url, "fromProtocol": True})
    window = webview.create_window(
        APP_NAME, url=str(RES_DIR / "ui" / "index.html"), js_api=Api(core),
        width=1160, height=760, min_size=(920, 620), frameless=True, easy_drag=False,
        background_color="#0E1216", text_select=False,
    )
    core.window = window
    window.events.shown += lambda: threading.Thread(target=style_window, args=(APP_NAME,), daemon=True).start()
    window.events.shown += core.attach_tray
    window.events.closing += core.on_closing
    webview.start(private_mode=True)


if __name__ == "__main__":
    main()
