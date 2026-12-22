"""İndirme işleri: hangi adresin indirileceği, yt-dlp seçenekleri, çerez dosyası
ve diske yazmadan Google Drive'a akıtma (rclone)."""

import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import parse_qs, urlparse

import yt_dlp

DEFAULT_UA = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
AUTO_FORMAT = "bestvideo[ext=mp4]+bestaudio[ext=m4a]/bestvideo+bestaudio/best"
HEIGHTS = (2160, 1440, 1080, 720, 480, 360)
AUDIO_FORMATS = ("mp3", "m4a")
CONTAINERS = ("auto", "mp4", "mkv")


def preset_format(max_height: int = 0, container: str = "auto", mode: str = "video",
                  audio_format: str = "mp3") -> dict:
    """Ayarlardaki tercihten yt-dlp biçim seçimi: {'spec', 'merge', 'audio'}.

    max_height 0 ise sınır yok. MP4'te tarayıcıların ve telefonların sorunsuz oynattığı
    H.264 + AAC önce denenir; yoksa en iyisi alınıp MP4'e birleştirilir."""
    if mode == "audio":
        audio = audio_format if audio_format in AUDIO_FORMATS else "mp3"
        return {"spec": "bestaudio[ext=m4a]/bestaudio/best", "merge": "", "audio": audio}
    h = f"[height<={int(max_height)}]" if max_height else ""
    if container == "mp4":
        spec = (f"bv*{h}[vcodec^=avc]+ba[ext=m4a]/bv*{h}[ext=mp4]+ba[ext=m4a]/"
                f"bv*{h}+ba/b{h}/bv*+ba/b")
        return {"spec": spec, "merge": "mp4", "audio": ""}
    if container == "mkv":
        return {"spec": f"bv*{h}+ba/b{h}/bv*+ba/b", "merge": "mkv", "audio": ""}
    spec = f"bv*{h}[ext=mp4]+ba[ext=m4a]/bv*{h}+ba/b{h}/bv*+ba/b"
    return {"spec": spec, "merge": "", "audio": ""}
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class JobError(Exception):
    """Kullanıcıya gösterilebilecek Türkçe hata."""


@dataclass
class Job:
    page_url: str = ""
    media_url: str = ""
    referer: str = ""
    media_referer: str = ""  # yakalanan medyayı isteyen çerçevenin Referer'ı
    user_agent: str = ""
    title: str = ""
    cookies: list = field(default_factory=list)
    target: str = "local"  # "local" | "drive"
    format_spec: str = AUTO_FORMAT
    merge_format: str = ""
    audio_format: str = ""  # "mp3" | "m4a": yalnız ses (bilgisayara indirirken dönüştürülür)
    resolved_url: str = ""
    prefer_media: bool = False
    file_name: str = ""  # kullanıcının verdiği ad (uzantısız)
    poster: str = ""  # sayfadaki poster/og:image (yt-dlp kapak bulamazsa)  # kullanıcı belirli bir yakalanan akışı seçti  # format listesi alınırken çalıştığı görülen adres

    @property
    def display_url(self):
        return self.page_url or self.media_url


def job_from_payload(p: dict) -> Job:
    cookies = p.get("cookies") if isinstance(p.get("cookies"), list) else []
    return Job(
        page_url=str(p.get("pageUrl") or "").strip(),
        media_url=str(p.get("mediaUrl") or "").strip(),
        referer=str(p.get("referer") or p.get("pageUrl") or "").strip(),
        media_referer=str(p.get("mediaReferer") or "").strip(),
        user_agent=str(p.get("userAgent") or "").strip(),
        title=str(p.get("title") or "").strip(),
        prefer_media=bool(p.get("preferMedia")),
        file_name=clean_file_name(p.get("fileName")),
        poster=str(p.get("poster") or "") if str(p.get("poster") or "").startswith(("http://", "https://")) else "",
        cookies=[c for c in cookies if isinstance(c, dict)],
    )


