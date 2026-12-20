# -*- mode: python ; coding: utf-8 -*-
# Omreel paketleme tanımı:  python -m PyInstaller --noconfirm GDriveIndirici.spec

import sys
sys.path.insert(0, SPECPATH)
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct, VSVersionInfo)
import version as app_version

_v = app_version.version_tuple()
version_info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=_v, prodvers=_v),
    kids=[
        StringFileInfo([StringTable("041F04B0", [
            StringStruct("CompanyName", "Akın Gürel"),
            StringStruct("FileDescription", "Omreel"),
            StringStruct("FileVersion", app_version.__version__),
            StringStruct("InternalName", "Omreel"),
            StringStruct("LegalCopyright", "© 2026 Akın Gürel, MIT lisansı"),
            StringStruct("OriginalFilename", "Omreel.exe"),
            StringStruct("ProductName", "Omreel"),
            StringStruct("ProductVersion", app_version.__version__),
        ])]),
        VarFileInfo([VarStruct("Translation", [0x041F, 1200])]),
    ],
)

datas = [
    ('assets/icon.ico', 'assets'),
    ('ui/index.html', 'ui'),
    ('ui/app.css', 'ui'),
    ('ui/app.js', 'ui'),
    ('ui/i18n.js', 'ui'),
]

a = Analysis(
    ['gdrive_gui.py'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=['media_meta', 'i18n', 'library', 'version', 'tray'],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=['customtkinter', 'tkinter', 'numpy'],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='Omreel',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    icon='assets/icon.ico',
    version=version_info,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
