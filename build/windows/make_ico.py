"""Generator ikon Windows (.ico) multi-resolusi dari assets/icons/logo.png."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

ICO_SIZES = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]


def build_ico(source_png: Path, output_ico: Path) -> Path:
    if not source_png.exists():
        raise FileNotFoundError(f"Logo sumber tidak ditemukan: {source_png}")

    output_ico.parent.mkdir(parents=True, exist_ok=True)
    img = Image.open(source_png).convert("RGBA")
    img.save(output_ico, format="ICO", sizes=ICO_SIZES)
    return output_ico


if __name__ == "__main__":
    project_root = Path(__file__).resolve().parent.parent.parent
    src = project_root / "assets" / "icons" / "logo.png"
    dst = project_root / "build" / "windows" / "HISTORYS.ID.ico"
    out = build_ico(src, dst)
    print(f"Created Windows icon: {out}")