@lru_cache(maxsize=1)
def _specific_extractors():
    return [ie for ie in yt_dlp.extractor.gen_extractor_classes() if ie.ie_key() != "Generic"]


@lru_cache(maxsize=256)
def has_specific_extractor(url: str) -> bool:
    if not url.startswith(("http://", "https://")):
        return False
    return any(ie.suitable(url) for ie in _specific_extractors())


def candidate_urls(job: Job) -> list:
    """Denenecek adresler, sırayla. Siteye özel extractor varsa sayfa önce gelir;
    o başarısız olursa yakalanan medya adresine düşülür."""
    order = [job.resolved_url] if job.resolved_url else []
    if job.prefer_media and job.media_url:
        order.append(job.media_url)
    if job.page_url and has_specific_extractor(job.page_url):
        order.append(job.page_url)
    if job.media_url:
        order.append(job.media_url)
    if job.page_url:
        order.append(job.page_url)
    seen, result = set(), []
    for url in order:
        if url not in seen:
            seen.add(url)
            result.append(url)
    return result


def write_cookie_file(cookies) -> str | None:
    if not cookies:
        return None
    lines = ["# Netscape HTTP Cookie File"]
    for c in cookies:
        name, value = c.get("name"), c.get("value")
        domain = c.get("domain") or ""
        if not name or value is None or not domain:
            continue
        host_only = bool(c.get("hostOnly")) or not domain.startswith(".")
        exp = int(c.get("expirationDate") or 0)
        lines.append("\t".join([
            domain,
            "FALSE" if host_only else "TRUE",
            c.get("path") or "/",
            "TRUE" if c.get("secure") else "FALSE",
            str(exp),
            str(name),
            str(value),
        ]))
    if len(lines) == 1:
        return None
    fd, path = tempfile.mkstemp(prefix="vi_cookies_", suffix=".txt")
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return path


def referer_for(job: Job, url: str) -> str:
    if url and url == job.media_url and job.media_referer:
        return job.media_referer
    return job.referer


def js_runtime():
    """YouTube imza çözümü için kurulu bir JavaScript çalıştırıcısı: (ad, yol) ya da None."""
    for name in ("deno", "node", "bun"):
        path = shutil.which(name)
        if path:
            return name, path
    return None


def _headers(job: Job, url: str = "") -> dict:
    headers = {"User-Agent": job.user_agent or DEFAULT_UA}
    referer = referer_for(job, url)
    if referer:
        headers["Referer"] = referer
    return headers


def build_ydl_opts(job: Job, folder: str, hook=None, url: str = ""):
    """yt-dlp seçeneklerini ve iş bitince çağrılacak temizlik fonksiyonunu döndürür."""
    cookie_file = write_cookie_file(job.cookies)
    template = "%(title).180B.%(ext)s"  # run_local kesin adı indirmeden önce belirler
    opts = {
        "format": job.format_spec or AUTO_FORMAT,
        "outtmpl": os.path.join(folder, template),
        "http_headers": _headers(job, url),
        "noplaylist": True,
        "playlist_items": "1",  # çoklu videolu sayfada yalnız ilk video
        "windowsfilenames": True,
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "concurrent_fragment_downloads": 4,
    }
    if job.merge_format:
        opts["merge_output_format"] = job.merge_format
    if job.audio_format in AUDIO_FORMATS:
        opts["postprocessors"] = [{"key": "FFmpegExtractAudio", "preferredcodec": job.audio_format,
                                   "preferredquality": "192"}]
    runtime = js_runtime()
    if runtime:
        opts["js_runtimes"] = {runtime[0]: {"path": runtime[1]}}
    if cookie_file:
        opts["cookiefile"] = cookie_file
    if hook:
        opts["progress_hooks"] = [hook]

    def cleanup():
        if cookie_file:
            try:
                os.remove(cookie_file)
            except OSError:
                pass

    return opts, cleanup


