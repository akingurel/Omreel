"""Python tarafında üretilen kullanıcı mesajlarının dili.

Mesajlar kodda Türkçe yazılır; arayüze giderken (durum notları, hatalar, seçenek etiketleri)
seçili dil İngilizceyse buradan çevrilir. Böylece jobs.py ve library.py'deki hata metinleri tek
yerde, birbirinden kopmadan çevrilir. Bilinmeyen bir metin olduğu gibi kalır.
"""

import re

LANGS = ("tr", "en")
_lang = "tr"

EXACT = {
    # kuyruk durumları
    "Sırada": "Queued",
    "Başlıyor": "Starting",
    "Video bilgileri alınıyor": "Fetching video info",
    "İndirme başladı": "Download started",
    "İndirildi": "Downloaded",
    "Drive'a kaydedildi": "Saved to Drive",
    "Birleştiriliyor": "Merging",
    "Ses dönüştürülüyor": "Converting audio",
    "Drive'a aktarılıyor": "Uploading to Drive",
    "İptal edildi": "Cancelled",
    "İptal edildi.": "Cancelled.",
    "Taşınmayı bekliyor": "Waiting to move",
    "Drive'a taşınıyor": "Moving to Drive",
    "Drive'a taşındı, bilgisayarda yer açıldı": "Moved to Drive, space freed on your PC",
    "Drive içinde kopyalanıyor...": "Copying within Drive...",
    "Bilgisayardan": "From PC",
    "Bağlantı": "Link",
    "Bilinmeyen": "Unknown",
    "Kaynak": "Source",
    # biçim seçenekleri
    "Ayarlardaki varsayılan": "Default from settings",
    "En iyi kalite": "Best quality",
    "Yalnız ses": "Audio only",
    "+ ses": "+ audio",
    # hatalar ve uyarılar
    "Geçerli bir bağlantı girin.": "Enter a valid link.",
    "Geçerli bir ad yazın.": "Enter a valid name.",
    "Bu video DRM ile korunuyor, indirilemez.": "This video is DRM-protected and can't be downloaded.",
    "Site erişimi reddetti (403). Sayfayı yenileyip videoyu oynatın ve tekrar deneyin.":
        "The site refused access (403). Reload the page, play the video and try again.",
    "Bu adreste indirilebilir video bulunamadı.": "No downloadable video found at this address.",
    "Bu adreste video bulunamadı.": "No video found at this address.",
    "Bu video giriş gerektiriyor. Tarayıcıda oturum açıkken eklentiden gönderin.":
        "This video requires sign-in. Send it from the extension while signed in.",
    "Siteye ulaşılamadı. İnternet bağlantını ve adresi kontrol edip yeniden dene.":
        "Couldn't reach the site. Check your internet connection and the address, then try again.",
    "Video bulunamadı (404). Bağlantının süresi dolmuş olabilir; sayfayı yenileyip yeniden gönder.":
        "Video not found (404). The link may have expired; reload the page and send it again.",
    "Bu video gizli ya da yalnız üyelere açık.": "This video is private or members-only.",
    "Bu video bulunduğun ülkede açık değil.": "This video isn't available in your country.",
    "Bilinmeyen hata": "Unknown error",
    "Google Drive depolama alanınız dolu.": "Your Google Drive storage is full.",
    "Drive oturumu düşmüş. \"Drive'a bağlan\" ile yeniden giriş yapın.":
        "Your Drive session has expired. Sign in again with \"Connect to Drive\".",
    "Drive için rclone gerekli: PowerShell'de winget install Rclone.Rclone":
        "Drive needs rclone: run winget install Rclone.Rclone in PowerShell",
    "Önce Drive'a bağlan (alt çubuktaki Drive bağlantısı).": "Connect to Drive first (Drive link in the status bar).",
    "Dosya bulunamadı; liste yenilendi.": "File not found; the list was refreshed.",
    "Dosya Geri Dönüşüm Kutusu'na taşınamadı (açık olabilir).": "Couldn't move the file to the Recycle Bin (it may be open).",
    "Geri Dönüşüm Kutusu yalnız Windows'ta destekleniyor.": "The Recycle Bin is only supported on Windows.",
    "İptal edildi; dosya bilgisayarda kaldı.": "Cancelled; the file stays on your PC.",
    "Dosya yüklendi ama bilgisayardan silinemedi.": "The file was uploaded but couldn't be removed from your PC.",
    "Akış MKV'ye çevrilemedi (ffmpeg).": "Couldn't convert the stream to MKV (ffmpeg).",
    "Uygulama işi alamadı": "The app couldn't accept the job",
    "Panoda bir bağlantı yok.": "There's no link on the clipboard.",
    # bildirim alanı
    "Omreel'i aç": "Open Omreel",
    "Çık": "Quit",
    "Süren indirmeler iptal olur. Omreel kapatılsın mı?": "Downloads in progress will be cancelled. Quit Omreel?",
    "İndirme arka planda sürüyor": "Still downloading in the background",
    "Bitince bildirim gelir. Pencereyi açmak için simgeye tıkla.":
        "You'll get a notification when it's done. Click the icon to open the window.",
    "İndirme bitti": "Download finished",
    "İndirme tamamlanamadı": "Download failed",
}

# Ön ek + dinamik ayrıntı biçimindeki mesajlar: "Ön ek: ayrıntı"
PREFIXES = [
    ("Beklenmedik hata: ", "Unexpected error: "),
    ("Drive'a yükleme başarısız: ", "Upload to Drive failed: "),
    ("Drive'da dosya adlandırılamadı: ", "Couldn't name the file on Drive: "),
    ("Drive dosyası kopyalanamadı: ", "Couldn't copy the Drive file: "),
    ("Drive bağlantısı kurulamadı: ", "Couldn't connect to Drive: "),
    ("Drive'a taşınamadı: ", "Couldn't move to Drive: "),
    ("Ad değiştirilemedi: ", "Couldn't rename: "),
    ("Drive'a kaydetmek için rclone gerekli.", "Saving to Drive needs rclone."),
]

PATTERNS = [
    (re.compile(r"^(\d+) indirme sürüyor$"), r"\1 in progress"),
    (re.compile(r"^(\S+ \S+) aktarıldı$"), r"\1 transferred"),
    (re.compile(r"^(\d+(?:[.,]\d+)?)p'ye kadar$"), r"Up to \1p"),
    (re.compile(r"^Yalnız ses, (\w+)$"), r"Audio only, \1"),
    (re.compile(r"^Ayarlardaki varsayılan \((.*)\)$"), r"Default from settings (\1)"),
]

QUOTA_TR = "Google Drive kota sınırına takıldı."


def set_language(lang: str) -> None:
    global _lang
    _lang = lang if lang in LANGS else "tr"


def language() -> str:
    return _lang


def tr_text(text):
    """Türkçe mesajı seçili dile çevirir; Türkçe seçiliyse ya da metin bilinmiyorsa aynen döner."""
    if _lang == "tr" or not isinstance(text, str) or not text:
        return text
    if text in EXACT:
        return EXACT[text]
    if text.startswith(QUOTA_TR):
        return ("Hit the Google Drive quota limit. rclone is using its shared client ID; setting up "
                "your own free Google client ID fixes this (README › Google Drive).")
    for tr_prefix, en_prefix in PREFIXES:
        if text.startswith(tr_prefix):
            rest = text[len(tr_prefix):]
            return en_prefix + tr_text(rest) if rest in EXACT or rest.startswith(QUOTA_TR) else en_prefix + rest
    for pattern, repl in PATTERNS:
        if pattern.match(text):
            return pattern.sub(repl, text)
    return text
