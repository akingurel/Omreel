<p align="center">
  <img src="assets/logo-512.png" width="104" alt="Omreel logosu: delikli film şeridi bir O çizip aşağı akıyor, ucu ok">
</p>

<h1 align="center">Omreel</h1>

<p align="center">
  Tarayıcıda oynayan videoyu tek tıkla bilgisayarına ya da diske hiç yazmadan Google Drive'ına al.
</p>

<p align="center">
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/s%C3%BCr%C3%BCm-0.7.1-F28C38?style=flat-square" alt="Sürüm 0.7.1"></a>
  <img src="https://img.shields.io/badge/Windows-10%20%7C%2011-0E1216?style=flat-square&logo=windows11&logoColor=white" alt="Windows 10 ve 11">
  <img src="https://img.shields.io/badge/Python-3.12%2B-0E1216?style=flat-square&logo=python&logoColor=white" alt="Python 3.12 ve üstü">
  <img src="https://img.shields.io/badge/yt--dlp-kendini%20g%C3%BCnceller-0E1216?style=flat-square" alt="yt-dlp kendini günceller">
  <img src="https://img.shields.io/badge/lisans-MIT-F28C38?style=flat-square" alt="MIT lisansı">
</p>

<p align="center">
  <b>Türkçe</b> · <a href="README.en.md">English</a>
</p>

<p align="center">
  <img src="docs/screenshots/01-indirme.png" alt="İndirme ekranı: Spring filmi iniyor, pencere filmin renklerine bürünmüş" width="900">
</p>

Omreel, bir Chrome/Edge eklentisi ile bir Windows uygulamasından oluşur. Eklenti, gezdiğin sayfadaki videoyu ağ trafiğinden yakalar ve videonun üstüne bir **İndir** düğmesi koyar. Düğmeye basınca iş uygulamaya geçer; uygulama videoyu sıraya alır, seçtiğin kalitede indirir ve istersen bilgisayarına uğratmadan doğrudan Google Drive'ına yükler.