def probe(job: Job):
    """Çalışan ilk adresi bulup bilgisini döndürür: (url, info)."""
    last_error = None
    for url in candidate_urls(job):
        opts, cleanup = build_ydl_opts(job, tempfile.gettempdir(), url=url)
        opts["skip_download"] = True
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(url, download=False)
            info = first_entry(info)
            if info is None:
                raise JobError("Bu adreste video bulunamadı.")
            return url, info
        except Exception as e:  # yt-dlp hata türleri çeşitli
            last_error = e
        finally:
            cleanup()
    raise JobError(_friendly(last_error))


_VIDEO_EXTS = {"mp4", "mkv", "webm", "mov", "m4v", "ts", "avi", "flv", "mp3", "m4a"}
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}
_PARTIAL_SUFFIXES = (".part", ".ytdl", ".temp", ".tmp")


def clean_file_name(name) -> str:
    """Kullanıcının ya da web sayfasının verdiği adı güvenli bir dosya adı köküne çevirir."""
    if not name:
        return ""
    text = str(name).strip()
    stem, dot, ext = text.rpartition(".")
    if dot and ext.lower() in _VIDEO_EXTS:
        text = stem
    text = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", text)
    text = re.sub(r"^[_.\s]+", "", text)  # ../../ gibi önekler ve gizli dosya noktası
    text = text.strip(" .")[:180].strip(" .")
    if text.lower() in _RESERVED:
        text += "_"
    return text


def unique_local_stem(folder: str, stem: str) -> str:
    """Klasörde aynı kökte (uzantısı ne olursa olsun) bitmiş dosya varsa 'Ad (2)' önerir."""
    try:
        names = os.listdir(folder)
    except OSError:
        return stem
    taken = set()
    for name in names:
        if name.lower().endswith(_PARTIAL_SUFFIXES) or ".part-Frag" in name:
            continue
        taken.add(name.rpartition(".")[0].lower() if "." in name else name.lower())
    if stem.lower() not in taken:
        return stem
    for i in range(2, 10000):
        candidate = f"{stem} ({i})"
        if candidate.lower() not in taken:
            return candidate
    return f"{stem} ({os.getpid()})"


def pick_stem(job: Job, url: str, info: dict) -> str:
    """Dosya adı kökü: kullanıcının verdiği ad > (yakalanan akışsa) sekme başlığı > videonun başlığı."""
    if job.file_name:
        return job.file_name
    if url == job.media_url and job.title:
        # Doğrudan akışın "başlığı" çoğunlukla dosya adıdır (index.m3u8); sekme başlığı daha anlamlı.
        return clean_file_name(job.title) or "video"
    return clean_file_name(info.get("title")) or clean_file_name(job.title) or "video"


def run_local(job: Job, folder: str, hook=None, cancel_event=None):
    """Bilgisayara indirir. (info, dosya yolu) döndürür.

    Kesin dosya adı indirmeden önce belirlenir: aynı adda dosya varsa '(2)' eklenir. yt-dlp'nin
    'zaten indirilmiş' diye sessizce atlaması (seri bölümlerinde kopukluk) böylece olmaz."""
    last_error = None
    for url in candidate_urls(job):
        if cancel_event is not None and cancel_event.is_set():
            raise JobError("İptal edildi.")
        opts, cleanup = build_ydl_opts(job, folder, hook, url=url)
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = first_entry(ydl.extract_info(url, download=False))
                if info is None:
                    raise JobError("Bu adreste video bulunamadı.")
                stem = unique_local_stem(folder, pick_stem(job, url, info))
                ydl.params["outtmpl"] = {"default": os.path.join(folder, stem.replace("%", "%%") + ".%(ext)s")}
                info = ydl.process_ie_result(info, download=True) or info
                path = info.get("filepath") or ydl.prepare_filename(info)
                if info.get("requested_downloads"):
                    path = info["requested_downloads"][0].get("filepath") or path
            return info, path
        except Exception as e:
            last_error = e
        finally:
            cleanup()
    raise JobError(_friendly(last_error))


