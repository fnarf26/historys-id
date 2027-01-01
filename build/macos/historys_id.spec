# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec untuk membangun HISTORYS.ID.app di macOS."""

from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_all,
    collect_delvewheel_libs_directory,
    collect_dynamic_libs,
)

PROJECT_ROOT = Path(SPECPATH).resolve().parent.parent
ICON_PATH = PROJECT_ROOT / "build" / "macos" / "HISTORYS.ID.icns"

block_cipher = None

extra_datas = [
    (str(PROJECT_ROOT / "assets"), "assets"),
]
extra_binaries = []
extra_hiddenimports = [
    "PySide6.QtSvg",
    "numpy",
    "_pillow_heif",
]

for _pkg in ("rawpy", "pillow_heif", "pillow_jxl"):
    _datas, _binaries, _hidden = collect_all(_pkg)
    extra_datas += _datas
    extra_binaries += _binaries
    extra_hiddenimports += _hidden
    extra_datas, extra_binaries = collect_delvewheel_libs_directory(
        _pkg,
        datas=extra_datas,
        binaries=extra_binaries,
    )

extra_datas, extra_binaries = collect_delvewheel_libs_directory(
    "pillow_jxl",
    libdir_name="pillow_jxl_plugin.libs",
    datas=extra_datas,
    binaries=extra_binaries,
)
extra_binaries += collect_dynamic_libs("numpy")
extra_hiddenimports = list(dict.fromkeys(extra_hiddenimports))

a = Analysis(
    [str(PROJECT_ROOT / "main.py")],
    pathex=[str(PROJECT_ROOT)],
    binaries=extra_binaries,
    datas=extra_datas,
    hiddenimports=extra_hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "tkinter",
        "unittest",
        "pytest",
        "PySide6.QtQml",
        "PySide6.QtQuick",
        "PySide6.QtQuickWidgets",
        "PySide6.QtWebEngineCore",
        "PySide6.QtWebEngineWidgets",
        "PySide6.Qt3DCore",
        "PySide6.QtMultimedia",
        "PySide6.QtSql",
        "PySide6.QtTest",
        "PySide6.QtNetwork",
    ],
    win_no_prefer_redirects=False,
    win_private_assemblies=False,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="HISTORYS.ID",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ICON_PATH) if ICON_PATH.exists() else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="HISTORYS.ID",
)

app = BUNDLE(
    coll,
    name="HISTORYS.ID.app",
    icon=str(ICON_PATH) if ICON_PATH.exists() else None,
    bundle_identifier="id.historys.app",
    info_plist={
        "CFBundleName": "HISTORYS.ID",
        "CFBundleDisplayName": "HISTORYS.ID",
        "CFBundleShortVersionString": "0.2.2",
        "CFBundleVersion": "0.2.2",
        "NSHighResolutionCapable": True,
        "LSMinimumSystemVersion": "11.0",
        "NSHumanReadableCopyright": "HISTORYS.ID",
    },
)