Arka planda [yt-dlp](https://github.com/yt-dlp/yt-dlp) çalışır. Yani YouTube, X, Instagram ve Vimeo'dan yüzlerce siteye kadar geniş bir destekle gelir. yt-dlp'nin tanımadığı sitelerde de eklentinin yakaladığı akış (HLS, DASH ya da doğrudan dosya) kullanılır.

## Öne çıkanlar

**Her sitede yakalama.** Videonun üstüne gelince İndir düğmesi belirir. Sayfaya gömülü oynatıcılar da dahildir. Korumalı sunucular için gereken referer ve çerezler uygulamaya iletilir, bu yüzden "403 Forbidden" hatası çıkmaz.

**İndirmeden önce adını koy.** İndir'e basınca küçük bir ad penceresi açılır. Kurs ve dizi sitelerinde sayfa başlığı değişmiyorsa son verdiğin adın numarası kendiliğinden artırılır: "Bölüm 09" yazdıysan bir sonraki "Bölüm 10" diye gelir. Aynı adda bir dosya varsa yenisi "(2)" ekiyle kaydedilir; hiçbir bölüm sessizce atlanmaz.

**Diske yazmadan Drive'a.** Hedefi Drive seçersen video, `yt-dlp → rclone` akışıyla parça parça doğrudan Drive'a yüklenir; bilgisayarında geçici dosya bile oluşmaz. Kaynak zaten bir Drive bağlantısıysa dosya Drive'ın içinde kopyalanır, hiç veri inmez. Varsayılan hedef alt çubuktan tek tıkla değişir. İstersen tarayıcıdaki ad penceresinden yalnız o indirme için de seçebilirsin.

**Kalite senin elinde.** Ayarlar'dan varsayılan biçimi seçersin: en yüksek çözünürlük (4K'dan 360p'ye), MP4 ya da MKV, istersen yalnız ses (MP3 / M4A). Varsayılan 1080p MP4'tür; her oynatıcıda açılır ve uzun videolarda hızlı iner. Tek bir video için farklı kalite istersen önizlemedeki listeden seçmen yeter.

**Türkçe ve İngilizce.** Arayüz, hata mesajları ve tarayıcı eklentisi Ayarlar'da seçtiğin dilde görünür.

**Dosyalar ekranı.** İndirdiklerin kapaklarıyla listelenir; numaralı bölümler tek bir seri altında toplanır. Oynatma, yeniden adlandırma ve Geri Dönüşüm Kutusu'na atma buradan yapılır. "Drive'a taşı" ile yükleme bitince dosya bilgisayardan silinir ve diskte yer açılır.

**Kendini güncel tutar.** Siteler sık değiştiği için uygulama günde bir kez yt-dlp'nin resmi sürümünü kontrol eder. Yeni sürümü SHA-256 ile doğrular, çalıştığını dener ve bir sonraki açılışta kullanır.

<table>
  <tr>
    <td width="68%"><img src="docs/screenshots/02-dosyalar.png" alt="Dosyalar ekranı: seri halinde gruplanmış bölümler ve tekil filmler"></td>
    <td width="32%"><img src="docs/screenshots/04-eklenti.png" alt="Tarayıcıda videonun üstünde açılan ad penceresi; seri numarası artırılmış, hedef olarak Drive seçili"></td>
  </tr>
  <tr>
    <td align="center"><sub>Dosyalar: seriler, kapaklar ve Drive'a taşıma</sub></td>
    <td align="center"><sub>Tarayıcıda ad penceresi ve hedef seçimi</sub></td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/05-ayarlar.png" alt="Ayarlar ekranı: dil, indirme klasörü, varsayılan hedef, en yüksek çözünürlük ve biçim, Drive klasörü, yt-dlp güncellemesi" width="900">
  <br><sub>Ayarlar: dil, varsayılan kalite ve biçim, klasörler ve güncellemeler</sub>
</p>

## Nasıl çalışır

```mermaid
flowchart LR
    A["Chrome / Edge eklentisi<br/>videoyu yakalar"] -- "adres, referer, çerez<br/>127.0.0.1:47613" --> B["Omreel<br/>kuyruk ve arayüz"]
    B --> C["yt-dlp"]
    C -- "bilgisayar" --> D["İndirme klasörü"]
    C -- "akış, diske yazmadan" --> E["rclone"] --> F["Google Drive"]
```

Eklenti ile uygulama yalnız bilgisayarın içinde, `127.0.0.1` üzerinden konuşur. Bu adrese yalnız tarayıcı eklentileri ve uygulamanın kendisi iş gönderebilir; açtığın web sayfaları gönderemez.

## Kurulum

### Gerekenler

| | Ne için | Nasıl |
|---|---|---|
| Windows 10 / 11 | Arayüz, Windows'un WebView2 bileşeniyle çizilir | Kurulu gelir |
| Python 3.12+ | Uygulamayı paketlemek için | [python.org](https://www.python.org/downloads/) |
| FFmpeg | Yüksek çözünürlükte görüntü ile sesi birleştirmek, kapak üretmek | `winget install Gyan.FFmpeg` |
| Node.js *(önerilir)* | YouTube'un bütün formatları için | `winget install OpenJS.NodeJS` |
| rclone *(isteğe bağlı)* | Google Drive | `winget install Rclone.Rclone` |

### 1. Uygulama

```powershell
git clone https://github.com/akingurel/Omreel.git
cd Omreel
pip install pywebview pillow yt-dlp pyinstaller
powershell -ExecutionPolicy Bypass -File install.ps1 -Build
```

Son komut uygulamayı paketler ve `%LOCALAPPDATA%\Programs\Omreel` klasörüne kurar. Başlat menüsüne ve masaüstüne kısayol ekler, eklentinin uygulamayı açabilmesi için `videoindirici://` protokolünü kaydeder. Güncellemek için aynı komutu yeniden çalıştırman yeterli.

### 2. Tarayıcı eklentisi

1. Chrome'da `chrome://extensions`, Edge'de `edge://extensions` adresini aç.
2. **Geliştirici modu**nu aç.
3. **Paketlenmemiş öğe yükle** ile `browser_extension` klasörünü seç.

Uygulama kapalıyken ilk indirmede tarayıcı "Omreel açılsın mı?" diye sorar. "Her zaman izin ver"i işaretlersen bir daha sormaz.

### 3. Google Drive *(isteğe bağlı)*

rclone'u kur, uygulamanın alt çubuğundaki **Drive'a bağlan** bağlantısına tıkla ve tarayıcıda açılan Google girişini tamamla. Videolar Drive'ında `Omreel` klasörüne gider.

<details>
<summary><b>Kendi Google istemci kimliğini tanımla (önerilir)</b></summary>

<br>

rclone varsayılan olarak herkesle paylaşılan bir Google istemci kimliği kullanır. Bu kimliğin dakikalık kotası sık dolar (`RATE_LIMIT_EXCEEDED`) ve 2026 içinde emekliye ayrılıyor. Kendi kimliğin ücretsizdir, bir kez tanımlaman yeter:

1. [Google Cloud Console](https://console.cloud.google.com/)'da yeni bir proje aç. Faturalandırma gerekmez.
2. **APIs & Services › Library** bölümünde **Google Drive API**'yi etkinleştir.
3. **Google Auth Platform › Branding** bölümüne uygulama adını ve e-postanı yaz. **Audience** bölümünde türü **External** seç ve **Publish app** ile yayına al. Test modunda kalırsa oturum 7 günde bir düşer.
4. **Clients › Create client › Desktop app** ile bir istemci oluştur, Client ID ve Client secret değerlerini kopyala.
5. Aşağıdaki komutta yer tutucuları kendi değerlerinle değiştirip çalıştır:

```powershell
rclone config update gdrive client_id="CLIENT_ID" client_secret="CLIENT_SECRET"
```

Google "bu uygulama doğrulanmadı" uyarısı gösterirse **Gelişmiş**'e tıklayıp devam et; uygulama senin kendi projen.

</details>

## Kullanım ipuçları

| Nerede | Ne yapar |
|---|---|
| Videonun üstündeki **İndir** | Ad penceresini açar. **Enter** indirmeyi hemen başlatır, **Esc** kapatır. |
| **Shift** + İndir | Sormadan gönderir. Seri numarası önerisi varsa o adla kaydeder. |
| Eklenti simgesi | Sayfada yakalanan bütün akışları listeler; istediğini seçip indirebilirsin. |
| Uygulama penceresi | Bağlantıyı sürükle-bırak ya da **Ctrl + V** ile yapıştır. Panoda bir video bağlantısı varsa uygulama onu eklemeyi önerir. |
| Pencereyi kapatma | İndirme sürüyorsa uygulama bildirim alanında devam eder, bitince haber verip kapanır. Simgeye tıklarsan pencere geri gelir; tamamen kapatmak için sağ tıklayıp **Çık** de. |
| Alt çubuk | Varsayılan hedef (Bilgisayar / Drive), indirme klasörü ve "eklentiden geleni hemen indir" ayarı. |
| Ayarlar | Dil, varsayılan kalite ve biçim, indirme klasörü, Drive klasörü ve yt-dlp güncellemesi. |
| Dosyalar | Satıra çift tıklarsan oynatır. Sil önce onay ister; dosya kalıcı olarak silinmez, Geri Dönüşüm Kutusu'na gider. |

## Gizlilik

- Uygulamada analiz ya da izleme kodu yoktur. Uygulama yalnız indirdiğin siteye, yt-dlp güncellemesini kontrol etmek için GitHub'a ve Drive kullanıyorsan Google'a bağlanır.
- Sitelerin çerezleri yalnız indirme süresince geçici bir dosyada tutulur; iş bitince silinir. Geçmişe, günlük dosyalarına ya da komut satırına yazılmaz.
- Google Drive erişimi, bilgisayarındaki rclone ayarında durur. Uygulama Drive şifrene ya da oturum anahtarına dokunmaz.

## Sınırlar

- DRM ile korunan platformlardan (Netflix, Disney+, Exxen, BluTV vb.) indirme yapılamaz.
- Bazı siteler, oturum açmadan izlenemeyen videoları indirmeye izin vermez. Bu durumda tarayıcıda oturum açıkken eklentiden gönder; gerekli çerezler uygulamaya iletilir.
- Drive'a yüklemede veri yine bilgisayarının internet bağlantısından geçer. Tasarruf edilen şey disk alanıdır, bant genişliği değil.

## Geliştirme

```powershell
python gdrive_gui.py                    # uygulamayı geliştirme modunda aç
python -m unittest discover tests       # testleri çalıştır
```

| Dosya | Görevi |
|---|---|
| `gdrive_gui.py` | Pencere, kuyruk ve arayüzle konuşan çekirdek |
| `ui/` | Arayüz (HTML, CSS, JavaScript) |
| `jobs.py` | Adres seçimi, yt-dlp seçenekleri, çerezler, Drive akışı |
| `library.py` | Dosyalar ekranı: tarama, seri gruplama, taşıma |
| `bridge.py` | Eklentiyle uygulama arasındaki yerel köprü |
| `tray.py` | Pencere kapalıyken bildirim alanı simgesi |
| `media_meta.py` | Kapak görseli ve videodan alınan vurgu rengi |
| `ytdlp_loader.py`, `ytdlp_update.py` | yt-dlp'nin kendini güncellemesi |
| `browser_extension/` | Chrome/Edge eklentisi |
| `install.ps1` | Paketleme ve sabit kurulum |
| `version.py` | Sürüm numarasının tek kaynağı |

### Yeni sürüm çıkarmak

Sürümler [Anlamsal Sürümleme](https://semver.org/lang/tr/) ile numaralanır: hata düzeltmesinde son sayı (0.5.2 → 0.5.3), yeni özellikte ortadaki sayı (0.5.2 → 0.6.0) artar.

1. `version.py` içindeki `__version__` değerini ve `browser_extension/manifest.json` içindeki `version` alanını yeni numaraya getir.
2. `CHANGELOG.md`'de "Yayımlanmadı" başlığının altındakileri yeni sürümün bölümüne taşı.
3. Testleri çalıştır (sürüm numaralarının tutarlılığı da denetlenir), commit et ve `v0.5.3` gibi bir etiket ekle.

Bütün değişiklikler [CHANGELOG.md](CHANGELOG.md) dosyasında.

## Teşekkürler

Bu proje [yt-dlp](https://github.com/yt-dlp/yt-dlp), [rclone](https://rclone.org), [pywebview](https://pywebview.flowrl.com) ve [FFmpeg](https://ffmpeg.org) üzerine kurulu. Ekran görüntülerindeki kapaklar Blender Studio'nun açık filmlerine aittir ([CC BY](https://studio.blender.org/films/)).

## Lisans

[MIT](LICENSE)