def first_entry(info):
    """Çoklu videolu sayfalarda (playlist) ilk videonun bilgisini döndürür."""
    while info and info.get("_type") in ("playlist", "multi_video"):
        entries = [e for e in (info.get("entries") or []) if e]
        info = entries[0] if entries else None
    return info


def _friendly(error) -> str:
    text = str(error or "Bilinmeyen hata")
    text = re.sub(r"\x1b\[[0-9;]*m", "", text).replace("ERROR: ", "")
    low = text.lower()
    if "drm" in low:
        return "Bu video DRM ile korunuyor, indirilemez."
    if "403" in low or "forbidden" in low:
        return "Site erişimi reddetti (403). Sayfayı yenileyip videoyu oynatın ve tekrar deneyin."
    if "unsupported url" in low:
        return "Bu adreste indirilebilir video bulunamadı."
    if "sign in" in low or "login" in low:
        return "Bu video giriş gerektiriyor. Tarayıcıda oturum açıkken eklentiden gönderin."
    if "getaddrinfo" in low or "unable to download webpage" in low or "timed out" in low \
            or "connection" in low and ("refused" in low or "reset" in low):
        return "Siteye ulaşılamadı. İnternet bağlantını ve adresi kontrol edip yeniden dene."
    if "404" in low or "not found" in low:
        return "Video bulunamadı (404). Bağlantının süresi dolmuş olabilir; sayfayı yenileyip yeniden gönder."
    if "private" in low or "members-only" in low or "members only" in low:
        return "Bu video gizli ya da yalnız üyelere açık."
    if "geo" in low and "restrict" in low or "not available in your country" in low:
        return "Bu video bulunduğun ülkede açık değil."
    text = re.sub(r"^\[[^\]]+\]\s*[^:]{0,60}:\s*", "", text)  # "[generic] ders-5: " önekini at
    return text[:400]


# --- Google Drive (rclone) -------------------------------------------------

def safe_name(title: str, ext: str) -> str:
    name = re.sub(r'[\\/:*?"<>|\x00-\x1f]', "_", title or "video").strip(" .")
    name = name[:180] or "video"
    return f"{name}.{ext}" if ext else name


def drive_file_id(url: str) -> str | None:
    try:
        parsed = urlparse(url)
    except ValueError:
        return None
    if not parsed.netloc.endswith(("drive.google.com", "docs.google.com")):
        return None
    m = re.search(r"/d/([A-Za-z0-9_-]{10,})", parsed.path)
    if m:
        return m.group(1)
    ids = parse_qs(parsed.query).get("id")
    return ids[0] if ids else None


def rclone_path() -> str | None:
    found = shutil.which("rclone")
    if found:
        return found
    local = os.environ.get("LOCALAPPDATA", "")
    for candidate in (
        os.path.join(local, "Microsoft", "WinGet", "Links", "rclone.exe"),
        os.path.join(os.path.dirname(sys.executable), "rclone.exe"),
    ):
        if os.path.isfile(candidate):
            return candidate
    return None


def _run(args, timeout=60):
    return subprocess.run(
        args, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=timeout, creationflags=CREATE_NO_WINDOW,
    )


def require_rclone() -> str:
    path = rclone_path()
    if not path:
        raise JobError(
            "Drive'a kaydetmek için rclone gerekli. PowerShell'de "
            "'winget install Rclone.Rclone' komutuyla kurup uygulamayı yeniden açın."
        )
    return path


def remote_ready(remote: str) -> bool:
    path = rclone_path()
    if not path:
        return False
    try:
        out = _run([path, "listremotes"], timeout=15).stdout
    except (OSError, subprocess.TimeoutExpired):
        return False
    return f"{remote}:" in out.split()


