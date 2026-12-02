#!/usr/bin/env python3
"""Generate and route the rev 1.1 single-sided 4-layer MiniF405-HD PCB in KiCad 10."""

import json
import math
import pathlib
import re
import subprocess
import sys

import pcbnew

KICAD_ROOT = pathlib.Path(r"C:\Users\HP\AppData\Local\Programs\KiCad\10.0")
FP_DIR = KICAD_ROOT / "share" / "kicad" / "footprints"
KICAD_CLI = KICAD_ROOT / "bin" / "kicad-cli.exe"
FREEROUTING_JAR = pathlib.Path(r"C:\Users\HP\AppData\Local\Temp\freerouting-1.9.0.jar")

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
HW_DIR = ROOT_DIR / "hardware"
NET_PATH = HW_DIR / "MiniF405_HD.net"
PCB_PATH = HW_DIR / "MiniF405_HD.kicad_pcb"
DSN_PATH = HW_DIR / "MiniF405_HD.dsn"
SES_PATH = HW_DIR / "MiniF405_HD.ses"
DRC_PATH = HW_DIR / "drc_report.json"

# 38.0 x 38.0 mm outer outline centered at (100, 100), 30.5 x 30.5 mm M3 grommet holes (4.0 mm drill)
BX1, BY1, BX2, BY2 = 81.00, 81.00, 119.00, 119.00
CORNER_R = 3.75
MOUNT_HOLES = [(84.75, 84.75), (115.25, 84.75), (84.75, 115.25), (115.25, 115.25)]
HOLE_KEEPOUT_R = 3.40


def parse_netlist(net_path: pathlib.Path):
    txt = net_path.read_text(encoding="utf-8")
    comps = {}
    for m in re.finditer(
        r'\(comp\s+\(ref\s+"([^"]+)"\)\s+\(value\s+"([^"]*)"\)\s+\(footprint\s+"([^"]*)"\).*?\(tstamps\s+"([^"]*)"\)',
        txt,
        re.S,
    ):
        comps[m.group(1)] = {
            "value": m.group(2),
            "footprint": m.group(3),
            "path": m.group(4),
        }

    nets = {}
    nets_section = txt[txt.find("(nets") :]
    for nm in re.finditer(r'\(net\s+\(code\s+"(\d+)"\)\s+\(name\s+"([^"]+)"\)(.*?)\n\t\t\)', nets_section, re.S):
        name = nm.group(2)
        body = nm.group(3)
        nodes = re.findall(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)', body)
        nets[name] = nodes
    return comps, nets


def add_rounded_rect_outline(board: pcbnew.BOARD, x1: float, y1: float, x2: float, y2: float, r: float):
    def seg(ax, ay, bx, by):
        s = pcbnew.PCB_SHAPE(board)
        s.SetShape(pcbnew.SHAPE_T_SEGMENT)
        s.SetLayer(pcbnew.Edge_Cuts)
        s.SetWidth(pcbnew.FromMM(0.1))
        s.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(ax), pcbnew.FromMM(ay)))
        s.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(bx), pcbnew.FromMM(by)))
        board.Add(s)

    def arc(cx, cy, sx, sy, ex, ey):
        ang_s = math.atan2(sy - cy, sx - cx)
        ang_e = math.atan2(ey - cy, ex - cx)
        diff = (ang_e - ang_s) % (2 * math.pi)
        ang_m = ang_s - (2 * math.pi - diff) / 2 if diff > math.pi else ang_s + diff / 2
        mx, my = cx + r * math.cos(ang_m), cy + r * math.sin(ang_m)
        a = pcbnew.PCB_SHAPE(board)
        a.SetShape(pcbnew.SHAPE_T_ARC)
        a.SetLayer(pcbnew.Edge_Cuts)
        a.SetWidth(pcbnew.FromMM(0.1))
        a.SetArcGeometry(
            pcbnew.VECTOR2I(pcbnew.FromMM(sx), pcbnew.FromMM(sy)),
            pcbnew.VECTOR2I(pcbnew.FromMM(mx), pcbnew.FromMM(my)),
            pcbnew.VECTOR2I(pcbnew.FromMM(ex), pcbnew.FromMM(ey)),
        )
        board.Add(a)

    seg(x1 + r, y1, x2 - r, y1)
    seg(x2, y1 + r, x2, y2 - r)
    seg(x2 - r, y2, x1 + r, y2)
    seg(x1, y2 - r, x1, y1 + r)
    arc(x1 + r, y1 + r, x1, y1 + r, x1 + r, y1)
    arc(x2 - r, y1 + r, x2 - r, y1, x2, y1 + r)
    arc(x2 - r, y2 - r, x2, y2 - r, x2 - r, y2)
    arc(x1 + r, y2 - r, x1 + r, y2, x1, y2 - r)


def add_silk_text(board: pcbnew.BOARD, text: str, x: float, y: float, layer: int, size: float = 0.85, thick: float = 0.15, rot: float = 0.0, mirror: bool = False):
    t = pcbnew.PCB_TEXT(board)
    t.SetText(text)
    t.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(pcbnew.FromMM(size), pcbnew.FromMM(size)))
    t.SetTextThickness(pcbnew.FromMM(thick))
    t.SetTextAngleDegrees(rot)
    if mirror:
        t.SetMirrored(True)
    board.Add(t)


def add_zone(board: pcbnew.BOARD, net_info: pcbnew.NETINFO_ITEM, layer: int, pts: list[tuple[float, float]], priority: int = 0, full_connect: bool = False, clearance: float = 0.12):
    z = pcbnew.ZONE(board)
    z.SetNet(net_info)
    z.SetLayer(layer)
    z.SetAssignedPriority(priority)
    z.SetMinThickness(pcbnew.FromMM(0.15))
    z.SetLocalClearance(pcbnew.FromMM(clearance))
    if full_connect:
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    else:
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(pcbnew.FromMM(0.20))
        z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.35))
    ol = z.Outline()
    ol.NewOutline()
    for px, py in pts:
        ol.Append(pcbnew.FromMM(px), pcbnew.FromMM(py))
    board.Add(z)
    return z


def add_track_pts(board: pcbnew.BOARD, net_info: pcbnew.NETINFO_ITEM, layer: int, pts: list[tuple[float, float]], width: float, locked: bool = False):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        if math.hypot(x2 - x1, y2 - y1) < 0.01:
            continue
        tr = pcbnew.PCB_TRACK(board)
        tr.SetLayer(layer)
        tr.SetWidth(pcbnew.FromMM(width))
        tr.SetNet(net_info)
        tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(x1), pcbnew.FromMM(y1)))
        tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(x2), pcbnew.FromMM(y2)))
        if locked:
            tr.SetLocked(True)
        board.Add(tr)


def fp_bbox_mm(fp: pcbnew.FOOTPRINT) -> tuple[float, float, float, float]:
    xs, ys = [], []
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        xs.extend([pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetRight())])
        ys.extend([pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetBottom())])
    for gi in fp.GraphicalItems():
        if gi.GetLayer() in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
            bb = gi.GetBoundingBox()
            xs.extend([pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetRight())])
            ys.extend([pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetBottom())])
    if not xs:
        bb = fp.GetBoundingBox(False, False)
        return tuple(pcbnew.ToMM(v) for v in (bb.GetLeft(), bb.GetTop(), bb.GetRight(), bb.GetBottom()))
    return min(xs), min(ys), max(xs), max(ys)


def inside_rounded_board(l: float, t: float, r: float, b: float, margin: float = 0.40) -> bool:
    if l < BX1 + margin or r > BX2 - margin or t < BY1 + margin or b > BY2 - margin:
        return False
    cr = CORNER_R
    corners = [
        (BX1 + cr, BY1 + cr, l, t),
        (BX2 - cr, BY1 + cr, r, t),
        (BX1 + cr, BY2 - cr, l, b),
        (BX2 - cr, BY2 - cr, r, b),
    ]
    for cx, cy, px, py in corners:
        in_x = (px < cx) if cx < 100 else (px > cx)
        in_y = (py < cy) if cy < 100 else (py > cy)
        if in_x and in_y and math.hypot(px - cx, py - cy) > cr - margin:
            return False
    return True


def rect_clear_of_holes(l: float, t: float, r: float, b: float) -> bool:
    for hx, hy in MOUNT_HOLES:
        nx = max(l, min(hx, r))
        ny = max(t, min(hy, b))
        if math.hypot(nx - hx, ny - hy) < HOLE_KEEPOUT_R:
            return False
    return True


def rects_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float], pad: float = 0.10) -> bool:
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def pad_xy(fp_map: dict, ref: str, pnum: str) -> tuple[float, float]:
    for p in fp_map[ref].Pads():
        if p.GetNumber() == str(pnum):
            pos = pcbnew.ToMM(p.GetPosition())
            return pos[0], pos[1]
    raise KeyError(f"Pad {ref}:{pnum} not found")


