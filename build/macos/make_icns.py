"""Generator ikon macOS (.icns) dari assets/icons/logo.png menggunakan Pillow & iconutil."""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

ICON_SIZES = [
    (16, "icon_16x16.png"),
    (32, "icon_16x16@2x.png"),
    (32, "icon_32x32.png"),
    (64, "icon_32x32@2x.png"),
    (128, "icon_128x128.png"),
    (256, "icon_128x128@2x.png"),
    (256, "icon_256x256.png"),
    (512, "icon_256x256@2x.png"),
    (512, "icon_512x512.png"),
    (1024, "icon_512x512@2x.png"),
]


def build_icns(source_png: Path, output_icns: Path) -> Path:
    if not source_png.exists():
        raise FileNotFoundError(f"Logo sumber tidak ditemukan: {source_png}")

    output_icns.parent.mkdir(parents=True, exist_ok=True)
    img = Image.open(source_png).convert("RGBA")

    if shutil.which("iconutil"):
        with tempfile.TemporaryDirectory(dir=str(output_icns.parent)) as tmp:
            iconset_dir = Path(tmp) / "AppIcon.iconset"
            iconset_dir.mkdir(parents=True, exist_ok=True)

            for px, filename in ICON_SIZES:
                resized = img.resize((px, px), Image.Resampling.LANCZOS)
                resized.save(iconset_dir / filename, format="PNG")

            res = subprocess.run(
                ["iconutil", "-c", "icns", str(iconset_dir), "-o", str(output_icns)],
                capture_output=True,
                text=True,
            )
            if res.returncode == 0 and output_icns.exists():
                return output_icns

    # Fallback: Pillow native ICNS writer
    img_1024 = img.resize((1024, 1024), Image.Resampling.LANCZOS)
    img_1024.save(output_icns, format="ICNS")
    return output_icns


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent.parent
    src = project_root / "assets" / "icons" / "logo.png"
    dst = project_root / "build" / "macos" / "HISTORYS.ID.icns"
    out = build_icns(src, dst)
    print(f"Created macOS icon: {out}")