def connect_drive(remote: str, client_id: str = "", client_secret: str = "") -> None:
    """Tarayıcıda Google girişi açar ve rclone remote'unu oluşturur (bloklar).

    Kendi Google istemci kimliği verilirse onu kullanır; rclone'un ortak kimliği herkesle
    paylaşılan dakikalık kotaya takılıyor ve 2026'da emekliye ayrılıyor."""
    path = require_rclone()
    args = [path, "config", "create", remote, "drive", "scope=drive"]
    if client_id:
        args += [f"client_id={client_id}", f"client_secret={client_secret}"]
    result = _run(args, timeout=600)
    if result.returncode != 0 or not remote_ready(remote):
        raise JobError("Drive bağlantısı kurulamadı: " + drive_error(result.stderr or result.stdout))


QUOTA_HINT = (
    "Google Drive kota sınırına takıldı. rclone'un herkesle paylaşılan ortak istemci kimliği "
    "kullanılıyor; kendi ücretsiz Google istemci kimliğinizi tanımlayınca bu hata kalkar "
    "(README › Google Drive)."
)


def drive_error(text: str) -> str:
    """rclone çıktısından kullanıcıya gösterilecek kısa Türkçe açıklama üretir."""
    text = text or ""
    low = text.lower()
    if "ratelimitexceeded" in low or "rate_limit_exceeded" in low or "quota exceeded" in low \
            or "userratelimitexceeded" in low:
        return QUOTA_HINT
    if "storagequotaexceeded" in low:
        return "Google Drive depolama alanınız dolu."
    if "invalid_grant" in low or "token expired" in low or "unauthorized" in low:
        return "Drive oturumu düşmüş. \"Drive'a bağlan\" ile yeniden giriş yapın."
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    errors = [line for line in lines if "ERROR" in line] or lines
    return (errors[-1] if errors else "Bilinmeyen hata")[-300:]


def copy_drive_file(remote: str, file_id: str, folder: str) -> str:
    path = require_rclone()
    result = _run([path, "backend", "copyid", f"{remote}:", file_id, f"{folder}/"], timeout=600)
    if result.returncode != 0:
        raise JobError("Drive dosyası kopyalanamadı: " + drive_error(result.stderr))
    return f"{remote}:{folder}/"


def ytdlp_command() -> list:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--ytdlp-worker"]
    # Geliştirme modunda da aynı giriş noktası: güncellenmiş yt-dlp paketi burada da kullanılır.
    return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "gdrive_gui.py"),
            "--ytdlp-worker"]


_PCT = re.compile(r"\[download\]\s+([\d.]+)%")
_RATE = re.compile(r"at\s+~?\s*([\d.]+)\s*([KMG]?i?B)/s")
_ETA = re.compile(r"ETA\s+(\d+:\d+(?::\d+)?)")
_UNITS = {"B": 1, "KiB": 1024, "MiB": 1024 ** 2, "GiB": 1024 ** 3, "KB": 1000, "MB": 1000 ** 2, "GB": 1000 ** 3}


def parse_rate(line: str):
    """yt-dlp ilerleme satırından (bayt/sn | None, kalan süre metni | None)."""
    speed = eta = None
    m = _RATE.search(line)
    if m:
        speed = float(m.group(1)) * _UNITS.get(m.group(2), 1)
    m = _ETA.search(line)
    if m:
        eta = m.group(1).lstrip("0:") or "0:00"
        if ":" not in eta:
            eta = "0:" + eta.zfill(2)
    return speed, eta
_FF_TIME = re.compile(r"time=(\d+):(\d+):([\d.]+)")
_FF_SIZE = re.compile(r"size=\s*(\d+)\s*([kKmMgG]i?B)")


