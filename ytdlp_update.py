"""yt-dlp'yi resmi GitHub sürümlerinden günceller (günde en fazla bir kez).

Siteler sık değiştiği için exe'ye gömülü yt-dlp birkaç haftada eskir. Yeni sürüm indirilir,
SHA-256 ile doğrulanır, ayrı bir süreçte gerçekten açılabildiği denenir ve ancak o zaman
etkin paket olarak işaretlenir. Yeni sürüm bir sonraki açılışta devreye girer.

Her sürüm kendi dosyasına yazılır (yt-dlp-<sürüm>.zip). Çalışan uygulamanın yüklediği paketin
üzerine yazmak, zip içinden sonradan yüklenen modülleri "bad local file header" hatasıyla
bozar; eski dosyalar yalnız hiçbir süreç kullanmıyorken, sonraki açılışta silinir.
"""

import hashlib
import json
import os
import subprocess
import sys
import tempfile
import time
import urllib.request

import ytdlp_loader

API_LATEST = "https://api.github.com/repos/yt-dlp/yt-dlp/releases/latest"
ASSET = "yt-dlp"  # saf Python zipapp: içe aktarılabilir
CHECK_INTERVAL = 24 * 3600
USER_AGENT = "Omreel-updater"
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0


class UpdateError(Exception):
    pass


def version_key(version: str):
    """'2026.12.06' ya da '2026.12.06.1' sürümlerini karşılaştırılabilir hale getirir."""
    parts = []
    for piece in str(version or "").strip().lstrip("v").split("."):
        try:
            parts.append(int(piece))
        except ValueError:
            parts.append(0)
    return tuple(parts)


def is_newer(candidate: str, current: str) -> bool:
    return version_key(candidate) > version_key(current)


def expected_sha256(sums_text: str, asset: str = ASSET):
    for line in sums_text.splitlines():
        parts = line.split()
        if len(parts) == 2 and parts[1].lstrip("*") == asset:
            return parts[0].lower()
    return None


def state_path():
    return ytdlp_loader.ytdlp_dir() / "state.json"


def load_state() -> dict:
    try:
        return json.loads(state_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state: dict) -> None:
    try:
        state_path().parent.mkdir(parents=True, exist_ok=True)
        state_path().write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError:
        pass


def _get(url: str, timeout=30) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read()


def worker_command() -> list:
    if getattr(sys, "frozen", False):
        return [sys.executable, "--ytdlp-worker"]
    return [sys.executable, os.path.join(os.path.dirname(os.path.abspath(__file__)), "gdrive_gui.py"),
            "--ytdlp-worker"]


def probe_package(path: str) -> str:
    """Paketi ayrı bir süreçte açıp sürümünü döndürür; açılamazsa UpdateError."""
    env = dict(os.environ, **{ytdlp_loader.ENV_OVERRIDE: path})
    try:
        result = subprocess.run(worker_command() + ["--version"], capture_output=True, text=True,
                                timeout=120, env=env, creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired) as e:
        raise UpdateError(f"yeni sürüm denenemedi: {e}")
    version = (result.stdout or "").strip().splitlines()[-1:] or [""]
    if result.returncode != 0 or not version[0]:
        raise UpdateError("yeni sürüm bu uygulamada açılamadı")
    return version[0]


def package_name(version: str) -> str:
    safe = "".join(c for c in version if c.isalnum() or c in ".-_") or "yeni"
    return f"yt-dlp-{safe}.zip"


def cleanup(state: dict | None = None) -> None:
    """Etkin olmayan ve bu süreçte yüklü olmayan eski paketleri siler."""
    folder = ytdlp_loader.ytdlp_dir()
    state = load_state() if state is None else state
    keep = {state.get("active")}
    if ytdlp_loader.LOADED:
        keep.add(os.path.basename(ytdlp_loader.LOADED))
    if not state.get("active"):
        keep.add(ytdlp_loader.LEGACY_NAME)  # eski düzen: yt-dlp.zip hâlâ etkin paket
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        if name.endswith(".zip") and name.startswith("yt-dlp") and name not in keep:
            try:
                os.remove(folder / name)
            except OSError:
                pass  # başka bir süreç kullanıyorsa sonraki açılışta silinir


def check_and_update(current_version: str, force: bool = False) -> str | None:
    """Gerekirse günceller. İndirilen yeni sürümü döndürür, gerek yoksa None."""
    state = load_state()
    cleanup(state)
    now = time.time()
    if not force and now - state.get("last_check", 0) < CHECK_INTERVAL:
        return None
    state["last_check"] = now
    save_state(state)

    release = json.loads(_get(API_LATEST).decode("utf-8"))
    latest = release.get("tag_name", "")
    if not is_newer(latest, current_version) or latest == state.get("rejected"):
        return None

    assets = {a.get("name"): a.get("browser_download_url") for a in release.get("assets", [])}
    if ASSET not in assets or "SHA2-256SUMS" not in assets:
        raise UpdateError("sürüm dosyaları eksik")
    want = expected_sha256(_get(assets["SHA2-256SUMS"]).decode("utf-8"))
    data = _get(assets[ASSET], timeout=120)
    if not want or hashlib.sha256(data).hexdigest() != want:
        raise UpdateError("indirilen dosyanın SHA-256 özeti tutmuyor")

    target_dir = ytdlp_loader.ytdlp_dir()
    target_dir.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix="indiriliyor-", suffix=".tmp", dir=target_dir)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    try:
        probed = probe_package(tmp)
        target = target_dir / package_name(probed)
        loaded = ytdlp_loader.LOADED and os.path.normcase(ytdlp_loader.LOADED) == os.path.normcase(str(target))
        if not loaded:  # bu süreçte yüklü dosyanın üzerine yazma
            os.replace(tmp, target)
    except UpdateError:
        state["rejected"] = latest  # aynı bozuk sürümü her gün indirmeyelim
        save_state(state)
        raise
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)
    state.update({"installed": probed, "installed_at": now, "active": target.name})
    save_state(state)
    return probed
