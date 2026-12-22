"""Omreel'in sürümü: tek kaynak.

Yeni sürüm çıkarırken yalnız buradaki numarayı değiştir, CHANGELOG.md'ye bir bölüm ekle ve
browser_extension/manifest.json'daki "version" alanını aynı değere getir (tests/test_version.py
ikisinin tutarlı olduğunu denetler). Uygulama, yerel köprü ve exe'nin Windows sürüm bilgisi
numarayı buradan okur.

Numaralama: MAJOR.MINOR.PATCH (https://semver.org/lang/tr/)
  PATCH  hata düzeltmesi                      0.5.2 -> 0.5.3
  MINOR  yeni özellik, eski kullanım bozulmaz  0.5.2 -> 0.6.0
  MAJOR  geriye uyumsuz değişiklik             0.x   -> 1.0.0
"""

APP_NAME = "Omreel"
__version__ = "0.7.1"


def version_tuple(version: str = __version__):
    """'0.5.2' -> (0, 5, 2, 0): Windows sürüm bilgisi dört sayı ister."""
    parts = [int(p) for p in version.split(".")]
    return tuple((parts + [0, 0, 0, 0])[:4])