def parse_progress(line: str, duration: float | None):
    """Bir stderr satırından (oran|None, açıklama|None) çıkarır."""
    m = _PCT.search(line)
    if m:
        return min(float(m.group(1)) / 100, 1.0), None
    m = _FF_TIME.search(line)
    if m:
        seconds = int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))
        size = _FF_SIZE.search(line)
        note = f"{size.group(1)} {size.group(2)} aktarıldı" if size else None
        if duration:
            return min(seconds / duration, 1.0), note
        return None, note
    return None, None


# Uygulama kapanırken öldürülebilsin diye çalışan alt süreçler.
_ACTIVE = set()
_ACTIVE_LOCK = threading.Lock()


def _track(proc):
    with _ACTIVE_LOCK:
        _ACTIVE.add(proc)
    return proc


def kill_tree(proc) -> None:
    """Süreci alt süreçleriyle (onefile exe'nin Python çocuğu, ffmpeg) birlikte öldürür."""
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                           timeout=10, creationflags=CREATE_NO_WINDOW)
        except (OSError, subprocess.TimeoutExpired):
            pass
    if proc.poll() is None:
        try:
            proc.kill()
        except OSError:
            pass


def kill_all_active() -> None:
    with _ACTIVE_LOCK:
        procs = list(_ACTIVE)
    for proc in procs:
        kill_tree(proc)


WORKDIR_PREFIX = "vi_parca_"


def cleanup_stale_cookie_files() -> None:
    """Önceki oturumdan (çökme/zorla kapatma) kalmış geçici çerez dosyalarını ve parça klasörlerini siler."""
    tmp = tempfile.gettempdir()
    try:
        names = os.listdir(tmp)
    except OSError:
        return
    for name in names:
        if name.startswith(WORKDIR_PREFIX):
            path = os.path.join(tmp, name)
            try:
                if time.time() - os.path.getmtime(path) > 3600:  # süren bir işin klasörüne dokunma
                    shutil.rmtree(path, ignore_errors=True)
            except OSError:
                pass
        if name.startswith("vi_cookies_") and name.endswith(".txt"):
            try:
                os.remove(os.path.join(tmp, name))
            except OSError:
                pass


def unique_drive_name(rclone: str, remote: str, folder: str, name: str) -> str:
    """Drive'da aynı adda dosya varsa 'Ad (2).ext' biçiminde boş bir ad seçer (üzerine yazma yok)."""
    try:
        listing = _run([rclone, "lsf", "--files-only", f"{remote}:{folder}"], timeout=60)
        existing = set(listing.stdout.splitlines()) if listing.returncode == 0 else set()
    except (OSError, subprocess.TimeoutExpired):
        existing = set()
    if name not in existing:
        return name
    stem, dot, ext = name.rpartition(".")
    if not dot:
        stem, ext = name, ""
    for i in range(2, 1000):
        candidate = f"{stem} ({i}).{ext}" if ext else f"{stem} ({i})"
        if candidate not in existing:
            return candidate
    return f"{stem} ({os.getpid()}).{ext}"


def _read_chunk(stream):
    """Ne geldiyse onu döndürür (en çok 8 KB); satır sonunu ya da tamponun dolmasını beklemez."""
    if hasattr(stream, "read1"):
        return stream.read1(8192)
    return os.read(stream.fileno(), 8192)


def _drain(stream, sink, keep=40):
    """Boruyu sonuna kadar okur; alt süreç tampon dolunca bloklanmasın.

    Satırlar hem \n hem \r ile ayrılır: ffmpeg ilerlemeyi yalnız \r ile, aynı satırın üstüne
    yazar. readline() yalnız \n beklediği için uzun videolarda iş bitene kadar hiçbir ilerleme
    görünmüyordu. sink bir liste ise son satırları tutar, kuyruk ise her satırı iletir."""
    def emit(line):
        if not line.strip():
            return
        if isinstance(sink, list):
            sink.append(line)
            del sink[:-keep]
        else:
            sink.put(line)

    buffer = b""
    try:
        while True:
            chunk = _read_chunk(stream)
            if not chunk:
                break
            buffer += chunk
            parts = re.split(rb"[\r\n]", buffer)
            buffer = parts.pop()
            for line in parts:
                emit(line)
    except (OSError, ValueError):
        pass
    emit(buffer)


