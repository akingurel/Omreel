"""yt-dlp'nin güncel sürümünü, gömülü sürümden önce yükler.

Bu modül `import yt_dlp` yapan her modülden ÖNCE içe aktarılmalıdır. Uygulama klasöründe
doğrulanmış bir yt-dlp paketi (resmi zipapp) varsa sys.path'in başına eklenir; açılamazsa
sessizce gömülü sürüme dönülür, uygulama hiçbir durumda yt-dlp yüzünden açılmaz hale gelmez.
"""

import json
import os
import sys
from pathlib import Path

ENV_OVERRIDE = "VI_YTDLP_ZIP"  # güncelleyici yeni paketi denerken kullanır


def ytdlp_dir() -> Path:
    base = os.environ.get("APPDATA") or str(Path.home())
    return Path(base) / "VideoIndirici" / "yt-dlp"


LEGACY_NAME = "yt-dlp.zip"
LOADED = None  # bu süreçte gerçekten yüklenen paketin yolu (yüklenmediyse None)


def active_zip() -> Path:
    """Etkin paket. Her sürüm kendi adıyla durur (yt-dlp-2026.12.12.zip); hangisinin etkin
    olduğu state.json'da yazılıdır. Çalışan bir süreç paketini zip içinden tembelce okuduğu için
    yüklenmiş bir dosyanın üzerine asla yazılmaz."""
    folder = ytdlp_dir()
    try:
        name = json.loads((folder / "state.json").read_text(encoding="utf-8")).get("active")
    except (OSError, ValueError, AttributeError):
        name = None
    if isinstance(name, str) and name == os.path.basename(name) and (folder / name).is_file():
        return folder / name
    return folder / LEGACY_NAME


def _purge():
    for name in list(sys.modules):
        if name == "yt_dlp" or name.startswith("yt_dlp."):
            del sys.modules[name]


def activate(zip_path=None) -> str:
    """Paketi yüklemeyi dener. Kullanılan kaynağı döndürür: 'updated' ya da 'bundled'."""
    global LOADED
    path = str(zip_path or os.environ.get(ENV_OVERRIDE) or active_zip())
    if not os.path.isfile(path):
        return "bundled"
    if "yt_dlp" in sys.modules:
        # Çok geç: yt-dlp zaten yüklenmiş. Kullanılan modülleri bellekten silmek onları
        # tutan kodu bozar; bu durumda hiçbir şeye dokunmadan yüklü sürümle devam et.
        return "bundled"
    sys.path.insert(0, path)
    try:
        import yt_dlp  # noqa: F401  (paketin gerçekten açılabildiğini doğrula)
        import yt_dlp.version  # noqa: F401
        if not getattr(yt_dlp, "__file__", "").startswith(path):
            raise ImportError("paket yerine başka bir yt_dlp yüklendi")
        LOADED = os.path.abspath(path)
        return "updated"
    except Exception:
        # Bozuk ya da bu exe'de eksik modül isteyen sürüm: gömülü sürüme dön.
        try:
            sys.path.remove(path)
        except ValueError:
            pass
        _purge()
        return "bundled"


SOURCE = activate()
