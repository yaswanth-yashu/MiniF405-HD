"""
Generate a clean, commercial-style Pinout & Hardware Map Diagram (media/06_pinout_diagram.png)
for MiniF405-HD rev 1.1 (38.0 x 38.0 mm PCB, 30.5 x 30.5 mm 4.0 mm M3 mount, 100% single-sided F.Cu SMT).
"""

from __future__ import annotations

import subprocess
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(r"d:\vlsi_opensource")
MEDIA_DIR = ROOT / "media"
PCB_PATH = ROOT / "hardware" / "MiniF405_HD.kicad_pcb"
OUT_PNG = MEDIA_DIR / "06_pinout_diagram.png"
KICAD_CLI = Path(r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe")
if not KICAD_CLI.exists():
    KICAD_CLI = Path(r"C:\Users\HP\AppData\Local\Programs\KiCad\10.0\bin\kicad-cli.exe")


def load_font(name: str, sz: int):
    for p in [Path(f"C:/Windows/Fonts/{name}"), Path("C:/Windows/Fonts/arialbd.ttf"), Path("C:/Windows/Fonts/arial.ttf")]:
        if p.exists():
            return ImageFont.truetype(str(p), sz)
    return ImageFont.load_default()


def render_cropped_top() -> Image.Image:
    tmp = MEDIA_DIR / "_tmp_pinout_top.png"
    subprocess.run([
        str(KICAD_CLI), "pcb", "render",
        "--side", "top", "--background", "transparent",
        "--width", "1200", "--height", "1200", "--zoom", "1.0",
        "-o", str(tmp), str(PCB_PATH),
    ], check=True, capture_output=True)
    im = Image.open(tmp).convert("RGBA")
    arr = np.array(im)
    ys, xs = np.where(arr[..., 3] > 20)
    crop = im.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    if tmp.exists():
        tmp.unlink()
    return crop


def main() -> int:
    W, H = 2720, 1440
    BG = (255, 255, 255)
    CARD_BG = (248, 250, 252)
    BORDER = (203, 213, 225)
    HDR_BG = (15, 23, 42)
    TXT = (15, 23, 42)
    WHITE = (255, 255, 255)
    LINE_COL = (100, 116, 139)

    C_PWR = (220, 38, 38)     # Red: +BATT, +5V, 3V3, VTX_PWR
    C_GND = (24, 24, 27)      # Black: GND
    C_MTR = (2, 132, 199)     # Blue: M1-M4, USB, DFU
    C_TX  = (234, 88, 12)     # Orange: TX, CURR, LED_STRIP
    C_RX  = (22, 163, 74)     # Green: RX, SBUS, TLM
    C_I2C = (147, 51, 234)    # Purple: SCL, SDA, BZ-, SWD
    C_MCU = (51, 65, 85)      # Slate: ICs

    f_title = load_font("segoeuib.ttf", 44)
    f_sub = load_font("segoeui.ttf", 23)
    f_h2 = load_font("segoeuib.ttf", 27)
    f_pill = load_font("segoeuib.ttf", 19)
    f_pill_sm = load_font("segoeuib.ttf", 17)
    f_note = load_font("segoeui.ttf", 20)

    canvas = Image.new("RGB", (W, H), BG)
    dr = ImageDraw.Draw(canvas)

    dr.rectangle([0, 0, W, 112], fill=HDR_BG)
    dr.text((52, 18), "MiniF405-HD rev 1.1 - Pinout, Connectors & Placement", font=f_title, fill=WHITE)
    dr.text((52, 70), "38.0 x 38.0 mm PCB  |  30.5 x 30.5 mm M3 (4.0 mm grommets)  |  Single-Sided F.Cu SMT  |  STM32F405 + ICM-42688-P  |  2S-6S LiPo", font=f_sub, fill=(148, 197, 255))

    L_X1, L_X2 = 28, 1346
    R_X1, R_X2 = 1374, 2692
    dr.rounded_rectangle([L_X1, 130, L_X2, 1408], radius=16, fill=CARD_BG, outline=BORDER, width=2)
    dr.rounded_rectangle([R_X1, 130, R_X2, 1408], radius=16, fill=CARD_BG, outline=BORDER, width=2)
    dr.text((L_X1 + 28, 148), "CONNECTORS & EDGE PADS (J1, J2, J3, TP1-TP21 on F.Cu)", font=f_h2, fill=TXT)
    dr.text((R_X1 + 28, 148), "COMPONENT ARCHITECTURE, REGULATORS & JP1 (All SMT on F.Cu)", font=f_h2, fill=TXT)

    top_crop = render_cropped_top()
    BSIZE = 580
    top_sq = top_crop.resize((BSIZE, BSIZE), Image.Resampling.LANCZOS)

    LX0, LY0 = 398, 435
    RX0, RY0 = 1742, 435
    canvas.paste(top_sq, (LX0, LY0), top_sq)
    canvas.paste(top_sq, (RX0, RY0), top_sq)

    def pt_l(xmm: float, ymm: float) -> tuple[int, int]:
        return LX0 + int(round(((xmm - 81.0) / 38.0) * BSIZE)), LY0 + int(round(((ymm - 81.0) / 38.0) * BSIZE))

    def pt_r(xmm: float, ymm: float) -> tuple[int, int]:
        return RX0 + int(round(((xmm - 81.0) / 38.0) * BSIZE)), RY0 + int(round(((ymm - 81.0) / 38.0) * BSIZE))

    def draw_v_badge(x_center: int, y_edge: int, pin_pt: tuple[int, int], board_y0: int, label: str, col: tuple[int, int, int], above: bool, ph: int = 114, pw: int = 24):
        x1 = x_center - pw // 2
        if above:
            y2 = y_edge
            y1 = y2 - ph
            pts = [pin_pt, (pin_pt[0], board_y0 - 16), (x_center, board_y0 - 34), (x_center, y2)] if pin_pt[0] != x_center else [pin_pt, (x_center, y2)]
        else:
            y1 = y_edge
            y2 = y1 + ph
            pts = [pin_pt, (pin_pt[0], board_y0 + BSIZE + 16), (x_center, board_y0 + BSIZE + 34), (x_center, y1)] if pin_pt[0] != x_center else [pin_pt, (x_center, y1)]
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

    # ============== LEFT PANEL: CONNECTORS & EDGE PADS ==============
    # Top row: TP20, TP21, J2 (6P), TP5, TP6 (spread cleanly horizontally above board)
    top_specs = [
        (90.60, 82.50, "TP20: VTX_PWR", C_PWR),
        (93.10, 82.50, "TP21: VTX_GND", C_GND),
        (98.50, 86.40, "J2:6 SBUS (INV)", C_RX),
        (99.50, 86.40, "J2:5 GND",       C_GND),
        (100.50, 86.40, "J2:4 RX1",      C_RX),
        (101.50, 86.40, "J2:3 TX1",      C_TX),
        (102.50, 86.40, "J2:2 GND",      C_GND),
        (103.50, 86.40, "J2:1 VTX_PWR",  C_PWR),
        (107.40, 82.45, "TP5: 5V",       C_PWR),
        (109.80, 82.45, "TP6: GND",      C_GND),
    ]
    for idx, (xm, ym, lbl, col) in enumerate(top_specs):
        bx = LX0 + BSIZE // 2 + int((idx - 4.5) * 32)
        draw_v_badge(bx, LY0 - 48, pt_l(xm, ym), LY0, lbl, col, above=True, ph=136)
    hdr_top = "Top Edge: VTX Heavy Pads (TP20-21), J2 HD VTX (6P) & Aux 5V/GND"
    dr.text((LX0 + BSIZE // 2 - int(dr.textlength(hdr_top, font=f_pill)) // 2, LY0 - 218), hdr_top, font=f_pill, fill=TXT)

    # Bottom row: TP13, TP17, J1 (8P), TP11, TP12
    bot_specs = [
        (89.60, 117.55, "TP13: LED_STRIP", C_TX),
        (92.00, 117.55, "TP17: GND",       C_GND),
        (97.50, 113.60, "J1:1 +BATT (6S)", C_PWR),
        (98.50, 113.60, "J1:2 GND",        C_GND),
        (99.50, 113.60, "J1:3 M1 (PB0)",   C_MTR),
        (100.50, 113.60, "J1:4 M2 (PB1)",  C_MTR),
        (101.50, 113.60, "J1:5 M3 (PB5)",  C_MTR),
        (102.50, 113.60, "J1:6 M4 (PB6)",  C_MTR),
        (103.50, 113.60, "J1:7 CURR (PC1)",C_TX),
        (104.50, 113.60, "J1:8 TLM (RX4)", C_RX),
        (108.00, 117.55, "TP11: BZ+ (5V)", C_PWR),
        (110.40, 117.55, "TP12: BZ- (PB3)",C_I2C),
    ]
    for idx, (xm, ym, lbl, col) in enumerate(bot_specs):
        bx = LX0 + BSIZE // 2 + int((idx - 5.5) * 30)
        draw_v_badge(bx, LY0 + BSIZE + 48, pt_l(xm, ym), LY0, lbl, col, above=False, ph=142)
    hdr_bot = "Bottom Edge: LED Strip, J1 4-in-1 ESC (8P) & Buzzer Pads"
    dr.text((LX0 + BSIZE // 2 - int(dr.textlength(hdr_bot, font=f_pill)) // 2, LY0 + BSIZE + 206), hdr_bot, font=f_pill, fill=TXT)

    # Left edge pads: TP1..TP4, TP14, TP15, TP19
    dr.text((LX0 - 305, LY0 + 18), "RC RX (ELRS) + Aux + SWCLK", font=f_pill, fill=TXT)
    left_specs = [
        (82.45, 89.20, 495, "TP1: 5V (Bench OR)", C_PWR),
        (82.45, 91.30, 540, "TP2: GND",           C_GND),
        (82.45, 93.40, 585, "TP3: TX2 (UART2)",   C_TX),
        (82.45, 95.50, 630, "TP4: RX2 (UART2)",   C_RX),
        (82.45, 105.40, 745, "TP14: TX4 (Spare)", C_TX),
        (82.45, 107.60, 795, "TP15: TX6 (Spare)", C_TX),
        (82.45, 109.80, 845, "TP19: SWCLK (PA14)",C_I2C),
    ]
    for idx, (xm, ym, by, lbl, col) in enumerate(left_specs):
        h_pill(pt_l(xm, ym), LX0 - 44, by, lbl, col, "left", elbow_x=LX0 - 16 - (idx % 3) * 8)

    # Right edge: TP7, TP8, TP10, J3 USB-C, TP9, TP18, Mount
    dr.text((LX0 + BSIZE + 44, LY0 + 18), "GPS + I2C + USB-C + SWDIO", font=f_pill, fill=TXT)
    right_specs = [
        (117.55, 89.40, 495, "TP7: TX3 (GPS)",     C_TX),
        (117.55, 91.60, 545, "TP8: RX3 (GPS)",     C_RX),
        (117.55, 93.80, 595, "TP10: SDA (I2C1)",   C_I2C),
        (114.60, 100.00, 690, "J3: USB Type-C",    C_MTR),
        (117.55, 107.40, 775, "TP9: SCL (I2C1)",   C_I2C),
        (117.55, 109.60, 825, "TP18: SWDIO (PA13)",C_I2C),
        (115.25, 115.25, 905, "4.0mm M3 Grommet",  C_GND),
    ]
    for idx, (xm, ym, by, lbl, col) in enumerate(right_specs):
        h_pill(pt_l(xm, ym), LX0 + BSIZE + 44, by, lbl, col, "right", elbow_x=LX0 + BSIZE + 16 + (idx % 3) * 8)

    # ============== RIGHT PANEL: ICs, POWER TREE & JP1 INSET ==============
    # Above board: clean power/regulator & button callouts
    top_ic_specs = [
        (88.20, 92.80, "L1: 8.2uH 5A 6x6mm",   C_PWR),
        (93.60, 89.20, "JP1: VTX Select",      C_TX),
        (97.20, 89.60, "U6: 3.3V Logic LDO",   C_PWR),
        (102.60, 90.40,"SW1: DFU BOOT0",       C_MTR),
        (106.60, 88.60,"LED1: Status (PC3)",   C_MTR),
        (108.40, 85.40,"U8: 3.3V Gyro LDO",    C_PWR),
    ]
    for idx, (xm, ym, lbl, col) in enumerate(top_ic_specs):
        bx = RX0 + BSIZE // 2 + int((idx - 2.5) * 38)
        draw_v_badge(bx, RY0 - 48, pt_r(xm, ym), RY0, lbl, col, above=True, ph=184)

    # Below board: bottom-bay active silicon & diodes
    bot_ic_specs = [
        (89.20, 106.40, "D3: 5V OR-ing",       C_PWR),
        (92.20, 111.50, "D1: SMBJ28A TVS",     C_PWR),
        (96.80, 108.40, "Y1: 8MHz HSE",        C_MCU),
        (101.20, 108.40,"Q2: SBUS Inverter",   C_RX),
        (105.00, 109.30,"D2: VBUS OR-ing",     C_PWR),
        (109.20, 114.20,"Q1+D4: Beeper+Flyback",C_I2C),
    ]
    for idx, (xm, ym, lbl, col) in enumerate(bot_ic_specs):
        bx = RX0 + BSIZE // 2 + int((idx - 2.5) * 40)
        draw_v_badge(bx, RY0 + BSIZE + 48, pt_r(xm, ym), RY0, lbl, col, above=False, ph=206)

    # Right Panel Left Column (MCU + 60V Buck)
    r_left_specs = [
        (95.10, 85.20, 485, "LED2: 3V3 Power",        C_RX),
        (83.80, 100.40, 560, "D5: B360A 60V Schottky",C_PWR),
        (88.60, 101.20, 635, "U5: TPS54360 60V Buck", C_PWR),
        (98.60, 99.80,  730, "U1: STM32F405RGT6 MCU", C_MCU),
    ]
    for idx, (xm, ym, by, lbl, col) in enumerate(r_left_specs):
        h_pill(pt_r(xm, ym), RX0 - 44, by, lbl, col, "left", elbow_x=RX0 - 16 - idx * 8)

    # Right Panel Right Column (Sensors + ESD + Flash)
    r_right_specs = [
        (112.40, 90.40, 500, "U2: ICM-42688-P (CW0_DEG)", C_MCU),
        (107.20, 95.00, 575, "U4: BMP280 Barometer",      C_MCU),
        (107.40, 100.00, 650,"U7: USBLC6-2SC6 USB ESD",   C_MTR),
        (110.60, 109.20, 735,"U3: W25Q128 16MB Flash",    C_MCU),
    ]
    for idx, (xm, ym, by, lbl, col) in enumerate(r_right_specs):
        h_pill(pt_r(xm, ym), RX0 + BSIZE + 44, by, lbl, col, "right", elbow_x=RX0 + BSIZE + 16 + idx * 8)

    # Clean JP1 Jumper Inset Card in TOP-RIGHT of Right Panel
    jx1, jy1, jx2, jy2 = RX0 + BSIZE + 44, 210, RX0 + BSIZE + 314, 405
    dr.rounded_rectangle([jx1, jy1, jx2, jy2], radius=10, fill=WHITE, outline=C_TX, width=2)
    dr.text((jx1 + 14, jy1 + 12), "JP1: VTX_PWR Select (J2:1)", font=f_pill_sm, fill=TXT)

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

    draw_jumper_icon(jx1 + 18, jy1 + 44, bridge_left=True,  caption="VTX = 5V")
    draw_jumper_icon(jx1 + 146, jy1 + 44, bridge_left=False, caption="VTX = VBAT*")
    dr.text((jx1 + 14, jy1 + 136), "*Default: VBAT (DJI O3/Vista)", font=load_font("segoeui.ttf", 14), fill=LINE_COL)
    dr.text((jx1 + 14, jy1 + 158), "Or solder external BEC to TP20/TP21", font=load_font("segoeui.ttf", 14), fill=LINE_COL)

    # Architecture Summary Card in BOTTOM-RIGHT of Right Panel
    sx1, sy1, sx2, sy2 = RX0 + BSIZE + 44, 835, RX0 + BSIZE + 314, 1020
    dr.rounded_rectangle([sx1, sy1, sx2, sy2], radius=10, fill=WHITE, outline=BORDER, width=2)
    dr.text((sx1 + 14, sy1 + 12), "4-Layer Stackup & PCBA", font=f_pill_sm, fill=TXT)
    f_info = load_font("segoeui.ttf", 15)
    for li, line in enumerate([
        "F.Cu: 100% SMT (80 parts, 0 bottom)",
        "In1.Cu: Solid unbroken GND plane",
        "In2.Cu: Solid unbroken GND plane",
        "B.Cu: Shielded traces (69 GND vias)",
        "Betaflight gyro: CW0_DEG (top)",
        "Motor 4: PB6 (TIM4, DMA1 Str 0)",
    ]):
        dr.text((sx1 + 14, sy1 + 42 + li * 23), line, font=f_info, fill=TXT)

    # Footer notes
    dr.text((L_X1 + 28, 1366), "Note: Thick battery leads connect to the 4-in-1 ESC; J1 uses 1.0mm JST-SH. Bench USB powers logic via D2/D3 without back-feeding +BATT.", font=f_note, fill=(71, 85, 105))
    dr.text((R_X1 + 28, 1366), "Edge pads are 1.25x1.85mm (1.55x2.00mm on TP20/TP21) ENIG. Color key: Red=Power, Black=GND, Orange=TX, Green=RX, Purple=I2C/SWD.", font=f_note, fill=(71, 85, 105))

    OUT_PNG.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(OUT_PNG), format="PNG")
    print(f"Saved {OUT_PNG} ({W}x{H})", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
