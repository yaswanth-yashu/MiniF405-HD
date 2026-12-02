"""
Render dark-background layer-wise PCB images + 2x2 stackup sheet for LinkedIn & engineering review.
Usage:
  python d:\\vlsi_opensource\\scripts\\render_layers.py
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np
import pymupdf
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"d:\vlsi_opensource")
PCB_PATH = ROOT / "hardware" / "MiniF405_HD.kicad_pcb"
MEDIA_DIR = ROOT / "media"
TMP_PDF = MEDIA_DIR / "_tmp_layer.pdf"
KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
if not KICAD_CLI.exists():
    KICAD_CLI = Path(r"C:\Users\HP\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe")

BG_DARK = np.array([13, 17, 23], dtype=np.uint8)


def load_font(name: str, sz: int):
    for p in [Path(f"C:/Windows/Fonts/{name}"), Path("C:/Windows/Fonts/arial.ttf")]:
        if p.exists():
            return ImageFont.truetype(str(p), sz)
    return ImageFont.load_default()


def export_layer_png(layers: str, out_png: Path, title: str, subtitle: str, bw_tint: tuple[int, int, int] | None = None, mirror: bool = False) -> Image.Image:
    cmd = [
        str(KICAD_CLI), "pcb", "export", "pdf",
        "-o", str(TMP_PDF),
        "-l", layers,
    ]
    if bw_tint is not None:
        cmd.append("--black-and-white")
    cmd.append(str(PCB_PATH))
    subprocess.run(cmd, check=True, capture_output=True)

    doc = pymupdf.open(str(TMP_PDF))
    mm_to_pt = 72.0 / 25.4
    clip = pymupdf.Rect(79.6 * mm_to_pt, 79.6 * mm_to_pt, 120.4 * mm_to_pt, 120.4 * mm_to_pt)
    pix = doc[0].get_pixmap(dpi=1350, clip=clip)
    doc.close()
    if TMP_PDF.exists():
        TMP_PDF.unlink()

    arr = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)[..., :3].copy()
    is_bg = (arr[..., 0] > 235) & (arr[..., 1] > 235) & (arr[..., 2] > 235)

    if bw_tint is not None:
        # Black ink -> copper tint; white -> dark canvas
        ink = (255.0 - arr.mean(axis=2)) / 255.0
        ink = np.clip(ink * 1.15, 0.0, 1.0)[..., None]
        tint = np.array(bw_tint, dtype=np.float32)[None, None, :]
        dark = BG_DARK.astype(np.float32)[None, None, :]
        arr = np.clip(dark * (1.0 - ink) + tint * ink, 0, 255).astype(np.uint8)
    else:
        arr[is_bg] = BG_DARK
        # Brighten dark Edge.Cuts grey lines & dark traces cleanly on dark canvas
        is_edge_dark = (~is_bg) & (arr.max(axis=2) < 95)
        arr[is_edge_dark] = np.array([150, 160, 175], dtype=np.uint8)

    board_im = Image.fromarray(arr).resize((1400, 1400), Image.Resampling.LANCZOS)
    if mirror:
        board_im = board_im.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    canvas = Image.new("RGB", (1400, 1540), (13, 17, 23))
    canvas.paste(board_im, (0, 140))

    dr = ImageDraw.Draw(canvas)
    f_t = load_font("segoeuib.ttf", 40)
    f_s = load_font("segoeui.ttf", 25)
    dr.rectangle([0, 0, 1400, 136], fill=(22, 27, 34))
    dr.line([0, 136, 1400, 136], fill=(48, 54, 61), width=3)
    dr.text((48, 26), title, font=f_t, fill=(240, 246, 252))
    dr.text((48, 82), subtitle, font=f_s, fill=(139, 148, 158))
    if out_png.exists():
        out_png.unlink()
    canvas.save(str(out_png), format="PNG")
    print(f"Saved {out_png.name} ({canvas.width}x{canvas.height})", flush=True)
    return canvas


def main() -> int:
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    im1 = export_layer_png(
        "F.Cu,F.Silkscreen,Edge.Cuts",
        MEDIA_DIR / "layer_1_F_Cu_top.png",
        "Layer 1 (F.Cu) - Top Copper & Silkscreen (100% SMT)",
        "STM32F405, TPS54360 60V Buck + Pour Zones, Dual 3.3V LDO, IMU, USB-C, JST-SH",
        bw_tint=(242, 92, 84),
    )
    im2 = export_layer_png(
        "In1.Cu,Edge.Cuts",
        MEDIA_DIR / "layer_2_In1_Cu_gnd.png",
        "Layer 2 (In1.Cu) - Unbroken Solid GND Plane",
        "0 signal/power tracks cutting In1.Cu | 69 direct GND stitching vias",
        bw_tint=(63, 185, 80),
    )
    im3 = export_layer_png(
        "In2.Cu,Edge.Cuts",
        MEDIA_DIR / "layer_3_In2_Cu_inner.png",
        "Layer 3 (In2.Cu) - Second Unbroken Solid GND Plane",
        "Sig+Pwr / GND / GND / Sig+Pwr shields B.Cu traces and mirrors F.Cu return path",
        bw_tint=(240, 168, 60),
    )
    im4 = export_layer_png(
        "B.Cu,B.Silkscreen,Edge.Cuts",
        MEDIA_DIR / "layer_4_B_Cu_bottom.png",
        "Layer 4 (B.Cu) - Bottom Copper Only (Mirrored, 0 Bottom Parts)",
        "0 bottom SMT parts for low-cost single-sided PCBA | shielded cross-under traces",
        bw_tint=(79, 195, 247),
        mirror=True,
    )
    export_layer_png(
        "F.Cu,B.Cu,F.Silkscreen,Edge.Cuts",
        MEDIA_DIR / "02_pcb_2d_layout.png",
        "MiniF405-HD rev 1.1 - 4-Layer Routing Overview (Dark Canvas)",
        "F.Cu (1098 segs + power pours) + B.Cu (883 segs) over dual solid GND | 0 DRC Errors",
        bw_tint=None,
    )

    # Create clean 2x2 side-by-side grid of all 4 individual copper layers
    grid = Image.new("RGB", (2840, 3120), (13, 17, 23))
    grid.paste(im1, (10, 10))
    grid.paste(im2, (1430, 10))
    grid.paste(im3, (10, 1570))
    grid.paste(im4, (1430, 1570))
    grid_sm = grid.resize((1920, 2110), Image.Resampling.LANCZOS)
    grid_sm.save(MEDIA_DIR / "02_pcb_layers_grid.png")
    print("Saved 02_pcb_layers_grid.png (1920x2110)", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
