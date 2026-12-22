# Değişiklik günlüğü

Omreel'deki önemli değişiklikler bu dosyada tutulur. Biçim [Keep a Changelog](https://keepachangelog.com/tr-TR/1.1.0/), numaralama [Anlamsal Sürümleme](https://semver.org/lang/tr/) kurallarını izler.

## [Yayımlanmadı]

## [0.7.1] - 2026-12-22

### Düzeltilenler
- Uygulamayı eklenti açtığında parçalı (HLS) videoların Drive'a aktarımı "İndirme başladı"da takılıp "Permission denied: '--Frag…'" hatasıyla bitiyordu. Geçici parçalar yazma izni olmayan `System32` klasörüne düşüyordu; artık her iş kendi geçici klasörünü kullanıyor ve bitince siliyor.

## [0.7.0] - 2026-12-20

### Değişenler
- İndirme sürerken pencere kapatılınca Omreel artık bildirim alanında çalışmaya devam ediyor. İş bitince bildirim gösterip kendiliğinden kapanıyor; hata olursa nedeni görülebilsin diye açık kalıyor. Simgeye tıklamak pencereyi geri getirir.

### Düzeltilenler
- Eklenti kapalı uygulamayı açamıyordu: `videoindirici://` kaydı silinmiş eski bir exe'yi gösterebiliyordu. Uygulama bu kaydı artık her açılışta denetleyip onarıyor; hazır `Omreel.exe` indirenlerde de ayrı kurulum gerekmiyor.

## [0.6.2] - 2026-12-15

### Düzeltilenler
- Uygulama açıkken yt-dlp kendini güncellediğinde indirmeler "bad local file header" hatasıyla duruyordu. Güncelleme çalışan paketin üzerine yazıyordu; artık her sürüm ayrı bir dosyaya iniyor, eski paket yalnız kullanılmadığında siliniyor.

## [0.6.1] - 2026-12-07

### Düzeltilenler
- Eski bir Omreel ya da Video İndirici kopyası arka planda açık kaldığında eklentiden gelen işleri o alıyordu; yeni sürüm açılırken eski kopyayı kapatıp yerine geçiyor.
- İngilizce arayüzde yüzde "62%", dosya tarihleri "Dec 7, 2026" biçiminde gösteriliyor.
- Ayarlar ekranı varsayılan pencere boyutuna kaydırmadan sığıyor.

### Belgeler
- README'ye Ayarlar ekranı eklendi; İngilizce README İngilizce ekran görüntülerini kullanıyor.

## [0.6.0] - 2026-12-07

### Eklenenler
- Ayarlar ekranı: dil, indirme klasörü, varsayılan hedef, otomatik başlatma, Drive klasörü, yt-dlp denetimi ve varsayılan indirme biçimi tek yerde. Değişiklikler hemen kaydedilir.
- İndirme seçenekleri: en yüksek çözünürlük (2160p–360p), kapsayıcı (Otomatik / MP4 / MKV) ve yalnız ses (MP3 / M4A). Varsayılan Ayarlar'dan seçilir; tek bir indirme için kalite listesinden değiştirilebilir.
- İngilizce dil desteği: uygulama, hata mesajları ve tarayıcı eklentisi seçilen dile geçer. Eklenti dili uygulamadan alır.

### Değişenler
- Varsayılan kalite artık 1080p, MP4 (H.264). Uzun videolar hem daha hızlı iner hem her oynatıcıda açılır; en iyi kalite Ayarlar'dan seçilebilir.

### Düzeltilenler
- Drive'a akıtılan uzun videoların "Başlıyor" aşamasında takılı görünmesi giderildi. ffmpeg ilerlemeyi satır sonu olmadan yazdığı için okunamıyordu; artık ilerleme, hız ve kalan süre ilk saniyelerden görünür.
- Video bilgileri alınırken ve indirme başladığında durum notu gösteriliyor.

## [0.5.2] - 2026-12-07

Omreel adıyla ilk sürüm. Uygulama daha önce "Video İndirici" adıyla geliştiriliyordu; ayarlar, geçmiş ve tarayıcı eklentisiyle bağlantı yeni sürümde korunur.

### Eklenenler
- Chrome/Edge eklentisi: her sitede video yakalama (HLS, DASH, doğrudan dosya), gömülü oynatıcılar dahil; videonun üstünde İndir düğmesi.
- İndirmeden önce dosya adı penceresi; kurs ve dizi sitelerinde sıradaki bölüm numarası önerisi.
- Tarayıcıdaki ad penceresinde o indirmeye özel hedef seçimi (Bilgisayar / Drive); alt çubukta varsayılan hedef.
- Diske yazmadan Google Drive'a akıtma (yt-dlp → rclone); Drive bağlantılarında sunucu tarafı kopyalama.
- Dosyalar ekranı: kapaklar, seri gruplama, oynatma, yeniden adlandırma, Geri Dönüşüm Kutusu'na atma, Drive'a taşıma.
- "Ambiyans" arayüzü: pencere inen videonun kapağına ve renklerine bürünür; film şeridi kapaklar, canlı hız grafiği, sürükle-bırak, pano önerisi.
- yt-dlp'nin günde bir kez kendini güncellemesi (SHA-256 doğrulamalı, sorunluysa gömülü sürüme dönüş).
- Sabit kurulum (`install.ps1`): Başlat menüsü ve masaüstü kısayolu, `videoindirici://` protokolü.
- Yeni logo ve uygulama simgeleri.

### Düzeltilenler
- Aynı adlı ikinci video artık sessizce atlanmıyor, "(2)" ekiyle iniyor.
- Adres değişmeden bölüm değişen sitelerde eski bölümün akışı gönderilmiyor.
- Drive'a yüklemede aynı adlı dosyanın üzerine yazılması ve iptalde silinmesi önlendi.

[Yayımlanmadı]: https://github.com/akingurel/Omreel/compare/v0.7.1...HEAD
[0.7.1]: https://github.com/akingurel/Omreel/compare/v0.7.0...v0.7.1
[0.7.0]: https://github.com/akingurel/Omreel/compare/v0.6.2...v0.7.0
[0.6.2]: https://github.com/akingurel/Omreel/compare/v0.6.1...v0.6.2
[0.6.1]: https://github.com/akingurel/Omreel/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/akingurel/Omreel/compare/v0.5.2...v0.6.0
[0.5.2]: https://github.com/akingurel/Omreel/releases/tag/v0.5.2