class RateMeter:
    """ffmpeg satırındaki "size=" değerinin zamanla artışından hız (bayt/sn) çıkarır."""

    def __init__(self, window: float = 4.0):
        self.window = window
        self.samples = []

    def feed(self, line: str, now: float | None = None):
        m = _FF_SIZE.search(line)
        if not m:
            return None
        unit = m.group(2).replace("i", "").upper()
        factor = {"KB": 1024, "MB": 1024 ** 2, "GB": 1024 ** 3}.get(unit, 1)
        size = int(m.group(1)) * factor
        now = time.time() if now is None else now
        self.samples.append((now, size))
        self.samples = [x for x in self.samples if now - x[0] <= self.window]
        first = self.samples[0]
        if now - first[0] <= 0 or size <= first[1]:
            return None
        return (size - first[1]) / (now - first[0])


def _eta_text(seconds: float) -> str:
    seconds = int(max(seconds, 0))
    if seconds >= 3600:
        return f"{seconds // 3600}:{seconds % 3600 // 60:02d}:{seconds % 60:02d}"
    return f"{seconds // 60}:{seconds % 60:02d}"


def stream_to_drive(job: Job, remote: str, folder: str, on_progress=None, cancel_event=None) -> str:
    """Videoyu diske yazmadan yt-dlp → rclone rcat ile Drive'a akıtır. Drive yolunu döndürür.

    Önce geçici bir ada yüklenir, başarıda kalıcı ada taşınır; hata ya da iptalde yalnız bu işin
    geçici dosyası silinir. Drive'daki mevcut dosyalara dokunulmaz."""
    rclone = require_rclone()
    cancel_event = cancel_event or threading.Event()

    def cancelled():
        if cancel_event.is_set():
            raise JobError("İptal edildi.")

    file_id = drive_file_id(job.display_url)
    if file_id:
        if on_progress:
            on_progress(None, "Drive içinde kopyalanıyor...")
        try:
            return copy_drive_file(remote, file_id, folder)
        except JobError:
            pass  # eski paylaşım bağlantıları vb.: normal akışla dene

    if on_progress:
        on_progress(None, "Video bilgileri alınıyor", None, None)
    url, info = probe(job)
    cancelled()
    merging = bool(info.get("requested_formats"))
    # HLS tek akış stdout'a ham MPEG-TS olarak gelir. Akış halinde MKV'ye çevirmek bazı ses
    # kanallarında başlık yazılamadan çöktüğü için kayıpsız ve her yerde çalışan .ts olarak kalır.
    if merging:
        ext = "mkv"
    elif str(info.get("protocol") or "").startswith("m3u8"):
        ext = "ts"
    else:
        ext = info.get("ext") or "mp4"
    name = safe_name(pick_stem(job, url, info), ext)
    temp_dest = f"{remote}:{folder}/.vi-{os.getpid()}-{threading.get_ident()}.part"
    duration = info.get("duration")

    cookie_file = write_cookie_file(job.cookies)
    args = ytdlp_command() + [
        "-f", job.format_spec or AUTO_FORMAT,
        "-o", "-", "--no-part", "--newline", "--no-playlist", "-I", "1", "--no-warnings",
        "--user-agent", job.user_agent or DEFAULT_UA,
    ]
    if referer_for(job, url):
        args += ["--referer", referer_for(job, url)]
    runtime = js_runtime()
    if runtime:
        args += ["--js-runtimes", f"{runtime[0]}:{runtime[1]}"]
    if cookie_file:
        args += ["--cookies", cookie_file]
    if merging:
        args += ["--merge-output-format", "mkv"]
    args += ["--", url]

    producer = consumer = None
    uploaded = False
    # yt-dlp stdout'a yazarken HLS parçalarını çalışma klasöründe biriktirir. Uygulamayı tarayıcı
    # açtığında bu klasör yazılamayan System32'dir; ayrıca aynı ad (--Frag1) işler arasında çakışır.
    workdir = tempfile.mkdtemp(prefix=WORKDIR_PREFIX)
    try:
        started = time.time()
        producer = _track(subprocess.Popen(
            args, stdout=subprocess.PIPE, stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW, cwd=workdir,
        ))
        consumer = _track(subprocess.Popen(
            # 32 MB parça: istek sayısı ve dakikalık kota tüketimi 8 MB'a göre dörtte bire iner.
            [rclone, "rcat", "--stats", "0", "--drive-chunk-size", "32M", "--low-level-retries", "20",
             temp_dest], stdin=producer.stdout,
            stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, creationflags=CREATE_NO_WINDOW,
        ))
        producer.stdout.close()  # rclone kapanırsa yt-dlp kırık boru alsın

        rclone_err = []
        threading.Thread(target=_drain, args=(consumer.stderr, rclone_err), daemon=True).start()
        lines = queue.Queue()
        reader = threading.Thread(target=_drain, args=(producer.stderr, lines), daemon=True)
        reader.start()

        tail = []
        meter = RateMeter()
        if on_progress:
            on_progress(None, "İndirme başladı", None, None)
        while True:
            # iptal, yeni satır gelmese de (ağ durduğunda) çeyrek saniyede fark edilir
            if cancel_event.wait(0.25):
                raise JobError("İptal edildi.")
            done = producer.poll() is not None and not reader.is_alive()
            fresh = []
            while not lines.empty():
                fresh.append(lines.get_nowait())
            for raw in fresh:
                for part in raw.decode("utf-8", "replace").replace("\r", "\n").split("\n"):
                    if not part.strip():
                        continue
                    tail = (tail + [part])[-8:]
                    ratio, note = parse_progress(part, duration)
                    speed, eta = parse_rate(part)
                    if speed is None:
                        speed = meter.feed(part)
                        if speed and ratio is not None and duration and ratio > 0:
                            # kalan süre: aktarılan oran ve geçen süreden tahmin
                            elapsed = time.time() - started
                            eta = eta or _eta_text(elapsed * (1 - ratio) / ratio)
                    if on_progress and (ratio is not None or note or speed):
                        on_progress(ratio, note, speed, eta)
            if done:
                break

        producer_rc = producer.returncode
        while consumer.poll() is None:
            if cancel_event.wait(0.25):
                raise JobError("İptal edildi.")
        if producer_rc != 0:
            raise JobError(_friendly("\n".join(t for t in tail if "ERROR" in t) or "\n".join(tail)))
        if consumer.returncode != 0:
            err = b"".join(rclone_err).decode("utf-8", "replace")
            raise JobError("Drive'a yükleme başarısız: " + drive_error(err))

        final = unique_drive_name(rclone, remote, folder, name)
        moved = _run([rclone, "moveto", temp_dest, f"{remote}:{folder}/{final}"], timeout=300)
        if moved.returncode != 0:
            raise JobError("Drive'da dosya adlandırılamadı: " + drive_error(moved.stderr))
        uploaded = True
        return f"{remote}:{folder}/{final}"
    except JobError:
        raise
    except Exception as e:
        raise JobError(_friendly(e))
    finally:
        for proc in (producer, consumer):
            kill_tree(proc)
            with _ACTIVE_LOCK:
                _ACTIVE.discard(proc)
        shutil.rmtree(workdir, ignore_errors=True)
        if not uploaded:
            _delete_partial(rclone, temp_dest)
        if cookie_file:
            try:
                os.remove(cookie_file)
            except OSError:
                pass


def _delete_partial(rclone: str, dest: str) -> None:
    try:
        _run([rclone, "deletefile", dest], timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        pass
