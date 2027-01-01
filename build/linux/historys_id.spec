# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec untuk membangun binary one-file HISTORYS.ID di Linux."""

from pathlib import Path

from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    get_package_paths,
)

PROJECT_ROOT = Path(SPECPATH).resolve().parent.parent

block_cipher = None


def _is_shared_lib(path: Path) -> bool:
    return path.suffix == ".so" or ".so." in path.name


def _collect_clean_assets(assets_root: Path) -> list[tuple[str, str]]:
    collected: list[tuple[str, str]] = []
    for item in sorted(assets_root.rglob("*")):
        if not item.is_file():
            continue
        if item.name == ".DS_Store" or item.name.startswith("._"):
            continue
        rel_parent = item.parent.relative_to(assets_root.parent)
        collected.append((str(item), str(rel_parent)))
    return collected


def _collect_linux_libs_dir(
    package_name: str,
    libdir_name: str | None = None,
) -> list[tuple[str, str]]:
    """Kumpulkan seluruh shared library (.so / .so.*) dari direktori auditwheel *.libs."""
    try:
        pkg_base_str, _ = get_package_paths(package_name)
    except Exception:
        return []

    pkg_base = Path(pkg_base_str)
    libs_dir = pkg_base / (libdir_name or f"{package_name}.libs")
    if not libs_dir.is_dir():
        return []

    return [
        (str(lib_file), libs_dir.name)
        for lib_file in sorted(libs_dir.iterdir())
        if lib_file.is_file() and _is_shared_lib(lib_file)
    ]


def _collect_package_so_files(package_name: str) -> list[tuple[str, str]]:
    """Kumpulkan file .so dan .so.* bernomor versi di dalam direktori paket."""
    try:
        pkg_base_str, pkg_dir_str = get_package_paths(package_name)
    except Exception:
        return []

    pkg_base = Path(pkg_base_str)
    pkg_dir = Path(pkg_dir_str)
    if not pkg_dir.is_dir():
        return []

    return [
        (str(so_file), str(so_file.parent.relative_to(pkg_base)))
        for so_file in sorted(pkg_dir.rglob("*"))
        if so_file.is_file() and _is_shared_lib(so_file)
    ]


def _is_numpy_runtime_module(name: str) -> bool:
    if name in ("numpy.testing", "numpy.f2py", "numpy.distutils", "numpy.conftest"):
        return False
    if name.startswith(("numpy.testing.", "numpy.f2py.", "numpy.distutils.")):
        return False
    if name.endswith(".tests") or ".tests." in name:
        return False
    return True


extra_datas = _collect_clean_assets(PROJECT_ROOT / "assets")
extra_binaries: list[tuple[str, str]] = []
extra_hiddenimports = [
    "PySide6.QtSvg",
    "PySide6.QtDBus",
    "numpy",
    "_pillow_heif",
]

for _pkg in ("rawpy", "pillow_heif", "pillow_jxl"):
    extra_datas += [
        (src, dest)
        for src, dest in collect_data_files(_pkg)
        if not _is_shared_lib(Path(src))
    ]
    extra_binaries += collect_dynamic_libs(_pkg)
    extra_binaries += _collect_package_so_files(_pkg)
    extra_binaries += _collect_linux_libs_dir(_pkg)
    extra_hiddenimports += collect_submodules(_pkg)

# Direktori auditwheel *.libs tambahan di Linux (bila tersedia)
extra_binaries += _collect_linux_libs_dir("pillow_jxl", libdir_name="pillow_jxl_plugin.libs")
extra_binaries += _collect_linux_libs_dir("PIL", libdir_name="pillow.libs")
extra_binaries += _collect_linux_libs_dir("numpy", libdir_name="numpy.libs")

# NumPy runtime tanpa menarik data test / stub / static library
extra_binaries += collect_dynamic_libs("numpy")
extra_hiddenimports += collect_submodules("numpy", filter=_is_numpy_runtime_module)

extra_datas = list(dict.fromkeys(extra_datas))
extra_binaries = list(dict.fromkeys(extra_binaries))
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
        "numpy.testing",
        "numpy.f2py",
        "numpy.distutils",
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
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="HISTORYS.ID",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
