"""
Generate a clean, commercial-style Pinout & Wiring Diagram (media/06_pinout_diagram.png)
with generous margins, zero crossed/overlapping leader lines, crisp color-coded pill badges,
and an unobstructed JP1 solder-jumper inset card.
"""

from __future__ import annotations

from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"d:\vlsi_opensource")
MEDIA_DIR = ROOT / "media"
OUT_PNG = MEDIA_DIR / "06_pinout_diagram.png"


def load_font(name: str, sz: int):
    for p in [Path(f"C:/Windows/Fonts/{name}"), Path("C:/Windows/Fonts/arialbd.ttf"), Path("C:/Windows/Fonts/arial.ttf")]:
        if p.exists():
            return ImageFont.truetype(str(p), sz)
    return ImageFont.load_default()


def main() -> int:
    W, H = 2720, 1360
    BG = (255, 255, 255)
    CARD_BG = (248, 250, 252)
    BORDER = (203, 213, 225)
    HDR_BG = (15, 23, 42)
    TXT = (15, 23, 42)
    WHITE = (255, 255, 255)
    LINE_COL = (100, 116, 139)

    C_PWR = (220, 38, 38)     # Red: +BATT, +5V, +3V3, VTX
    C_GND = (24, 24, 27)      # Black: GND
    C_MTR = (2, 132, 199)     # Blue: M1-M4, USB, DFU
    C_TX  = (234, 88, 12)     # Orange: TX, CURR, LED_STRIP
    C_RX  = (22, 163, 74)     # Green: RX, SBUS, TLM
    C_I2C = (147, 51, 234)    # Purple: SCL, SDA, BZ-, SWD
    C_MCU = (51, 65, 85)      # Slate: ICs

    f_title = load_font("segoeuib.ttf", 44)
    f_sub = load_font("segoeui.ttf", 23)
    f_h2 = load_font("segoeuib.ttf", 28)
    f_pill = load_font("segoeuib.ttf", 19)
    f_pill_sm = load_font("segoeuib.ttf", 17)
    f_note = load_font("segoeui.ttf", 20)

    canvas = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(canvas)

    # Top Banner
    dr.rectangle([0, 0, W, 112], fill=HDR_BG)
    dr.text((52, 18), "MiniF405-HD  —  Pinout & Wiring Diagram", font=f_title, fill=WHITE)
    dr.text((52, 70), "30.5 x 30.5 mm PCB  |  20 x 20 mm M3 Mount  |  STM32F405RGT6 + ICM-42688-P + Digital HD VTX  |  2S-6S LiPo", font=f_sub, fill=(148, 197, 255))

    # Wide side-by-side panels (1318 px wide each -> 380+ px clean side margins around board!)
    L_X1, L_X2 = 28, 1346
    R_X1, R_X2 = 1374, 2692
    dr.rounded_rectangle([L_X1, 130, L_X2, 1330], radius=16, fill=CARD_BG, outline=BORDER, width=2)
    dr.rounded_rectangle([R_X1, 130, R_X2, 1330], radius=16, fill=CARD_BG, outline=BORDER, width=2)
    dr.text((L_X1 + 28, 148), "TOP SIDE (F.Cu) — MCU, 5V/3A Buck & JST-SH Plugs", font=f_h2, fill=TXT)
    dr.text((R_X1 + 28, 148), "BOTTOM SIDE (B.Cu) — Sensors, VTX Jumper & Solder Pads", font=f_h2, fill=TXT)

    top_raw = Image.open(MEDIA_DIR / "03_pcb_3d_top.png").convert("RGBA")
    bot_raw = Image.open(MEDIA_DIR / "05_pcb_3d_bottom.png").convert("RGBA")
    top_crop = top_raw.crop((505, 85, 1410, 990))
    bot_crop = bot_raw.crop((505, 85, 1400, 980))

    BSIZE = 560
    top_sq = top_crop.resize((BSIZE, BSIZE), Image.Resampling.LANCZOS)
    bot_sq = bot_crop.resize((BSIZE, BSIZE), Image.Resampling.LANCZOS)

    TX0, TY0 = 408, 415
    BX0, BY0 = 1752, 415
    canvas.paste(top_sq, (TX0, TY0), top_sq)
    canvas.paste(bot_sq, (BX0, BY0), bot_sq)

    def top_xy(xmm: float, ymm: float) -> tuple[int, int]:
        px = TX0 + int(round(((xmm - 84.3) / 31.5) * BSIZE))
        py = TY0 + int(round(((ymm - 84.3) / 31.5) * BSIZE))
        return px, py

    def bot_xy(xmm: float, ymm: float) -> tuple[int, int]:
        px = BX0 + int(round(((115.6 - xmm) / 31.3) * BSIZE))
        py = BY0 + int(round(((ymm - 84.3) / 31.3) * BSIZE))
        return px, py

    def draw_v_badge(x_center: int, y_edge: int, pin_pt: tuple[int, int], label: str, col: tuple[int, int, int], above: bool, ph: int = 108, pw: int = 24):
        x1 = x_center - pw // 2
        if above:
            y2 = y_edge
            y1 = y2 - ph
            pts = [pin_pt, (pin_pt[0], TY0 - 16), (x_center, TY0 - 34), (x_center, y2)] if pin_pt[0] != x_center else [pin_pt, (x_center, y2)]
        else:
            y1 = y_edge
            y2 = y1 + ph
            pts = [pin_pt, (pin_pt[0], TY0 + BSIZE + 16), (x_center, TY0 + BSIZE + 34), (x_center, y1)] if pin_pt[0] != x_center else [pin_pt, (x_center, y1)]
        dr.line(pts, fill=LINE_COL, width=2)
        dr.ellipse([pin_pt[0] - 3, pin_pt[1] - 3, pin_pt[0] + 3, pin_pt[1] + 3], fill=col)
        dr.rounded_rectangle([x1, y1, x1 + pw, y2], radius=5, fill=col)
        txt_im = Image.new("RGBA", (ph, pw), (0, 0, 0, 0))
        tdr = ImageDraw.Draw(txt_im)
        tw = int(tdr.textlength(label, font=f_pill_sm))
        tdr.text(((ph - tw) // 2, (pw - 18) // 2), label, font=f_pill_sm, fill=WHITE)
        rot_im = txt_im.rotate(90, expand=True)
        canvas.paste(rot_im, (x1, y1), rot_im)

    def h_pill(pt: tuple[int, int], box_x: int, box_y: int, label: str, col: tuple[int, int, int], side: str, elbow_x: int | None = None):
        tw = int(dr.textlength(label, font=f_pill))
        bw, bh = tw + 20, 30
        if side == "left":
            rx1, rx2, ax = box_x - bw, box_x, box_x
        else:
            rx1, rx2, ax = box_x, box_x + bw, box_x
        ay = box_y + bh // 2
        if abs(pt[1] - ay) <= 3:
            dr.line([pt, (ax, pt[1])], fill=LINE_COL, width=2)
        else:
            ex = elbow_x if elbow_x is not None else (pt[0] + ax) // 2
            dr.line([pt, (ex, pt[1]), (ex, ay), (ax, ay)], fill=LINE_COL, width=2)
        dr.ellipse([pt[0] - 4, pt[1] - 4, pt[0] + 4, pt[1] + 4], fill=col)
        dr.rounded_rectangle([rx1, box_y, rx2, box_y + bh], radius=6, fill=col)
        dr.text((rx1 + 10, box_y + 4), label, font=f_pill, fill=WHITE)

    # ============== TOP SIDE (F.Cu) ==============
    # J2 6-Pin HD VTX
    vtx_specs = [
        (97.5,  "RX6 / SBUS", C_RX),
        (98.5,  "GND",        C_GND),
        (99.5,  "RX1",        C_RX),
        (100.5, "TX1",        C_TX),
        (101.5, "GND",        C_GND),
        (102.5, "VTX PWR",    C_PWR),
    ]
    for idx, (xm, lbl, col) in enumerate(vtx_specs):
        bx = TX0 + BSIZE // 2 + int((idx - 2.5) * 30)
        draw_v_badge(bx, TY0 - 48, top_xy(xm, 88.9), lbl, col, above=True, ph=110)
    hdr_j2 = "J2: Digital HD VTX (JST-SH 6P)"
    dr.text((TX0 + BSIZE // 2 - int(dr.textlength(hdr_j2, font=f_pill)) // 2, TY0 - 190), hdr_j2, font=f_pill, fill=TXT)

    # J1 8-Pin 4-in-1 ESC
    esc_specs = [
        (96.5,  "+BATT (2-6S)", C_PWR),
        (97.5,  "GND",          C_GND),
        (98.5,  "M1 (PB0)",     C_MTR),
        (99.5,  "M2 (PB1)",     C_MTR),
        (100.5, "M3 (PB5)",     C_MTR),
        (101.5, "M4 (PB4)",     C_MTR),
        (102.5, "CURR (PC1)",   C_TX),
        (103.5, "TLM (RX4)",    C_RX),
    ]
    for idx, (xm, lbl, col) in enumerate(esc_specs):
        bx = TX0 + BSIZE // 2 + int((idx - 3.5) * 30)
        draw_v_badge(bx, TY0 + BSIZE + 48, top_xy(xm, 111.1), lbl, col, above=False, ph=118)
    hdr_j1 = "J1: 4-in-1 ESC Port (JST-SH 8P)"
    dr.text((TX0 + BSIZE // 2 - int(dr.textlength(hdr_j1, font=f_pill)) // 2, TY0 + BSIZE + 180), hdr_j1, font=f_pill, fill=TXT)

    # Top Side Left badges — straight clean lines, ZERO shared elbows!
    h_pill(top_xy(94.2, 87.1), TX0 - 38, 452, "LED1: Blue Status (PC3)", C_MTR, "left", elbow_x=TX0 - 18)
    h_pill(top_xy(88.0, 96.2), TX0 - 38, 610, "L1: 10uH / 3.5A Buck", C_PWR, "left", elbow_x=TX0 - 28)
    h_pill(top_xy(88.0, 100.8), TX0 - 38, 695, "U5: TPS54302 5V/3A", C_PWR, "left", elbow_x=TX0 - 18)

    # Top Side Right badges — route STM32F405 cleanly out upper-right above USB-C (no crossing U5!)
    h_pill(top_xy(105.8, 87.1), TX0 + BSIZE + 42, 452, "LED2: Green 3V3 Power", C_RX, "right", elbow_x=TX0 + BSIZE + 20)
    h_pill(top_xy(99.5, 98.5),  TX0 + BSIZE + 42, 545, "U1: STM32F405RGT6 MCU", C_MCU, "right", elbow_x=TX0 + BSIZE + 12)
    h_pill(top_xy(111.5, 100.0), TX0 + BSIZE + 42, 680, "J3: USB Type-C Port", C_MTR, "right", elbow_x=TX0 + BSIZE + 24)
    h_pill(top_xy(110.0, 110.0), TX0 + BSIZE + 42, 855, "20x20mm M3 (3.2mm)", C_GND, "right", elbow_x=TX0 + BSIZE + 20)

    # ============== BOTTOM SIDE (B.Cu) ==============
    # Top Edge 6 Solder Pads
    top_pad_specs = [
        (105.30, "TX6",  C_TX),
        (103.18, "TX4",  C_TX),
        (101.06, "RX2",  C_RX),
        (98.94,  "TX2",  C_TX),
        (96.82,  "GND",  C_GND),
        (94.70,  "5V",   C_PWR),
    ]
    for xm, lbl, col in top_pad_specs:
        px, py = bot_xy(xm, 86.20)
        pw, ph = 26, 72
        y2 = BY0 - 28
        y1 = y2 - ph
        dr.line([(px, py), (px, y2)], fill=LINE_COL, width=2)
        dr.ellipse([px - 3, py - 3, px + 3, py + 3], fill=col)
        dr.rounded_rectangle([px - pw // 2, y1, px + pw // 2, y2], radius=5, fill=col)
        txt_im = Image.new("RGBA", (ph, pw), (0, 0, 0, 0))
        tdr = ImageDraw.Draw(txt_im)
        tw = int(tdr.textlength(lbl, font=f_pill_sm))
        tdr.text(((ph - tw) // 2, 3), lbl, font=f_pill_sm, fill=WHITE)
        rot_im = txt_im.rotate(90, expand=True)
        canvas.paste(rot_im, (px - pw // 2, y1), rot_im)
    hdr_rx = "ELRS / CRSF RX + Aux UART Pads"
    dr.text((BX0 + BSIZE // 2 - int(dr.textlength(hdr_rx, font=f_pill)) // 2, BY0 - 135), hdr_rx, font=f_pill, fill=TXT)

    # Right Edge 6 GPS + I2C Pads (completely clear horizontal leaders)
    gps_specs = [
        (94.70,  "5V (GPS)",  C_PWR),
        (96.82,  "GND",       C_GND),
        (98.94,  "TX3",       C_TX),
        (101.06, "RX3",       C_RX),
        (103.18, "SCL (I2C)", C_I2C),
        (105.30, "SDA (I2C)", C_I2C),
    ]
    dr.text((BX0 + BSIZE + 36, BY0 + 115), "GPS + I2C Pads", font=f_pill, fill=TXT)
    for ym, lbl, col in gps_specs:
        px, py = bot_xy(86.50, ym)
        h_pill((px, py), BX0 + BSIZE + 36, py - 15, lbl, col, "right")
    h_pill(bot_xy(90.69, 102.56), BX0 + BSIZE + 36, 865, "U6: AP2112K 3.3V LDO", C_PWR, "right", elbow_x=BX0 + BSIZE + 18)

    # Bottom Edge Pads (TP19..TP11)
    bot_pad_specs = [
        (105.30, 113.80, "SWDIO",     C_I2C),
        (103.18, 113.80, "GND",       C_GND),
        (101.06, 113.80, "3V3 (SWD)", C_PWR),
        (98.94,  113.80, "LED_STRIP", C_TX),
        (96.82,  113.80, "BZ-",       C_I2C),
        (94.70,  113.80, "BZ+ (5V)",  C_PWR),
    ]
    for xm, ym, lbl, col in bot_pad_specs:
        px, py = bot_xy(xm, ym)
        pw, ph = 26, 98
        y1 = BY0 + BSIZE + 28
        dr.line([(px, py), (px, y1)], fill=LINE_COL, width=2)
        dr.ellipse([px - 3, py - 3, px + 3, py + 3], fill=col)
        dr.rounded_rectangle([px - pw // 2, y1, px + pw // 2, y1 + ph], radius=5, fill=col)
        txt_im = Image.new("RGBA", (ph, pw), (0, 0, 0, 0))
        tdr = ImageDraw.Draw(txt_im)
        tw = int(tdr.textlength(lbl, font=f_pill_sm))
        tdr.text(((ph - tw) // 2, 3), lbl, font=f_pill_sm, fill=WHITE)
        rot_im = txt_im.rotate(90, expand=True)
        canvas.paste(rot_im, (px - pw // 2, y1), rot_im)
    hdr_bz = "Buzzer, LED Strip & SWD Pads"
    dr.text((BX0 + BSIZE // 2 - int(dr.textlength(hdr_bz, font=f_pill)) // 2, BY0 + BSIZE + 142), hdr_bz, font=f_pill, fill=TXT)

    # Visual JP1 Solder Jumper Card cleanly placed in TOP-RIGHT of Bottom Panel (zero crossings!)
    jx1, jy1, jx2, jy2 = BX0 + BSIZE + 36, 200, BX0 + BSIZE + 276, 376
    dr.rounded_rectangle([jx1, jy1, jx2, jy2], radius=10, fill=WHITE, outline=C_TX, width=2)
    jpt = bot_xy(95.70, 99.25)
    # Route cleanly left from card, down inside empty board-right margin, and straight onto JP1 (zero line crossings)
    dr.ellipse([jpt[0] - 4, jpt[1] - 4, jpt[0] + 4, jpt[1] + 4], fill=C_TX)
    dr.line([(jx1, 355), (2165, 355), (2165, 575), (jpt[0], 575), jpt], fill=C_TX, width=2)
    dr.text((jx1 + 14, jy1 + 10), "JP1: VTX Power Select", font=f_pill_sm, fill=TXT)

    def draw_jumper_icon(ox: int, oy: int, bridge_left: bool, caption: str):
        f_tiny = load_font("segoeuib.ttf", 12)
        dr.text((ox + 8,  oy), "5V", font=f_tiny, fill=C_PWR)
        dr.text((ox + 62, oy), "BAT", font=f_tiny, fill=C_PWR)
        by0 = oy + 16
        dr.rounded_rectangle([ox, by0, ox + 94, by0 + 36], radius=6, fill=C_GND)
        dr.rounded_rectangle([ox + 8,  by0 + 7, ox + 28, by0 + 29], radius=4, fill=(234, 179, 8))
        dr.rectangle([ox + 37, by0 + 7, ox + 57, by0 + 29], fill=(234, 179, 8))
        dr.rounded_rectangle([ox + 66, by0 + 7, ox + 86, by0 + 29], radius=4, fill=(234, 179, 8))
        if bridge_left:
            dr.rounded_rectangle([ox + 12, by0 + 10, ox + 53, by0 + 26], radius=7, fill=(203, 213, 225), outline=LINE_COL, width=2)
        else:
            dr.rounded_rectangle([ox + 41, by0 + 10, ox + 82, by0 + 26], radius=7, fill=(203, 213, 225), outline=LINE_COL, width=2)
        dr.text((ox + 4, by0 + 42), caption, font=load_font("segoeuib.ttf", 14), fill=TXT)

    draw_jumper_icon(jx1 + 14, jy1 + 38, bridge_left=True,  caption="VTX = 5V")
    draw_jumper_icon(jx1 + 128, jy1 + 38, bridge_left=False, caption="VTX = VBAT*")
    dr.text((jx1 + 14, jy1 + 128), "*Default: VBAT (DJI O3/Vista)", font=load_font("segoeui.ttf", 14), fill=LINE_COL)
    dr.text((jx1 + 14, jy1 + 148), "Cut & bridge left for +5V VTX", font=load_font("segoeui.ttf", 14), fill=LINE_COL)

    # Bottom Side Left column badges — cleanly spaced, distinct staggered elbows OUTSIDE board!
    h_pill(bot_xy(104.17, 89.05), BX0 - 52, 470, "U7: USBLC6 USB ESD",    C_MCU, "left", elbow_x=BX0 - 12)
    h_pill(bot_xy(100.00, 93.80), BX0 - 52, 545, "U3: W25Q128 16MB Flash", C_MCU, "left", elbow_x=BX0 - 20)
    h_pill(bot_xy(100.00, 100.00), BX0 - 52, 635, "U2: ICM-42688-P Gyro",  C_MCU, "left", elbow_x=BX0 - 28)
    h_pill(bot_xy(103.50, 107.20), BX0 - 52, 770, "U4: BMP280 Baro",       C_MCU, "left", elbow_x=BX0 - 36)
    h_pill(bot_xy(96.00, 106.80),  BX0 - 52, 835, "D1: SMBJ28A 28V TVS",   C_PWR, "left", elbow_x=BX0 - 28)
    h_pill(bot_xy(105.30, 111.50), BX0 - 52, 910, "SWCLK (TP19)",          C_I2C, "left", elbow_x=BX0 - 20)
    h_pill(bot_xy(101.10, 110.92), BX0 - 52, 975, "SW1: DFU BOOT0",        C_MTR, "left", elbow_x=BX0 - 12)

    # Footer notes
    dr.text((L_X1 + 28, 1278), "Note: Thick battery wires (XT30/XT60) connect to the 4-in-1 ESC; J1 uses standard 1.0mm JST-SH cable.", font=f_note, fill=(71, 85, 105))
    dr.text((R_X1 + 28, 1278), "All edge pads are 1.0mm ENIG gold (28-30 AWG wire). Color key: Red=Power, Black=GND, Orange=TX, Green=RX.", font=f_note, fill=(71, 85, 105))

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(OUT_PNG), format="PNG")
    print(f"Saved {OUT_PNG} ({W}x{H})", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