def main() -> int:
    comps, nets = parse_netlist(NET_PATH)
    print(f"Loaded {len(comps)} components, {len(nets)} nets from {NET_PATH.name}", flush=True)

    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    in1 = board.GetLayerID("In1.Cu")
    in2 = board.GetLayerID("In2.Cu")

    ds = board.GetDesignSettings()
    ds.SetBoardThickness(pcbnew.FromMM(1.6))
    ds.m_TrackMinWidth = pcbnew.FromMM(0.10)
    ds.m_ViasMinSize = pcbnew.FromMM(0.45)
    ds.m_ViasMinDrill = pcbnew.FromMM(0.25)
    ds.m_MinClearance = pcbnew.FromMM(0.10)
    ds.m_HoleClearance = pcbnew.FromMM(0.20)
    ds.m_CopperEdgeClearance = pcbnew.FromMM(0.35)
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetTrackWidth(pcbnew.FromMM(0.11))
    nc.SetClearance(pcbnew.FromMM(0.10))
    nc.SetViaDiameter(pcbnew.FromMM(0.45))
    nc.SetViaDrill(pcbnew.FromMM(0.25))

    tb = board.GetTitleBlock()
    tb.SetTitle("MiniF405-HD rev 1.1 — Single-Sided 4L Digital HD Flight Controller")
    tb.SetRevision("1.1")
    tb.SetDate("2026-11-30")
    tb.SetCompany("Open-Source Hardware (Betaflight / STM32F405 + ICM-42688-P)")

    add_rounded_rect_outline(board, BX1, BY1, BX2, BY2, CORNER_R)

    net_items = {}
    for net_name in nets.keys():
        ni = pcbnew.NETINFO_ITEM(board, net_name)
        board.Add(ni)
        net_items[net_name] = ni

    pin_to_net = {}
    for net_name, nodes in nets.items():
        for ref, pin in nodes:
            pin_to_net[(ref, pin)] = net_name

    # ALL SMT parts strictly on F.Cu (single-sided assembly!)
    fixed_specs = [
        ("H1", 84.75, 84.75, 0, "F", True),
        ("H2", 115.25, 84.75, 0, "F", True),
        ("H3", 84.75, 115.25, 0, "F", True),
        ("H4", 115.25, 115.25, 0, "F", True),

        # Center MCU (x=98.6 clears left buck bay 91.88mm AND U7 at 107.6mm)
        ("U1", 98.6, 99.8, 0, "F", False),

        # Connectors along edges (F.Cu)
        ("J2", 101.0, 84.4, 180, "F", True),   # Top: 6P Digital HD VTX
        ("J1", 101.0, 115.6, 0, "F", True),    # Bottom: 8P 4-in-1 ESC
        ("J3", 114.6, 100.0, 90, "F", True),   # Right: USB-C 16P

        # Inline USB ESD directly behind J3 on F.Cu
        ("U7", 107.4, 100.0, 90, "F", False),

        # Tight 6S Buck Stage (Left bay, F.Cu) — U5 rot=90 puts Pin 8 (SW) facing L1 & D5 cleanly!
        ("D1", 92.2, 111.5, 90, "F", False),   # SMBJ28A vertical next to J1 +BATT pin 1
        ("D5", 83.8, 100.4, 270, "F", False),  # B360A vertical in open TP4..TP14 window
        ("U5", 88.6, 101.2, 90, "F", False),   # TPS54360DDA (pin 8 SW at top-left, pin 2 +BATT at bottom)
        ("L1", 88.2, 92.8, 90, "F", False),    # 8.2uH 5A SWPA6045S 6x6mm

        # Dedicated VTX high-current edge pads + JP1 selector right beside J2
        ("TP20", 90.6, 82.5, 0, "F", False),   # VTX_PWR pad (1.55x2.00mm)
        ("TP21", 93.1, 82.5, 0, "F", False),   # VTX_GND pad (1.55x2.00mm)
        ("JP1",  93.6, 89.2, 90, "F", False),  # Vertical between L1 (91.48) and J2 (96.08)

        # Quiet top-right sensor island (open breakout clearance around ICM-42688-P)
        ("U2", 112.4, 90.4, 0, "F", False),    # ICM-42688-P right-side up on F.Cu!

        # Edge Solder Pads (1.25x1.85mm F.Cu pads, >=0.45mm edge clearance, >=2.15mm pitch -> 0 mask bridges)
        # Left edge (RC ELRS: TP1..TP4 pushed slightly up so D5 clears TP4..TP14 cleanly)
        ("TP1",  82.45, 89.2, 90, "F", False),
        ("TP2",  82.45, 91.3, 90, "F", False),
        ("TP3",  82.45, 93.4, 90, "F", False),
        ("TP4",  82.45, 95.5, 90, "F", False),
        ("TP14", 82.45, 105.4, 90, "F", False),
        ("TP15", 82.45, 107.6, 90, "F", False),
        ("TP19", 82.45, 109.8, 90, "F", False),

        # Top-right & Right GPS/I2C pads (TP5..TP10)
        ("TP5",  107.4, 82.45, 0, "F", False),
        ("TP6",  109.8, 82.45, 0, "F", False),
        ("TP7",  117.55, 89.4, 90, "F", False),
        ("TP8",  117.55, 91.6, 90, "F", False),
        ("TP10", 117.55, 93.8, 90, "F", False),
        ("TP9",  117.55, 107.4, 90, "F", False),

        # Bottom edge Buzzer + LED + SWD pads (TP11..TP13, TP17..TP18)
        ("TP13", 89.6,  117.55, 0, "F", False),
        ("TP17", 92.0,  117.55, 0, "F", False),
        ("TP11", 108.0, 117.55, 0, "F", False),
        ("TP12", 110.4, 117.55, 0, "F", False),
        ("TP18", 117.55, 109.6, 90, "F", False),
    ]

    auto_specs = [
        # Larger ICs, power caps & active blocks placed FIRST
        ("U3",  110.6, 109.2, 0, "F"),
        ("U4",  107.2, 95.0, 0, "F"),
        ("U8",  108.4, 85.4, 0, "F"),
        ("U6",  97.2,  89.6, 0, "F"),
        ("Y1",  96.8,  108.4, 0, "F"),
        ("Q2",  101.2, 108.4, 0, "F"),
        ("SW1", 102.6, 90.4, 0, "F"),
        ("D2",  105.0, 109.3, 90, "F"),
        ("D3",  93.2,  109.2, 90, "F"),
        ("Q1",  109.2, 114.2, 0, "F"),
        ("D4",  108.6, 111.4, 0, "F"),
        ("C1",  85.4,  106.5, 0, "F"),
        ("C4",  88.0,  87.8, 0, "F"),
        ("C5",  91.6,  86.2, 90, "F"),
        ("FB1", 95.0,  92.2, 0, "F"),
        ("C16", 104.2, 92.2, 0, "F"),
        ("LED1", 105.8, 86.2, 90, "F"),
        ("LED2", 97.6,  92.2, 0, "F"),

        # Buck loop passives right around U5 / L1 / D5
        ("C2",  89.6, 106.5, 90, "F"),
        ("C3",  92.4, 92.0, 90, "F"),
        ("R1",  90.8, 106.5, 90, "F"),
        ("R2",  90.6, 86.6, 90, "F"),
        ("R3",  91.6, 89.2, 180, "F"),
        ("R26", 83.8, 109.8, 90, "F"),
        ("C29", 85.4, 109.8, 90, "F"),
        ("C30", 85.4, 104.4, 90, "F"),

        # Dual 3.3V LDO passives right beside U6 and U8
        ("C6",  94.8, 86.2, 0, "F"),
        ("C7",  94.8, 84.4, 0, "F"),
        ("C27", 105.2, 88.2, 0, "F"),
        ("C28", 112.0, 85.6, 90, "F"),

        # Gyro decoupling + 32kHz CLKIN resistor (outside U2 halo, zero traffic jam!)
        ("C21", 115.6, 90.4, 90, "F"),
        ("C22", 115.6, 93.4, 0, "F"),
        ("R11", 112.0, 94.4, 0, "F"),
        ("R22", 109.2, 89.8, 90, "F"),

        # Flash + BMP280 passives right beside U4 and U3
        ("C23", 106.5, 108.2, 90, "F"),
        ("R12", 106.5, 105.4, 180, "F"),
        ("R19", 114.6, 106.2, 90, "F"),
        ("R20", 114.6, 108.8, 90, "F"),
        ("C24", 105.8, 96.6, 0, "F"),
        ("R13", 107.6, 92.4, 180, "F"),
        ("R14", 109.6, 92.4, 180, "F"),
        ("R21", 109.6, 95.6, 180, "F"),

        # USB ESD + CC + VBUS_DETECT passives right beside J3 & U7
        ("C8",  107.5, 102.8, 0, "F"),
        ("R5",  109.6, 104.0, 0, "F"),
        ("R6",  111.6, 104.0, 0, "F"),
        ("R7",  113.6, 104.0, 0, "F"),
        ("R8",  112.4, 111.8, 0, "F"),

        # MCU decoupling, VDDA, BOOT0, LEDs
        ("C9",  93.2, 107.5, 0, "F"),
        ("C10", 93.6, 115.8, 0, "F"),
        ("C11", 91.4, 115.8, 0, "F"),
        ("C12", 89.2, 115.8, 0, "F"),
        ("C13", 89.2, 108.2, 0, "F"),
        ("C14", 100.5, 88.6, 0, "F"),
        ("C15", 102.5, 88.6, 0, "F"),
        ("C17", 107.2, 90.4, 90, "F"),
        ("C18", 107.2, 88.4, 90, "F"),
        ("C19", 95.8, 111.6, 0, "F"),
        ("C20", 106.8, 115.6, 0, "F"),
        ("R9",  94.8, 115.8, 90, "F"),
        ("R10", 106.4, 88.4, 90, "F"),
        ("R4",  95.8,  92.2, 0, "F"),

        # SBUS Inverter + Beeper + ADC passives RIGHT NEXT to Q2 / Q1 / J1 (with clean margins)
        ("R23", 100.5, 111.6, 0, "F"),
        ("R24", 102.5, 111.6, 0, "F"),
        ("R25", 98.5,  111.6, 0, "F"),
        ("R18", 112.2, 113.8, 0, "F"),
        ("R15", 93.2, 113.8, 0, "F"),
        ("R16", 91.2, 113.8, 0, "F"),
        ("C25", 95.2, 113.8, 0, "F"),
        ("R17", 109.8, 110.2, 0, "F"),
        ("C26", 111.8, 110.2, 0, "F"),
    ]

    placed_refs = {s[0] for s in fixed_specs} | {s[0] for s in auto_specs}
    if placed_refs != set(comps.keys()):
        raise RuntimeError(f"Mismatch: missing={set(comps.keys())-placed_refs}, extra={placed_refs-set(comps.keys())}")

    occupied = {"F": [], "B": []}
    fp_map = {}

    def make_fp(ref: str, px: float, py: float, rot: int, side: str) -> pcbnew.FOOTPRINT:
        info = comps[ref]
        lib_name, fp_name = info["footprint"].split(":", 1)
        fp = pcbnew.FootprintLoad(str(FP_DIR / f"{lib_name}.pretty"), fp_name)
        fp.SetFPID(pcbnew.LIB_ID(lib_name, fp_name))
        fp.SetReference(ref)
        fp.SetValue(info["value"])
        p_str = info["path"] if info["path"].startswith("/") else ("/" + info["path"])
        fp.SetPath(pcbnew.KIID_PATH(p_str))
        if ref.startswith("H") or ref.startswith("TP"):
            fp.SetExcludedFromBOM(True)

        fp.Value().SetVisible(False)
        fp.Reference().SetVisible(False)

        board.Add(fp)
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(px), pcbnew.FromMM(py)))
        if side == "B":
            fp.Flip(fp.GetPosition(), False)
        fp.SetOrientationDegrees(rot)

        for pad in fp.Pads():
            # Resize mounting holes to 4.0mm for standard M3 silicone soft-mount grommets
            if ref.startswith("H"):
                pad.SetDrillSize(pcbnew.VECTOR2I(pcbnew.FromMM(4.0), pcbnew.FromMM(4.0)))
                pad.SetSize(pcbnew.VECTOR2I(pcbnew.FromMM(4.0), pcbnew.FromMM(4.0)))
            # Enlarge edge solder pads so hand-soldering wires does not lift copper while clearing 0.35mm edge & solder mask web
            elif ref in {"TP20", "TP21"}:
                pad.SetSize(pcbnew.VECTOR2I(pcbnew.FromMM(1.55), pcbnew.FromMM(2.00)))
            elif ref.startswith("TP"):
                pad.SetSize(pcbnew.VECTOR2I(pcbnew.FromMM(1.25), pcbnew.FromMM(1.85)))
            if ref in {"JP1", "TP20", "TP21"}:
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)

            pnum = pad.GetNumber()
            if pnum == "" and ref == "J3":
                pad.SetNet(net_items["GND"])
            else:
                nname = pin_to_net.get((ref, pnum))
                if nname and nname in net_items:
                    pad.SetNet(net_items[nname])

        if ref.startswith("H"):
            # Adjust mounting-hole courtyard circle slightly above 4.0mm drill
            for gi in fp.GraphicalItems():
                if isinstance(gi, pcbnew.PCB_SHAPE) and gi.GetShape() == pcbnew.SHAPE_T_CIRCLE:
                    gi.SetCenter(fp.GetPosition())
                    gi.SetEnd(pcbnew.VECTOR2I(fp.GetPosition().x + pcbnew.FromMM(3.4), fp.GetPosition().y))
        elif ref.startswith("TP"):
            # Match F_CrtYd tightly to enlarged pad size so edge pads pack cleanly at 2.2mm pitch
            w_mm, h_mm = (1.75, 2.20) if ref in {"TP20", "TP21"} else (1.45, 2.05)
            for gi in list(fp.GraphicalItems()):
                if gi.GetLayer() == pcbnew.F_CrtYd:
                    fp.Remove(gi)
            rect = pcbnew.PCB_SHAPE(fp)
            rect.SetShape(pcbnew.SHAPE_T_RECT)
            rect.SetLayer(pcbnew.F_CrtYd)
            rect.SetWidth(pcbnew.FromMM(0.05))
            pos = fp.GetPosition()
            hw, hh = (pcbnew.FromMM(h_mm / 2) if rot in (90, 270) else pcbnew.FromMM(w_mm / 2)), (pcbnew.FromMM(w_mm / 2) if rot in (90, 270) else pcbnew.FromMM(h_mm / 2))
            rect.SetStart(pcbnew.VECTOR2I(pos.x - hw, pos.y - hh))
            rect.SetEnd(pcbnew.VECTOR2I(pos.x + hw, pos.y + hh))
            fp.Add(rect)

        fp_map[ref] = fp
        return fp

    for ref, px, py, rot, side, allow_edge in fixed_specs:
        fp = make_fp(ref, px, py, rot, side)
        if not ref.startswith("H"):
            bb = fp_bbox_mm(fp)
            if not allow_edge:
                for oref, obb in occupied[side]:
                    if rects_overlap(bb, obb, pad=0.05):
                        print(f"ANCHOR OVERLAP: {ref} vs {oref} on {side}: {bb} vs {obb}", flush=True)
            occupied[side].append((ref, bb))
            # Reserve a clean escape halo around U2 (ICM-42688-P) so no legalized passives wall in its SPI pins!
            if ref == "U2":
                occupied[side].append(("U2_halo", (bb[0] - 0.85, bb[1] - 0.85, bb[2] + 0.85, bb[3] + 0.85)))
    # Reserve tight buck SW switch-loop zone so legalized passives (e.g. R16) never sit over SW pre-route!
    occupied["F"].append(("sw_loop_keepout", (83.0, 95.0, 89.6, 98.8)))

    # Fast single-sided legalizer: compact local offset search + 0.45mm fallback grid
    local_offsets = sorted(
        [(round(ix * 0.4, 2), round(iy * 0.4, 2)) for ix in range(-10, 11) for iy in range(-10, 11)],
        key=lambda p: p[0] * p[0] + p[1] * p[1],
    )
    board_pts = [
        (round(BX1 + 0.6 + ix * 0.45, 2), round(BY1 + 0.6 + iy * 0.45, 2))
        for ix in range(int((BX2 - BX1 - 1.2) / 0.45) + 1)
        for iy in range(int((BY2 - BY1 - 1.2) / 0.45) + 1)
    ]

    for ref, tx, ty, rot, side in auto_specs:
        fp = make_fp(ref, tx, ty, rot, side)
        placed_ok = False
        cand_xy = [(round(tx + dx, 2), round(ty + dy, 2)) for dx, dy in local_offsets]
        cand_xy.extend(sorted(board_pts, key=lambda p: (p[0] - tx) ** 2 + (p[1] - ty) ** 2))
        for cx, cy in cand_xy:
            if not (BX1 + 0.4 <= cx <= BX2 - 0.4 and BY1 + 0.4 <= cy <= BY2 - 0.4):
                continue
            for try_rot in (rot, (rot + 90) % 360):
                fp.SetOrientationDegrees(try_rot)
                fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(cx), pcbnew.FromMM(cy)))
                bb = fp_bbox_mm(fp)
                if not inside_rounded_board(*bb, margin=0.35):
                    continue
                if not rect_clear_of_holes(*bb):
                    continue
                if any(rects_overlap(bb, obb, pad=0.01) for _, obb in occupied["F"]):
                    continue
                occupied["F"].append((ref, bb))
                placed_ok = True
                if abs(cx - tx) > 0.05 or abs(cy - ty) > 0.05 or try_rot != rot:
                    print(f"Legalized {ref}: ({tx},{ty}) -> ({cx},{cy},rot={try_rot})", flush=True)
                break
            if placed_ok:
                break
        if not placed_ok:
            raise RuntimeError(f"Could not place {ref} cleanly on F.Cu!")

    add_silk_text(board, "MiniF405-HD v1.1", 100.0, 91.6, pcbnew.F_SilkS, size=0.85, thick=0.15)
    add_silk_text(board, "ESC 8P", 100.0, 110.2, pcbnew.F_SilkS, size=0.85, thick=0.15)
    add_silk_text(board, "MiniF405-HD v1.1 | Single-Sided F.Cu", 100.0, 100.0, pcbnew.B_SilkS, size=0.85, thick=0.15, mirror=True)

    # Pre-route tight TPS54360DDA buck switch & output loop cleanly outward from U5:8 (zero pin 7/9 clipping!)
    sw_net = next(p.GetNetname() for p in fp_map["U5"].Pads() if p.GetNumber() == "8")
    sw_u5 = pad_xy(fp_map, "U5", "8")
    sw_d5 = pad_xy(fp_map, "D5", "1")
    sw_l1 = pad_xy(fp_map, "L1", "1")
    vout_l1 = pad_xy(fp_map, "L1", "2")
    vout_c4 = pad_xy(fp_map, "C4", "1")
    sw_exit = (sw_u5[0], sw_u5[1] - 1.35)
    add_track_pts(board, net_items[sw_net], pcbnew.F_Cu, [sw_u5, sw_exit], 0.55, locked=True)
    add_track_pts(board, net_items[sw_net], pcbnew.F_Cu, [sw_exit, sw_l1], 1.10, locked=True)
    add_track_pts(board, net_items[sw_net], pcbnew.F_Cu, [sw_exit, sw_d5], 0.90, locked=True)
    add_track_pts(board, net_items["+5V"], pcbnew.F_Cu, [vout_l1, vout_c4], 1.10, locked=True)

    # Pre-fanout odd non-GND U1 pins (-1.10mm) + pin 24 GYRO_INT (-2.10mm) into LQFP-64 hollow center onto B.Cu!
    u1_fp = fp_map["U1"]
    u1_x, u1_y = pcbnew.ToMM(u1_fp.GetPosition())
    fan_count = 0
    for p in u1_fp.Pads():
        pnum_s = p.GetNumber()
        if not pnum_s.isdigit():
            continue
        pn = int(pnum_s)
        nname = p.GetNetname()
        if (pn % 2 == 0 and pn not in (22, 24, 42)) or pn == 17 or not nname or nname == "GND" or nname.startswith("unconnected"):
            continue
        depth = 2.85 if pn in (22, 24, 42) else (1.05 if pn % 4 == 1 else 1.95)
        px, py = pcbnew.ToMM(p.GetPosition())
        dx, dy = px - u1_x, py - u1_y
        if abs(dx) > abs(dy):
            vx = px - (depth if dx > 0 else -depth)
            vy = py
        else:
            vx = px
            vy = py - (depth if dy > 0 else -depth)
        add_track_pts(board, net_items[nname], pcbnew.F_Cu, [(px, py), (vx, vy)], 0.11, locked=True)
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy)))
        v.SetWidth(pcbnew.FromMM(0.45))
        v.SetDrill(pcbnew.FromMM(0.25))
        v.SetNet(net_items[nname])
        v.SetLocked(True)
        board.Add(v)
        fan_count += 1
    # Ensure tight VDDA/VREF decap C14 GND pad always has direct inner-plane access before FreeRouting
    c14_gnd = pad_xy(fp_map, "C14", "2")
    vc14 = pcbnew.PCB_VIA(board)
    vc14.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(c14_gnd[0]), pcbnew.FromMM(c14_gnd[1])))
    vc14.SetWidth(pcbnew.FromMM(0.45))
    vc14.SetDrill(pcbnew.FromMM(0.25))
    vc14.SetNet(net_items["GND"])
    vc14.SetLocked(True)
    board.Add(vc14)
    # Pre-fanout U2:9 (GYRO_CLKIN, +1.15mm right) & U2:1 (SPI1_MISO, -1.15mm left) onto B.Cu so adjacent pins never box them in
    for u2_pnum, u2_net, u2_dx in [("9", "GYRO_CLKIN", 1.15), ("1", "SPI1_MISO", -1.15)]:
        u2_p = pad_xy(fp_map, "U2", u2_pnum)
        u2_v = (u2_p[0] + u2_dx, u2_p[1])
        add_track_pts(board, net_items[u2_net], pcbnew.F_Cu, [u2_p, u2_v], 0.11, locked=True)
        vu2 = pcbnew.PCB_VIA(board)
        vu2.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(u2_v[0]), pcbnew.FromMM(u2_v[1])))
        vu2.SetWidth(pcbnew.FromMM(0.45))
        vu2.SetDrill(pcbnew.FromMM(0.25))
        vu2.SetNet(net_items[u2_net])
        vu2.SetLocked(True)
        board.Add(vu2)
    print(f"Pre-fanned {fan_count} U1 pins + U2:1/9 onto B.Cu", flush=True)

    # Export clean un-zoned board to DSN -> lock BOTH In1.Cu and In2.Cu as solid GND planes!
    pcbnew.SaveBoard(str(PCB_PATH), board)
    if "--place-only" in sys.argv:
        return 0
    if not pcbnew.ExportSpecctraDSN(board, str(DSN_PATH)):
        raise RuntimeError("ExportSpecctraDSN failed!")

    dsn_txt = DSN_PATH.read_text(encoding="utf-8")

    def inset_boundary(m):
        coords = m.group(1).split()
        out_coords = []
        for idx_c in range(0, len(coords), 2):
            bx, by = float(coords[idx_c]), float(coords[idx_c + 1])
            dx, dy = bx - 100000.0, by - (-100000.0)
            dist = math.hypot(dx, dy) or 1.0
            scale = max(0.92, (dist - 620.0) / dist)
            out_coords.append(f"{100000.0 + dx * scale:.1f}")
            out_coords.append(f"{-100000.0 + dy * scale:.1f}")
        return "(boundary\n      (path pcb 0 " + " ".join(out_coords) + ")\n    )"

    dsn_txt = re.sub(r'\(boundary\s*\(path\s+pcb\s+0\s+([^)]+)\)\s*\)', inset_boundary, dsn_txt, count=1)
    dsn_txt = dsn_txt.replace("(layer In1.Cu\n      (type signal)", "(layer In1.Cu\n      (type power)", 1)
    dsn_txt = dsn_txt.replace("(layer In2.Cu\n      (type signal)", "(layer In2.Cu\n      (type power)", 1)

    sw_dsn_tok = f'"{sw_net}"'
    power_nets = ["+BATT", "+5V", "VTX_PWR", sw_dsn_tok]
    usbpwr_nets = ["VBUS", "VCC_5V_LOGIC"]
    logic_nets = ["+3V3", "VDDA_3V3", "VCC_3V3_GYRO"]
    cls_idx = dsn_txt.index("(class kicad_default")
    net_end = dsn_txt.index("  (wiring", cls_idx)
    head, mid, tail = dsn_txt[:cls_idx], dsn_txt[cls_idx:net_end], dsn_txt[net_end:]
    for tok in power_nets + usbpwr_nets + logic_nets + ["GND"]:
        mid = re.sub(rf'(?<=\s){re.escape(tok)}(?=[\s)])', "", mid, count=1)
    # Remove (net GND ...) from (network ...) so FreeRouting never clogs F.Cu/B.Cu with GND tracks (In1.Cu+In2.Cu planes handle GND!)
    mid = re.sub(r'\n\s*\(net\s+GND\b.*?\n\s*\)', "", mid, count=1, flags=re.S)
    mid = mid.replace("(class kicad_default", "(class kicad_default\n      (circuit (use_layer F.Cu B.Cu))\n      (rule (width 110) (clearance 100))", 1)
    extra_classes = (
        f'    (class Power +BATT +5V VTX_PWR {sw_dsn_tok}\n'
        '      (circuit (use_via "Via[0-3]_450:250_um") (use_layer F.Cu B.Cu))\n'
        '      (rule (width 500) (clearance 105))\n'
        '    )\n'
        '    (class UsbPwr VBUS VCC_5V_LOGIC\n'
        '      (circuit (use_via "Via[0-3]_450:250_um") (use_layer F.Cu B.Cu))\n'
        '      (rule (width 350) (clearance 105))\n'
        '    )\n'
        '    (class LogicPwr +3V3 VDDA_3V3 VCC_3V3_GYRO\n'
        '      (circuit (use_via "Via[0-3]_450:250_um") (use_layer F.Cu B.Cu))\n'
        '      (rule (width 200) (clearance 105))\n'
        '    )\n'
        '  )\n'
    )
    mid = re.sub(r'  \)\s*$', extra_classes, mid, count=1)
    dsn_txt = head + mid + tail
    DSN_PATH.write_text(dsn_txt, encoding="utf-8")
    print(f"Exported DSN (In1.Cu + In2.Cu GND planes locked, GND routed via planes; Power=0.50mm+pours): {DSN_PATH}", flush=True)

    if "--import-only" not in sys.argv:
        print("Running FreeRouting 1.9.0 autorouter (-mp 14)...", flush=True)
        if SES_PATH.exists():
            SES_PATH.unlink()
        fr = subprocess.run(
            ["java", "-jar", str(FREEROUTING_JAR), "-de", str(DSN_PATH), "-do", str(SES_PATH), "-mp", "14"],
            timeout=480,
        )
        print(f"FreeRouting exit={fr.returncode}", flush=True)
        if not SES_PATH.exists():
            raise RuntimeError("FreeRouting did not produce .ses file!")

    if not pcbnew.ImportSpecctraSES(board, str(SES_PATH)):
        raise RuntimeError("ImportSpecctraSES failed!")

    # Pour BOTH solid GND inner planes (In1.Cu and In2.Cu) + wide F.Cu Power copper pours
    plane_pts = [(BX1 + 0.45, BY1 + 0.45), (BX2 - 0.45, BY1 + 0.45), (BX2 - 0.45, BY2 - 0.45), (BX1 + 0.45, BY2 - 0.45)]
    add_zone(board, net_items["GND"], in1, plane_pts, priority=0, full_connect=True, clearance=0.11)
    add_zone(board, net_items["GND"], in2, plane_pts, priority=0, full_connect=True, clearance=0.11)

    # Local F.Cu copper pours over high-current power nets (full_connect avoids starved thermals & maximizes ampacity)
    f_pours = [
        ("+5V",     [(85.5, 86.0), (92.6, 86.0), (92.6, 92.8), (85.5, 92.8)], 1),
        (sw_net,    [(83.2, 95.1), (89.3, 95.1), (89.3, 97.4), (83.2, 97.4)], 2),
        ("+BATT",   [(84.0, 104.5), (95.5, 104.5), (95.5, 117.5), (84.0, 117.5)], 1),
        ("VTX_PWR", [(89.6, 81.6), (94.6, 81.6), (94.6, 89.5), (89.6, 89.5)], 1),
    ]
    for znet, zpts, zpri in f_pours:
        add_zone(board, net_items[znet], pcbnew.F_Cu, zpts, priority=zpri, full_connect=True, clearance=0.14)

    pcbnew.ZONE_FILLER(board).Fill(board.Zones())

    # Multi-layer A* cleanup restricted strictly to F.Cu (0) and B.Cu (3) — NEVER In1.Cu or In2.Cu!
    import heapq
    all_layers = [pcbnew.F_Cu, in1, in2, pcbnew.B_Cu]

    def pt_seg_dist(px, py, x1, y1, x2, y2):
        dx, dy = x2 - x1, y2 - y1
        if dx == 0 and dy == 0:
            return math.hypot(px - x1, py - y1)
        t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / (dx * dx + dy * dy)))
        return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))

    def build_obs():
        obs = {l: [] for l in all_layers}
        for fp in board.GetFootprints():
            for p in fp.Pads():
                bb = p.GetBoundingBox()
                if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                    for l in all_layers:
                        obs[l].append(("__NPTH__", pcbnew.ToMM(bb.GetLeft()) - 0.15, pcbnew.ToMM(bb.GetTop()) - 0.15, pcbnew.ToMM(bb.GetRight()) + 0.15, pcbnew.ToMM(bb.GetBottom()) + 0.15))
                    continue
                for l in all_layers:
                    if p.IsOnLayer(l):
                        obs[l].append((p.GetNetname(), pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())))
        for t in board.GetTracks():
            net = t.GetNetname()
            locked = t.IsLocked()
            tx1, ty1 = pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)
            tx2, ty2 = pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y)
            if isinstance(t, pcbnew.PCB_VIA):
                r = pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2.0
                for l in all_layers:
                    obs[l].append((net, tx1 - r, ty1 - r, tx1 + r, ty1 + r))
            else:
                hw = pcbnew.ToMM(t.GetWidth()) / 2.0
                l = t.GetLayer()
                if l in obs:
                    obs[l].append(("seg", net, tx1, ty1, tx2, ty2, hw, locked))
        return obs

    def cluster_endpoints(nname: str, cx: float, cy: float, l0: int, both: bool):
        pts_c = [(cx, cy, l0, both)]
        net_tracks = [t for t in board.GetTracks() if t.GetNetname() == nname]
        # Walk connected track graph of nname to expose attached vias (e.g. U1 inward fanout vias)
        adj = []
        for t in net_tracks:
            p1 = (pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y))
            p2 = (pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y))
            adj.append((isinstance(t, pcbnew.PCB_VIA), p1, p2, t.GetLayer()))
        visited_pts = [(cx, cy)]
        q_c = [(cx, cy)]
        while q_c:
            qx, qy = q_c.pop()
            for is_v, p1, p2, lay in adj:
                if is_v and math.hypot(p1[0] - qx, p1[1] - qy) < 0.08:
                    pts_c.append((p1[0], p1[1], 3, True))
                elif not is_v and (math.hypot(p1[0] - qx, p1[1] - qy) < 0.08 or math.hypot(p2[0] - qx, p2[1] - qy) < 0.08):
                    for ep in (p1, p2):
                        if all(math.hypot(ep[0] - vx, ep[1] - vy) >= 0.08 for vx, vy in visited_pts):
                            visited_pts.append(ep)
                            q_c.append(ep)
                            ep_l = 3 if lay == pcbnew.B_Cu else 0
                            pts_c.append((ep[0], ep[1], ep_l, False))
        # Expose vias first, then all connected branch points (so A* is never trapped on one choked stub)
        vias_only = []
        others = [(cx, cy, l0, both)]
        for pt in pts_c:
            if pt[3]:
                if all(math.hypot(pt[0] - vx, pt[1] - vy) >= 0.08 for vx, vy, _, _ in vias_only):
                    vias_only.append(pt)
            elif all(math.hypot(pt[0] - ox, pt[1] - oy) >= 0.30 for ox, oy, _, _ in others):
                others.append(pt)
        return (vias_only + others)[:16]

    def astar_route_multi(obs, net_name, cands_s, cands_g, trk_w=0.13, allow_rip=False):
        STEP = 0.10
        NX = int(round((BX2 - BX1) / STEP)) + 1
        NY = int(round((BY2 - BY1) / STEP)) + 1
        margin_idx = 5  # keep 0.50mm clear of board perimeter
        via_r = 0.225 + 0.105
        trk_r = trk_w / 2.0 + 0.105
        protected_nets = {"GND", "+BATT", "+5V", "VTX_PWR", sw_net, "OSC_IN", "OSC_OUT"}

        def to_g(x, y):
            return max(0, min(NX - 1, round((x - BX1) / STEP))), max(0, min(NY - 1, round((y - BY1) / STEP)))

        def to_xy(xi, yi):
            return round(BX1 + xi * STEP, 3), round(BY1 + yi * STEP, 3)

        def build_grid(layer_list, rad, include_holes=True):
            blk = bytearray(NX * NY)
            for ix in range(NX):
                for iy in range(NY):
                    if ix < margin_idx or ix >= NX - margin_idx or iy < margin_idx or iy >= NY - margin_idx:
                        blk[ix * NY + iy] = 1
            if include_holes:
                for hx, hy in MOUNT_HOLES:
                    r_h = HOLE_KEEPOUT_R + 0.08
                    x0, x1 = max(0, int((hx - r_h - BX1) / STEP)), min(NX - 1, int((hx + r_h - BX1) / STEP) + 1)
                    y0, y1 = max(0, int((hy - r_h - BY1) / STEP)), min(NY - 1, int((hy + r_h - BY1) / STEP) + 1)
                    for ix in range(x0, x1 + 1):
                        px = BX1 + ix * STEP
                        for iy in range(y0, y1 + 1):
                            if math.hypot(px - hx, BY1 + iy * STEP - hy) < r_h:
                                blk[ix * NY + iy] = 1
            for lay in layer_list:
                for item in obs[lay]:
                    if item[0] == "seg":
                        _, net, x1, y1, x2, y2, hw, is_locked = item
                        if net == net_name:
                            continue
                        val = 1 if (is_locked or not allow_rip or net in protected_nets) else 2
                        rr = hw + rad
                        ix0, ix1 = max(0, int((min(x1, x2) - rr - BX1) / STEP)), min(NX - 1, int((max(x1, x2) + rr - BX1) / STEP) + 1)
                        iy0, iy1 = max(0, int((min(y1, y2) - rr - BY1) / STEP)), min(NY - 1, int((max(y1, y2) + rr - BY1) / STEP) + 1)
                        for ix in range(ix0, ix1 + 1):
                            px = BX1 + ix * STEP
                            for iy in range(iy0, iy1 + 1):
                                if pt_seg_dist(px, BY1 + iy * STEP, x1, y1, x2, y2) < rr:
                                    if blk[ix * NY + iy] != 1:
                                        blk[ix * NY + iy] = val
                    else:
                        net, x1, y1, x2, y2 = item
                        if net == net_name:
                            continue
                        ix0, ix1 = max(0, int((x1 - rad - BX1) / STEP)), min(NX - 1, int((x2 + rad - BX1) / STEP) + 1)
                        iy0, iy1 = max(0, int((y1 - rad - BY1) / STEP)), min(NY - 1, int((y2 + rad - BY1) / STEP) + 1)
                        for ix in range(ix0, ix1 + 1):
                            px = BX1 + ix * STEP
                            nx_p = max(x1, min(px, x2))
                            for iy in range(iy0, iy1 + 1):
                                py = BY1 + iy * STEP
                                ny_p = max(y1, min(py, y2))
                                if math.hypot(px - nx_p, py - ny_p) < rad:
                                    blk[ix * NY + iy] = 1
            return blk

        blk_f = build_grid([pcbnew.F_Cu], trk_r)
        blk_b = build_grid([pcbnew.B_Cu], trk_r)
        blk_v = build_grid([pcbnew.F_Cu, in1, in2, pcbnew.B_Cu], via_r)
        # Keep any new via >= 0.52mm clear of existing vias (including same-net vias) to prevent hole_to_hole warnings
        for t in board.GetTracks():
            if isinstance(t, pcbnew.PCB_VIA):
                vx_e, vy_e = pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)
                ix0, ix1 = max(0, int((vx_e - 0.52 - BX1) / STEP)), min(NX - 1, int((vx_e + 0.52 - BX1) / STEP) + 1)
                iy0, iy1 = max(0, int((vy_e - 0.52 - BY1) / STEP)), min(NY - 1, int((vy_e + 0.52 - BY1) / STEP) + 1)
                for ix in range(ix0, ix1 + 1):
                    px = BX1 + ix * STEP
                    for iy in range(iy0, iy1 + 1):
                        if math.hypot(px - vx_e, BY1 + iy * STEP - vy_e) < 0.52:
                            blk_v[ix * NY + iy] = 1

        def exact_via_clear(x0, y0):
            if not (BX1 + 0.55 <= x0 <= BX2 - 0.55 and BY1 + 0.55 <= y0 <= BY2 - 0.55):
                return False
            if not rect_clear_of_holes(x0 - 0.25, y0 - 0.25, x0 + 0.25, y0 + 0.25):
                return False
            for lay in (pcbnew.F_Cu, pcbnew.B_Cu):
                for item in obs[lay]:
                    if item[0] == "seg":
                        _, net, x1, y1, x2, y2, hw, _ = item
                        if net != net_name and pt_seg_dist(x0, y0, x1, y1, x2, y2) < hw + via_r - 0.003:
                            return False
                    else:
                        net, x1, y1, x2, y2 = item
                        if net != net_name:
                            nx_p, ny_p = max(x1, min(x0, x2)), max(y1, min(y0, y2))
                            if math.hypot(x0 - nx_p, y0 - ny_p) < via_r - 0.003:
                                return False
            return True

        exact_vias = {}
        start_exact = {}
        goal_exact = {}
        pq = []
        prev = {}
        cost = {}
        gx0, gy0 = to_g(cands_g[0][0], cands_g[0][1])

        for cx, cy, cli, cboth in cands_s:
            xi, yi = to_g(cx, cy)
            if exact_via_clear(cx, cy):
                blk_v[xi * NY + yi] = 0
                exact_vias[(xi, yi)] = (cx, cy)
            for li_t in ((0, 3) if cboth else (cli,)):
                tgt = blk_f if li_t == 0 else blk_b
                for dx in range(-2, 3):
                    for dy in range(-2, 3):
                        ix, iy = xi + dx, yi + dy
                        if 0 <= ix < NX and 0 <= iy < NY and math.hypot(BX1 + ix * STEP - cx, BY1 + iy * STEP - cy) < 0.16:
                            tgt[ix * NY + iy] = 0
                st = (li_t, xi, yi)
                start_exact[st] = (cx, cy)
                prev[st] = None
                cost[st] = 0
                heapq.heappush(pq, (abs(gx0 - xi) + abs(gy0 - yi), st))

        goals = set()
        for cx, cy, cli, cboth in cands_g:
            xi, yi = to_g(cx, cy)
            if exact_via_clear(cx, cy):
                blk_v[xi * NY + yi] = 0
                exact_vias[(xi, yi)] = (cx, cy)
            for li_t in ((0, 3) if cboth else (cli,)):
                tgt = blk_f if li_t == 0 else blk_b
                for dx in range(-2, 3):
                    for dy in range(-2, 3):
                        ix, iy = xi + dx, yi + dy
                        if 0 <= ix < NX and 0 <= iy < NY and math.hypot(BX1 + ix * STEP - cx, BY1 + iy * STEP - cy) < 0.16:
                            tgt[ix * NY + iy] = 0
                gt = (li_t, xi, yi)
                goals.add(gt)
                goal_exact[gt] = (cx, cy)

        w_h = 1.65 if allow_rip else 1.85
        iters = 0
        while pq and iters < 600000:
            iters += 1
            _, cur = heapq.heappop(pq)
            if cur in goals:
                path = []
                c = cur
                while c:
                    path.append(c)
                    c = prev[c]
                path.reverse()
                pts = [(path[0][0], *start_exact[path[0]])]
                for i, (li, xi, yi) in enumerate(path):
                    if i == 0 or i == len(path) - 1 or path[i - 1][0] != li or path[i + 1][0] != li or (path[i][1] - path[i - 1][1], path[i][2] - path[i - 1][2]) != (path[i + 1][1] - path[i][1], path[i + 1][2] - path[i][2]):
                        vx_e, vy_e = exact_vias.get((xi, yi), to_xy(xi, yi))
                        pts.append((li, vx_e, vy_e))
                pts.append((cur[0], *goal_exact[cur]))
                return pts
            li, xi, yi = cur
            tgt = blk_f if li == 0 else blk_b
            c_cur = cost[cur]
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                nx, ny = xi + dx, yi + dy
                if 0 <= nx < NX and 0 <= ny < NY:
                    cell = tgt[nx * NY + ny]
                    if cell == 1:
                        continue
                    nxt = (li, nx, ny)
                    nc = c_cur + (10000 if cell == 2 else 1)
                    if nc < cost.get(nxt, 10**9):
                        cost[nxt] = nc
                        prev[nxt] = cur
                        heapq.heappush(pq, (nc + w_h * (abs(nx - gx0) + abs(ny - gy0)), nxt))
            vcell = blk_v[xi * NY + yi]
            if vcell == 0 or (allow_rip and vcell == 2):
                nli = 3 if li == 0 else 0
                nxt = (nli, xi, yi)
                nc = c_cur + (12000 if vcell == 2 else 12)
                if nc < cost.get(nxt, 10**9):
                    cost[nxt] = nc
                    prev[nxt] = cur
                    heapq.heappush(pq, (nc + w_h * (abs(xi - gx0) + abs(yi - gy0)), nxt))
        return None

    def commit_astar_pts(nname, pts, w_used, obs):
        ni = net_items[nname]
        for i in range(len(pts) - 1):
            la, xa, ya = pts[i]
            lb, xb, yb = pts[i + 1]
            if la != lb:
                already = any(isinstance(tv, pcbnew.PCB_VIA) and math.hypot(pcbnew.ToMM(tv.GetPosition().x) - xa, pcbnew.ToMM(tv.GetPosition().y) - ya) < 0.05 for tv in board.GetTracks())
                if not already:
                    v = pcbnew.PCB_VIA(board)
                    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(xa), pcbnew.FromMM(ya)))
                    v.SetWidth(pcbnew.FromMM(0.45))
                    v.SetDrill(pcbnew.FromMM(0.25))
                    v.SetNet(ni)
                    board.Add(v)
                    for lay in all_layers:
                        obs[lay].append((nname, xa - 0.225, ya - 0.225, xa + 0.225, ya + 0.225))
            elif math.hypot(xb - xa, yb - ya) >= 0.005:
                tr = pcbnew.PCB_TRACK(board)
                tr.SetLayer(all_layers[la])
                tr.SetWidth(pcbnew.FromMM(w_used))
                tr.SetNet(ni)
                tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(xa), pcbnew.FromMM(ya)))
                tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(xb), pcbnew.FromMM(yb)))
                board.Add(tr)
                obs[all_layers[la]].append(("seg", nname, xa, ya, xb, yb, w_used / 2.0, False))

    def count_crossing_tracks(pts, trk_w, my_net):
        def ccw_r(ax, ay, bx, by, cx, cy):
            return (cy - ay) * (bx - ax) > (by - ay) * (cx - ax)
        def s_dist(ax, ay, bx, by, cx, cy, dx, dy):
            if ccw_r(ax, ay, cx, cy, dx, dy) != ccw_r(bx, by, cx, cy, dx, dy) and ccw_r(ax, ay, bx, by, cx, cy) != ccw_r(ax, ay, bx, by, dx, dy):
                return 0.0
            return min(pt_seg_dist(ax, ay, cx, cy, dx, dy), pt_seg_dist(bx, by, cx, cy, dx, dy), pt_seg_dist(cx, cy, ax, ay, bx, by), pt_seg_dist(dx, dy, ax, ay, bx, by))
        hits = []
        for t in list(board.GetTracks()):
            if isinstance(t, pcbnew.PCB_VIA) or t.IsLocked() or t.GetNetname() == my_net:
                continue
            tl = t.GetLayer()
            tx1, ty1 = pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y)
            tx2, ty2 = pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y)
            need = pcbnew.ToMM(t.GetWidth()) / 2.0 + trk_w / 2.0 + 0.11
            v_need = pcbnew.ToMM(t.GetWidth()) / 2.0 + 0.225 + 0.11
            for i in range(len(pts) - 1):
                la, xa, ya = pts[i]
                lb, xb, yb = pts[i + 1]
                if la != lb:
                    if pt_seg_dist(xa, ya, tx1, ty1, tx2, ty2) < v_need:
                        hits.append(t); break
                elif all_layers[la] == tl and s_dist(xa, ya, xb, yb, tx1, ty1, tx2, ty2) < need:
                    hits.append(t); break
        return hits

    def expand_clean_chains(hit_tracks):
        """Expand intersecting unlocked tracks into full point-to-point branches between pads/vias so no dangling stubs block A*."""
        anchors = set()
        for fp in board.GetFootprints():
            for p in fp.Pads():
                pos = pcbnew.ToMM(p.GetPosition())
                anchors.add((round(pos[0], 3), round(pos[1], 3)))
        for tr in board.GetTracks():
            if isinstance(tr, pcbnew.PCB_VIA):
                pos = pcbnew.ToMM(tr.GetPosition())
                anchors.add((round(pos[0], 3), round(pos[1], 3)))
        def is_anchor(pt):
            if any(math.hypot(pt[0] - ax, pt[1] - ay) < 0.04 for ax, ay in anchors):
                return True
            deg = 0
            for tr in all_free:
                tp1 = (pcbnew.ToMM(tr.GetStart().x), pcbnew.ToMM(tr.GetStart().y))
                tp2 = (pcbnew.ToMM(tr.GetEnd().x), pcbnew.ToMM(tr.GetEnd().y))
                if math.hypot(pt[0] - tp1[0], pt[1] - tp1[1]) < 0.04 or math.hypot(pt[0] - tp2[0], pt[1] - tp2[1]) < 0.04:
                    deg += 1
            return deg >= 3
        all_free = [tr for tr in board.GetTracks() if not isinstance(tr, pcbnew.PCB_VIA) and not tr.IsLocked()]
        removed = set()
        q = list(hit_tracks)
        while q:
            cur = q.pop()
            uid = cur.m_Uuid.AsString()
            if uid in removed:
                continue
            removed.add(uid)
            cnet = cur.GetNetname()
            clay = cur.GetLayer()
            p1 = (pcbnew.ToMM(cur.GetStart().x), pcbnew.ToMM(cur.GetStart().y))
            p2 = (pcbnew.ToMM(cur.GetEnd().x), pcbnew.ToMM(cur.GetEnd().y))
            for ep in (p1, p2):
                if is_anchor(ep):
                    continue
                for oth in all_free:
                    if oth.m_Uuid.AsString() not in removed and oth.GetNetname() == cnet and oth.GetLayer() == clay:
                        op1 = (pcbnew.ToMM(oth.GetStart().x), pcbnew.ToMM(oth.GetStart().y))
                        op2 = (pcbnew.ToMM(oth.GetEnd().x), pcbnew.ToMM(oth.GetEnd().y))
                        if math.hypot(ep[0] - op1[0], ep[1] - op1[1]) < 0.04 or math.hypot(ep[0] - op2[0], ep[1] - op2[1]) < 0.04:
                            q.append(oth)
        return [tr for tr in all_free if tr.m_Uuid.AsString() in removed]

    ripped_history = set()
    for _pass in range(18):
        pcbnew.ZONE_FILLER(board).Fill(board.Zones())
        pcbnew.SaveBoard(str(PCB_PATH), board)
        subprocess.run([str(KICAD_CLI), "pcb", "drc", "--format", "json", "-o", str(DRC_PATH), str(PCB_PATH)], capture_output=True)
        unconns = json.loads(DRC_PATH.read_text(encoding="utf-8")).get("unconnected_items", [])
        if _pass < 7:
            sig_unconns = [u for u in unconns if "[GND]" not in str(u)]
            if sig_unconns:
                unconns = sig_unconns
        if not unconns:
            break
        print(f"A* cleanup pass {_pass + 1}: {len(unconns)} unconnected items...", flush=True)
        obs = build_obs()
        routed_any = False
        for u in unconns:
            items = u.get("items", [])
            if len(items) < 2:
                continue
            d1, p1 = items[0].get("description", ""), items[0].get("pos", {})
            d2, p2 = items[1].get("description", ""), items[1].get("pos", {})
            m_net = re.search(r"\[([^\]]+)\]", d1)
            if not m_net:
                continue
            nname = m_net.group(1)
            if nname not in net_items and nname.replace("/", "{slash}") in net_items:
                nname = nname.replace("/", "{slash}")
            sb = ("Via" in d1 or "PTH" in d1)
            gb = ("Via" in d2 or "PTH" in d2)
            l1 = 3 if "B.Cu" in d1 else 0
            l2 = 3 if "B.Cu" in d2 else 0
            pref_w = (
                0.50 if nname in {"+BATT", "+5V", "VTX_PWR", sw_net}
                else (0.35 if nname in {"VBUS", "VCC_5V_LOGIC"} else (0.20 if nname in {"+3V3", "VDDA_3V3", "VCC_3V3_GYRO", "GND"} else 0.11))
            )
            cands_s = cluster_endpoints(nname, p1["x"], p1["y"], l1, sb)
            cands_g = cluster_endpoints(nname, p2["x"], p2["y"], l2, gb)
            w_used = pref_w
            pts = astar_route_multi(obs, nname, cands_s, cands_g, trk_w=w_used)
            if pts is None and pref_w > 0.11:
                w_used = 0.11
                pts = astar_route_multi(obs, nname, cands_s, cands_g, trk_w=0.11)
            if pts:
                commit_astar_pts(nname, pts, w_used, obs)
                routed_any = True
                print(f"  Routed {nname} ({w_used:.2f}mm): ({pts[0][1]:.2f},{pts[0][2]:.2f}) -> ({pts[-1][1]:.2f},{pts[-1][2]:.2f})", flush=True)
        if not routed_any:
            if _pass >= 12:
                break
            best_rip = None
            for u in unconns:
                items = u.get("items", [])
                if len(items) < 2: continue
                d1, p1 = items[0].get("description", ""), items[0].get("pos", {})
                d2, p2 = items[1].get("description", ""), items[1].get("pos", {})
                m_net = re.search(r"\[([^\]]+)\]", d1)
                if not m_net: continue
                nname = m_net.group(1)
                if nname not in net_items and nname.replace("/", "{slash}") in net_items:
                    nname = nname.replace("/", "{slash}")
                if nname in ripped_history: continue
                sb, gb = ("Via" in d1 or "PTH" in d1), ("Via" in d2 or "PTH" in d2)
                l1, l2 = (3 if "B.Cu" in d1 else 0), (3 if "B.Cu" in d2 else 0)
                cands_s = cluster_endpoints(nname, p1["x"], p1["y"], l1, sb)
                cands_g = cluster_endpoints(nname, p2["x"], p2["y"], l2, gb)
                pts = astar_route_multi(obs, nname, cands_s, cands_g, trk_w=0.11, allow_rip=True)
                if pts:
                    hits = expand_clean_chains(count_crossing_tracks(pts, 0.11, nname))
                    vnets = len({t.GetNetname() for t in hits})
                    if 0 < len(hits) <= 42 and vnets <= 4 and (best_rip is None or (vnets, len(hits)) < (best_rip[3], len(best_rip[0]))):
                        best_rip = (hits, nname, pts, vnets)
            if not best_rip:
                break
            hits, nname, pts, vnets = best_rip
            for t in hits:
                board.Remove(t)
            ripped_history.add(nname)
            obs = build_obs()
            commit_astar_pts(nname, pts, 0.11, obs)
            print(f"  Clean rip-up & routed {nname} (removed {len(hits)} branch segments)", flush=True)

    def stitch_gnd_pads():
        existing_vias = []
        existing_segs = {pcbnew.F_Cu: [], pcbnew.B_Cu: []}
        for t in board.GetTracks():
            if isinstance(t, pcbnew.PCB_VIA):
                existing_vias.append((pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y), t.GetNetname()))
            elif t.GetLayer() in existing_segs:
                existing_segs[t.GetLayer()].append((
                    t.GetNetname(), pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y),
                    pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y), pcbnew.ToMM(t.GetWidth()) / 2.0,
                ))

        non_gnd_pads = []
        gnd_pads = []
        for fp in board.GetFootprints():
            for p in fp.Pads():
                bb = p.GetBoundingBox()
                if p.GetNetname() != "GND":
                    non_gnd_pads.append((p.GetNetname(), pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()), p.IsOnLayer(pcbnew.F_Cu), p.IsOnLayer(pcbnew.B_Cu)))
                elif p.GetAttribute() not in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                    pos = pcbnew.ToMM(p.GetPosition())
                    gnd_pads.append((pos[0], pos[1], p.IsOnLayer(pcbnew.F_Cu)))

        def pt_seg(px0, py0, x1, y1, x2, y2):
            dx, dy = x2 - x1, y2 - y1
            if dx == 0 and dy == 0:
                return math.hypot(px0 - x1, py0 - y1)
            tt = max(0.0, min(1.0, ((px0 - x1) * dx + (py0 - y1) * dy) / (dx * dx + dy * dy)))
            return math.hypot(px0 - (x1 + tt * dx), py0 - (y1 + tt * dy))

        def ccw(ax, ay, bx, by, cx, cy):
            return (cy - ay) * (bx - ax) > (by - ay) * (cx - ax)

        def seg_seg(ax, ay, bx, by, cx, cy, dx, dy):
            if ccw(ax, ay, cx, cy, dx, dy) != ccw(bx, by, cx, cy, dx, dy) and ccw(ax, ay, bx, by, cx, cy) != ccw(ax, ay, bx, by, dx, dy):
                return 0.0
            return min(pt_seg(ax, ay, cx, cy, dx, dy), pt_seg(bx, by, cx, cy, dx, dy), pt_seg(cx, cy, ax, ay, bx, by), pt_seg(dx, dy, ax, ay, bx, by))

        def seg_clear(x1, y1, x2, y2, on_f):
            lay = pcbnew.F_Cu if on_f else pcbnew.B_Cu
            hw_gnd = 0.10
            steps = max(4, int(math.hypot(x2 - x1, y2 - y1) / 0.10) + 1)
            for k in range(steps + 1):
                t = k / steps
                sx0, sy0 = x1 + t * (x2 - x1), y1 + t * (y2 - y1)
                for _, l, top, r, bot, pf, pb in non_gnd_pads:
                    if (on_f and not pf) or (not on_f and not pb):
                        continue
                    nx, ny = max(l, min(sx0, r)), max(top, min(sy0, bot))
                    if math.hypot(sx0 - nx, sy0 - ny) < hw_gnd + 0.12:
                        return False
            for _, x3, y3, x4, y4, hw in (s for s in existing_segs[lay] if s[0] != "GND"):
                if seg_seg(x1, y1, x2, y2, x3, y3, x4, y4) < hw + hw_gnd + 0.12:
                    return False
            for ovx, ovy, ovnet in existing_vias:
                if ovnet != "GND" and pt_seg(ovx, ovy, x1, y1, x2, y2) < 0.225 + hw_gnd + 0.12:
                    return False
            return True

        gnd_vias = [(ovx, ovy) for ovx, ovy, ovnet in existing_vias if ovnet == "GND"]
        added_vias = 0
        for px, py, on_f in gnd_pads:
            for dist in (0.0, 0.55, 0.78, 1.02, 1.32, 1.65):
                angs = (0.0,) if dist == 0 else tuple(k * math.pi / 8 for k in range(16))
                placed_v = False
                for a in angs:
                    vx, vy = round(px + dist * math.cos(a), 3), round(py + dist * math.sin(a), 3)
                    if not (BX1 + 0.65 <= vx <= BX2 - 0.65 and BY1 + 0.65 <= vy <= BY2 - 0.65):
                        continue
                    if not rect_clear_of_holes(vx - 0.25, vy - 0.25, vx + 0.25, vy + 0.25):
                        continue
                    reuse_v = next(((ox, oy) for ox, oy in gnd_vias if math.hypot(vx - ox, vy - oy) < 0.08), None)
                    if reuse_v is None and any(math.hypot(vx - ox, vy - oy) < 0.58 for ox, oy in gnd_vias):
                        continue
                    if any(ovnet != "GND" and math.hypot(vx - ovx, vy - ovy) < 0.62 for ovx, ovy, ovnet in existing_vias):
                        continue
                    ok_pad = True
                    for _, l, t, r, bot, pf, pb in non_gnd_pads:
                        nx, ny = max(l, min(vx, r)), max(t, min(vy, bot))
                        if math.hypot(vx - nx, vy - ny) < 0.36:
                            ok_pad = False
                            break
                    if not ok_pad:
                        continue
                    if any(net != "GND" and pt_seg(vx, vy, x1, y1, x2, y2) < hw + 0.36 for segs in existing_segs.values() for net, x1, y1, x2, y2, hw in segs):
                        continue
                    if dist > 0.02 and not seg_clear(px, py, vx, vy, on_f):
                        continue
                    if reuse_v is None:
                        v = pcbnew.PCB_VIA(board)
                        v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy)))
                        v.SetWidth(pcbnew.FromMM(0.45))
                        v.SetDrill(pcbnew.FromMM(0.25))
                        v.SetNet(net_items["GND"])
                        board.Add(v)
                        gnd_vias.append((vx, vy))
                        added_vias += 1
                    if dist > 0.02:
                        add_track_pts(board, net_items["GND"], pcbnew.F_Cu if on_f else pcbnew.B_Cu, [(px, py), (vx, vy)], 0.20)
                        existing_segs[pcbnew.F_Cu if on_f else pcbnew.B_Cu].append(("GND", px, py, vx, vy, 0.10))
                    placed_v = True
                    break
                if placed_v:
                    break
        print(f"Added {added_vias} direct GND vias into dual GND planes", flush=True)

    stitch_gnd_pads()
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    # Final A* pass for any GND pads that couldn't straight-line stitch
    pcbnew.SaveBoard(str(PCB_PATH), board)
    subprocess.run([str(KICAD_CLI), "pcb", "drc", "--format", "json", "-o", str(DRC_PATH), str(PCB_PATH)], capture_output=True)
    rem_gnd = json.loads(DRC_PATH.read_text(encoding="utf-8")).get("unconnected_items", [])
    if rem_gnd:
        print(f"Final A* cleanup after GND stitch: {len(rem_gnd)} items...", flush=True)
        obs = build_obs()
        for u in rem_gnd:
            items = u.get("items", [])
            if len(items) < 2: continue
            d1, p1 = items[0].get("description", ""), items[0].get("pos", {})
            d2, p2 = items[1].get("description", ""), items[1].get("pos", {})
            m_net = re.search(r"\[([^\]]+)\]", d1)
            if not m_net: continue
            nname = m_net.group(1)
            if nname not in net_items and nname.replace("/", "{slash}") in net_items:
                nname = nname.replace("/", "{slash}")
            sb = ("Via" in d1 or "PTH" in d1)
            gb = ("Via" in d2 or "PTH" in d2)
            l1, l2 = (3 if "B.Cu" in d1 else 0), (3 if "B.Cu" in d2 else 0)
            cands_s = cluster_endpoints(nname, p1["x"], p1["y"], l1, sb)
            cands_g = cluster_endpoints(nname, p2["x"], p2["y"], l2, gb)
            pts = astar_route_multi(obs, nname, cands_s, cands_g, trk_w=0.13)
            if pts:
                commit_astar_pts(nname, pts, 0.13, obs)
                print(f"  Post-stitch routed {nname}: ({pts[0][1]:.2f},{pts[0][2]:.2f}) -> ({pts[-1][1]:.2f},{pts[-1][2]:.2f})", flush=True)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())
    pcbnew.SaveBoard(str(PCB_PATH), board)

    pcb_txt = PCB_PATH.read_text(encoding="utf-8")
    pcb_txt = pcb_txt.replace(
        "USB_C_Receptacle_HRO_TYPE-C-31-M-12.step",
        "USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal.step",
    ).replace(
        "HTSOP-8-1EP_3.9x4.9mm_Pitch1.27mm",
        "HTSOP-8-1EP_3.9x4.9mm_P1.27mm",
    )
    if "(stackup" not in pcb_txt and "(pcbplotparams" in pcb_txt:
        stackup_block = (
            '\t\t(stackup\n'
            '\t\t\t(layer "F.SilkS" (type "Top Silk Screen") (color "White"))\n'
            '\t\t\t(layer "F.Paste" (type "Top Solder Paste"))\n'
            '\t\t\t(layer "F.Mask" (type "Top Solder Mask") (color "#161618") (thickness 0.01))\n'
            '\t\t\t(layer "F.Cu" (type "copper") (thickness 0.035))\n'
            '\t\t\t(layer "dielectric 1" (type "prepreg") (thickness 0.21) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))\n'
            '\t\t\t(layer "In1.Cu" (type "copper") (thickness 0.0152))\n'
            '\t\t\t(layer "dielectric 2" (type "core") (thickness 1.065) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))\n'
            '\t\t\t(layer "In2.Cu" (type "copper") (thickness 0.0152))\n'
            '\t\t\t(layer "dielectric 3" (type "prepreg") (thickness 0.21) (material "FR4") (epsilon_r 4.5) (loss_tangent 0.02))\n'
            '\t\t\t(layer "B.Cu" (type "copper") (thickness 0.035))\n'
            '\t\t\t(layer "B.Mask" (type "Bottom Solder Mask") (color "#161618") (thickness 0.01))\n'
            '\t\t\t(layer "B.Paste" (type "Bottom Solder Paste"))\n'
            '\t\t\t(layer "B.SilkS" (type "Bottom Silk Screen") (color "White"))\n'
            '\t\t\t(copper_finish "ENIG")\n'
            '\t\t\t(dielectric_constraints no)\n'
            '\t\t)\n'
            '\t\t(pcbplotparams'
        )
        pcb_txt = pcb_txt.replace("\t\t(pcbplotparams", stackup_block, 1)
    PCB_PATH.write_text(pcb_txt, encoding="utf-8")
    print(f"Saved rev 1.1 board: {PCB_PATH}", flush=True)

    drc = subprocess.run(
        [str(KICAD_CLI), "pcb", "drc", "--schematic-parity", "--severity-all", "--format", "json", "-o", str(DRC_PATH), str(PCB_PATH)],
        capture_output=True,
        text=True,
    )
    print(f"DRC exit={drc.returncode}", flush=True)
    data = json.loads(DRC_PATH.read_text(encoding="utf-8"))
    v_list = data.get("violations", [])
    u_list = data.get("unconnected_items", [])
    p_list = data.get("schematic_parity", [])
    err_list = [x for x in v_list + p_list if x.get("severity") == "error"]
    warn_list = [x for x in v_list + p_list if x.get("severity") == "warning"]
    print(f"DRC Summary: {len(err_list)} errors, {len(warn_list)} warnings, {len(u_list)} unconnected", flush=True)
    for item in (err_list + u_list + warn_list[:15]):
        print(" ", item.get("severity", "?"), item.get("type", "?"), ":", item.get("description", ""), flush=True)
    return 1 if (err_list or u_list) else 0


if __name__ == "__main__":
    sys.exit(main())
