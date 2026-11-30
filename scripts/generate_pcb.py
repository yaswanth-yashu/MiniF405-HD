#!/usr/bin/env python3
"""Generate and route the 4-layer 20x20mm MiniF405-HD PCB in KiCad 10."""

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

# 30.5 x 30.5 mm outer outline centered at (100, 100), 20x20mm M3 holes at +-10mm
BX1, BY1, BX2, BY2 = 84.75, 84.75, 115.25, 115.25
CORNER_R = 3.0
MOUNT_HOLES = [(90.0, 90.0), (110.0, 90.0), (90.0, 110.0), (110.0, 110.0)]
HOLE_KEEPOUT_R = 3.55  # MountingHole_3.2mm_M3 CrtYd radius is 3.475mm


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


def add_zone(board: pcbnew.BOARD, net_info: pcbnew.NETINFO_ITEM, layer: int, pts: list[tuple[float, float]], priority: int = 0):
    z = pcbnew.ZONE(board)
    z.SetNet(net_info)
    z.SetLayer(layer)
    z.SetAssignedPriority(priority)
    z.SetMinThickness(pcbnew.FromMM(0.10))
    z.SetLocalClearance(pcbnew.FromMM(0.10))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(pcbnew.FromMM(0.2))
    z.SetThermalReliefSpokeWidth(pcbnew.FromMM(0.28))
    ol = z.Outline()
    ol.NewOutline()
    for px, py in pts:
        ol.Append(pcbnew.FromMM(px), pcbnew.FromMM(py))
    board.Add(z)
    return z


def fp_bbox_mm(fp: pcbnew.FOOTPRINT) -> tuple[float, float, float, float]:
    """Return tight bounding box covering all pads and courtyard."""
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


def fp_has_through_hole(fp: pcbnew.FOOTPRINT) -> bool:
    return any(p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH) for p in fp.Pads())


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


def rects_overlap(a: tuple[float, float, float, float], b: tuple[float, float, float, float], pad: float = 0.08) -> bool:
    return not (a[2] + pad <= b[0] or b[2] + pad <= a[0] or a[3] + pad <= b[1] or b[3] + pad <= a[1])


def main() -> int:
    comps, nets = parse_netlist(NET_PATH)
    print(f"Loaded {len(comps)} components, {len(nets)} nets from {NET_PATH.name}", flush=True)

    board = pcbnew.BOARD()
    board.SetCopperLayerCount(4)
    in1 = board.GetLayerID("In1.Cu")
    in2 = board.GetLayerID("In2.Cu")

    ds = board.GetDesignSettings()
    ds.SetBoardThickness(pcbnew.FromMM(1.6))
    ds.m_TrackMinWidth = pcbnew.FromMM(0.11)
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
    tb.SetTitle("MiniF405-HD — 20x20mm Drone Flight Controller")
    tb.SetRevision("1.0")
    tb.SetDate("2026-11-29")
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

    # Anchors placed first at exact mechanical/functional locations
    fixed_specs = [
        ("H1", 90.0, 90.0, 0, "F", True),
        ("H2", 110.0, 90.0, 0, "F", True),
        ("H3", 90.0, 110.0, 0, "F", True),
        ("H4", 110.0, 110.0, 0, "F", True),

        # Top (F.Cu) Anchors
        ("U1", 98.3, 99.8, 0, "F", False),
        ("J2", 100.0, 88.1, 180, "F", True),
        ("J1", 100.0, 111.9, 0, "F", True),
        ("J3", 110.8, 100.0, 90, "F", True),
        ("L1", 88.0, 96.2, 90, "F", False),
        ("U5", 88.0, 100.8, 270, "F", False),

        # Bottom (B.Cu) Anchors & Edge Solder Pads (1.0x1.0mm pads at 2.12mm pitch -> 2.05mm CrtYd fits cleanly!)
        ("U2", 100.0, 100.0, 0, "B", False),
        ("U3", 100.0, 93.8, 0, "B", False),
        ("D1", 96.0, 106.8, 0, "B", False),

        # Top edge B.Cu pads: 6 pads from x=94.7 to 105.3 (2.12mm pitch, clear of H1/H2 93.55..106.45)
        ("TP1", 94.70, 86.2, 0, "B", False),
        ("TP2", 96.82, 86.2, 0, "B", False),
        ("TP3", 98.94, 86.2, 0, "B", False),
        ("TP4", 101.06, 86.2, 0, "B", False),
        ("TP14", 103.18, 86.2, 0, "B", False),
        ("TP15", 105.30, 86.2, 0, "B", False),

        # Left edge B.Cu pads: 6 pads from y=94.7 to 105.3 (at x=86.50 so routing stays well inside edge clearance)
        ("TP5", 86.50, 94.70, 0, "B", False),
        ("TP6", 86.50, 96.82, 0, "B", False),
        ("TP7", 86.50, 98.94, 0, "B", False),
        ("TP8", 86.50, 101.06, 0, "B", False),
        ("TP9", 86.50, 103.18, 0, "B", False),
        ("TP10", 86.50, 105.30, 0, "B", False),

        # Bottom edge B.Cu pads: 6 pads from x=94.7 to 105.3 (plus TP19 at 105.3, TP11..13 + TP16..18)
        ("TP11", 94.70, 113.8, 0, "B", False),
        ("TP12", 96.82, 113.8, 0, "B", False),
        ("TP13", 98.94, 113.8, 0, "B", False),
        ("TP16", 101.06, 113.8, 0, "B", False),
        ("TP17", 103.18, 113.8, 0, "B", False),
        ("TP18", 105.30, 113.8, 0, "B", False),
        ("TP19", 105.30, 111.5, 0, "B", False),
    ]

    auto_specs = [
        ("U6", 90.0, 106.5, 0, "B"),
        ("U4", 103.5, 107.2, 0, "B"),
        ("U7", 104.8, 92.6, 0, "B"),
        ("Y1", 94.0, 94.5, 0, "B"),
        ("Q1", 105.0, 93.8, 0, "B"),
        ("JP1", 101.5, 89.2, 0, "B"),
        ("D2", 103.0, 105.5, 90, "B"),
        ("SW1", 102.5, 108.5, 0, "B"),
        ("LED1", 93.8, 89.5, 90, "F"),
        ("LED2", 106.2, 89.5, 90, "F"),
        ("C4", 86.2, 92.5, 90, "F"),
        ("C5", 93.2, 92.2, 0, "F"),
        ("C3", 90.8, 99.5, 90, "F"),
        ("R1", 90.8, 102.0, 90, "F"),
        ("R2", 90.8, 96.2, 90, "F"),
        ("R3", 90.8, 94.2, 90, "F"),
        ("C6", 90.8, 104.8, 90, "F"),
        ("C7", 90.8, 106.8, 90, "F"),
        ("C1", 89.5, 108.5, 0, "B"),
        ("C2", 93.5, 109.2, 0, "F"),

        # B.Cu passives
        ("C8", 103.5, 102.8, 0, "B"),
        ("R5", 104.8, 97.5, 90, "B"),
        ("R6", 104.8, 102.5, 90, "B"),
        ("R7", 106.5, 94.5, 90, "B"),
        ("R8", 108.2, 94.5, 90, "B"),
        ("C9", 93.2, 92.0, 0, "B"),
        ("C10", 96.2, 92.0, 0, "B"),
        ("C11", 96.0, 103.0, 0, "B"),
        ("C12", 98.2, 103.0, 0, "B"),
        ("C13", 94.0, 103.0, 0, "B"),
        ("FB1", 91.5, 98.0, 90, "B"),
        ("C14", 91.5, 100.5, 90, "B"),
        ("C15", 91.5, 102.5, 90, "B"),
        ("C16", 103.0, 97.5, 90, "B"),
        ("C17", 103.0, 99.8, 90, "B"),
        ("C18", 103.0, 101.8, 90, "B"),
        ("C19", 101.8, 103.2, 0, "B"),
        ("C20", 100.0, 103.2, 0, "B"),
        ("C21", 98.6, 97.4, 0, "B"),
        ("C22", 101.4, 97.4, 0, "B"),
        ("R11", 98.5, 103.2, 0, "B"),
        ("C23", 103.5, 91.8, 0, "B"),
        ("R12", 97.0, 90.2, 0, "B"),
        ("R19", 99.2, 90.2, 0, "B"),
        ("R20", 101.4, 90.2, 0, "B"),
        ("C24", 94.8, 97.5, 0, "B"),
        ("R13", 92.2, 104.8, 0, "B"),
        ("R14", 92.2, 106.5, 0, "B"),
        ("R21", 95.0, 102.8, 0, "B"),
        ("R9", 106.0, 91.2, 0, "B"),
        ("R10", 94.2, 89.5, 0, "B"),
        ("R4", 106.2, 89.5, 0, "B"),
        ("R15", 101.5, 107.0, 0, "B"),
        ("R16", 101.5, 108.8, 0, "B"),
        ("C25", 101.5, 110.5, 0, "B"),
        ("R17", 103.8, 108.5, 0, "B"),
        ("C26", 103.8, 110.5, 0, "B"),
        ("R18", 106.2, 97.0, 90, "B"),
    ]

    placed_refs = {s[0] for s in fixed_specs} | {s[0] for s in auto_specs}
    if placed_refs != set(comps.keys()):
        raise RuntimeError(f"Mismatch: missing={set(comps.keys())-placed_refs}, extra={placed_refs-set(comps.keys())}")

    occupied = {"F": [], "B": []}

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

        # Keep silkscreen super crisp & DRC-clean: hide per-part reference clutter
        fp.Value().SetVisible(False)
        fp.Reference().SetVisible(False)

        board.Add(fp)
        fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(px), pcbnew.FromMM(py)))
        if side == "B":
            fp.Flip(fp.GetPosition(), False)
        fp.SetOrientationDegrees(rot)
        for pad in fp.Pads():
            pnum = pad.GetNumber()
            if pnum == "" and ref == "J3":
                pad.SetNet(net_items["GND"])
            else:
                nname = pin_to_net.get((ref, pnum))
                if nname and nname in net_items:
                    pad.SetNet(net_items[nname])
        return fp

    # 1. Place fixed anchors
    for ref, px, py, rot, side, allow_edge in fixed_specs:
        fp = make_fp(ref, px, py, rot, side)
        if not ref.startswith("H"):
            bb = fp_bbox_mm(fp)
            if not allow_edge:
                for oref, obb in occupied[side]:
                    if rects_overlap(bb, obb, pad=0.05):
                        print(f"ANCHOR OVERLAP: {ref} vs {oref} on {side}: {bb} vs {obb}", flush=True)
            occupied[side].append((ref, bb))
            if fp_has_through_hole(fp):
                # Through-hole pads (like USB-C shield/NPTH) occupy BOTH sides!
                other = "B" if side == "F" else "F"
                occupied[other].append((ref + "_TH", bb))

    # 2. Place remaining parts via expanding-ring courtyard legalizer
    offsets = [(0.0, 0.0)]
    for rad in [i * 0.4 for i in range(1, 45)]:
        for ang_deg in range(0, 360, 20):
            offsets.append((rad * math.cos(math.radians(ang_deg)), rad * math.sin(math.radians(ang_deg))))

    for ref, tx, ty, rot, side in auto_specs:
        fp = make_fp(ref, tx, ty, rot, side)
        placed_ok = False
        for try_side in (side, "B" if side == "F" else "F"):
            if try_side != side:
                fp.Flip(fp.GetPosition(), False)
                fp.SetOrientationDegrees(rot)
            for try_rot in (rot, (rot + 90) % 360):
                fp.SetOrientationDegrees(try_rot)
                for dx, dy in offsets:
                    cx, cy = round(tx + dx, 2), round(ty + dy, 2)
                    fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(cx), pcbnew.FromMM(cy)))
                    bb = fp_bbox_mm(fp)
                    if not inside_rounded_board(*bb, margin=0.45):
                        continue
                    if not rect_clear_of_holes(*bb):
                        continue
                    if any(rects_overlap(bb, obb, pad=0.08) for _, obb in occupied[try_side]):
                        continue
                    occupied[try_side].append((ref, bb))
                    placed_ok = True
                    if try_side != side or (dx != 0 or dy != 0):
                        print(f"Legalized {ref}: ({tx},{ty},{side}) -> ({cx},{cy},{try_side},rot={try_rot})", flush=True)
                    break
                if placed_ok:
                    break
            if placed_ok:
                break
        if not placed_ok:
            raise RuntimeError(f"Could not place {ref} cleanly without overlap!")

    # Clean non-overlapping silkscreen labels in open space
    add_silk_text(board, "MiniF405-HD v1.0", 98.4, 92.0, pcbnew.F_SilkS, size=0.8, thick=0.14)
    add_silk_text(board, "ESC 8P", 100.0, 107.6, pcbnew.F_SilkS, size=0.8, thick=0.14)
    add_silk_text(board, "MiniF405-HD", 110.6, 100.0, pcbnew.B_SilkS, size=0.62, thick=0.12, mirror=True)
    # Orient bottom label cleanly between the USB-C shell slots
    for g in board.GetDrawings():
        if isinstance(g, pcbnew.PCB_TEXT) and g.GetText() == "MiniF405-HD":
            g.SetTextAngleDegrees(90)

    def place_gnd_fanout(avoid_tracks: bool = False):
        """Place local GND vias + short stubs straight into In1.Cu solid GND plane."""
        non_gnd_pads = []
        gnd_smd_pads = []
        for fp in board.GetFootprints():
            for p in fp.Pads():
                bb = p.GetBoundingBox()
                rec = (
                    p.GetNetname(),
                    pcbnew.ToMM(bb.GetLeft()),
                    pcbnew.ToMM(bb.GetTop()),
                    pcbnew.ToMM(bb.GetRight()),
                    pcbnew.ToMM(bb.GetBottom()),
                    p.IsOnLayer(pcbnew.F_Cu),
                    p.IsOnLayer(pcbnew.B_Cu),
                )
                non_gnd_pads.append(rec)
                if p.GetNetname() == "GND" and p.GetAttribute() not in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                    pos = pcbnew.ToMM(p.GetPosition())
                    gnd_smd_pads.append((fp.GetReference(), p.GetNumber(), pos[0], pos[1], p.IsOnLayer(pcbnew.F_Cu), p.IsOnLayer(pcbnew.B_Cu)))

        existing_vias = []
        existing_segs = {pcbnew.F_Cu: [], pcbnew.B_Cu: [], in2: []}
        if avoid_tracks:
            for t in board.GetTracks():
                if isinstance(t, pcbnew.PCB_VIA):
                    existing_vias.append((pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y), t.GetNetname()))
                elif t.GetLayer() in existing_segs:
                    existing_segs[t.GetLayer()].append((
                        t.GetNetname(),
                        pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y),
                        pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y),
                        pcbnew.ToMM(t.GetWidth()) / 2.0,
                    ))

        def pt_seg(px0, py0, x1, y1, x2, y2):
            dx, dy = x2 - x1, y2 - y1
            if dx == 0 and dy == 0:
                return math.hypot(px0 - x1, py0 - y1)
            tt = max(0.0, min(1.0, ((px0 - x1) * dx + (py0 - y1) * dy) / (dx * dx + dy * dy)))
            return math.hypot(px0 - (x1 + tt * dx), py0 - (y1 + tt * dy))

        def seg_clear(px, py, vx, vy, on_f, on_b):
            lay = pcbnew.F_Cu if on_f else pcbnew.B_Cu
            for s in (0.15, 0.35, 0.55, 0.75, 0.90):
                sx, sy = px + (vx - px) * s, py + (vy - py) * s
                for net, l, t, r, bot, pf, pb in non_gnd_pads:
                    if net == "GND":
                        continue
                    if (on_f and pf) or (on_b and pb):
                        nx, ny = max(l, min(sx, r)), max(t, min(sy, bot))
                        if math.hypot(sx - nx, sy - ny) < 0.21:
                            return False
                if avoid_tracks:
                    for net, x1, y1, x2, y2, hw in existing_segs[lay]:
                        if net != "GND" and pt_seg(sx, sy, x1, y1, x2, y2) < hw + 0.20:
                            return False
                    for ovx, ovy, ovnet in existing_vias:
                        if ovnet != "GND" and math.hypot(sx - ovx, sy - ovy) < 0.44:
                            return False
            return True

        def via_clear(vx, vy):
            if not (BX1 + 0.62 <= vx <= BX2 - 0.62 and BY1 + 0.62 <= vy <= BY2 - 0.62):
                return False
            if not rect_clear_of_holes(vx - 0.25, vy - 0.25, vx + 0.25, vy + 0.25):
                return False
            if any(math.hypot(vx - ox, vy - oy) < 0.58 for ox, oy in gnd_vias):
                return False
            for net, l, t, r, bot, _, _ in non_gnd_pads:
                if net != "GND":
                    nx, ny = max(l, min(vx, r)), max(t, min(vy, bot))
                    if math.hypot(vx - nx, vy - ny) < 0.37:
                        return False
            if avoid_tracks:
                for ovx, ovy, ovnet in existing_vias:
                    if ovnet != "GND" and math.hypot(vx - ovx, vy - ovy) < 0.58:
                        return False
                for lay, segs in existing_segs.items():
                    for net, x1, y1, x2, y2, hw in segs:
                        if net != "GND" and pt_seg(vx, vy, x1, y1, x2, y2) < hw + 0.35:
                            return False
            return True

        gnd_vias = [ (ovx, ovy) for ovx, ovy, ovnet in existing_vias if ovnet == "GND" ]
        added = 0
        for ref, num, px, py, on_f, on_b in gnd_smd_pads:
            chosen = None
            for vx, vy in gnd_vias:
                if math.hypot(vx - px, vy - py) <= 1.25 and seg_clear(px, py, vx, vy, on_f, on_b):
                    chosen = (vx, vy, False)
                    break
            if chosen is None:
                for dist in (0.0, 0.55, 0.72, 0.92, 1.15, 1.45, 1.80):
                    angs = (0.0,) if dist == 0 else tuple(k * math.pi / 8 for k in range(16))
                    for a in angs:
                        vx, vy = round(px + dist * math.cos(a), 3), round(py + dist * math.sin(a), 3)
                        if via_clear(vx, vy) and (dist == 0 or seg_clear(px, py, vx, vy, on_f, on_b)):
                            chosen = (vx, vy, True)
                            break
                    if chosen is not None:
                        break
            if chosen is not None:
                vx, vy, is_new = chosen
                if is_new:
                    gnd_vias.append((vx, vy))
                    added += 1
                    v = pcbnew.PCB_VIA(board)
                    v.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy)))
                    v.SetWidth(pcbnew.FromMM(0.45))
                    v.SetDrill(pcbnew.FromMM(0.25))
                    v.SetNet(net_items["GND"])
                    board.Add(v)
                if math.hypot(vx - px, vy - py) > 0.02:
                    tr = pcbnew.PCB_TRACK(board)
                    tr.SetLayer(pcbnew.F_Cu if on_f else pcbnew.B_Cu)
                    tr.SetWidth(pcbnew.FromMM(0.18))
                    tr.SetNet(net_items["GND"])
                    tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(px), pcbnew.FromMM(py)))
                    tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy)))
                    board.Add(tr)
        return added

    # Export clean un-zoned board to DSN, enforce unbroken In1.Cu GND plane + wider high-current power classes
    pcbnew.SaveBoard(str(PCB_PATH), board)
    if not pcbnew.ExportSpecctraDSN(board, str(DSN_PATH)):
        raise RuntimeError("ExportSpecctraDSN failed!")

    dsn_txt = DSN_PATH.read_text(encoding="utf-8")
    # 1) Inset the FreeRouting routing boundary by 0.57mm so no track/via ever violates 0.35mm edge clearance
    def inset_boundary(m):
        coords = m.group(1).split()
        out_coords = []
        for idx_c in range(0, len(coords), 2):
            bx = float(coords[idx_c])
            by = float(coords[idx_c + 1])  # negative um
            cx_u, cy_u = 100000.0, -100000.0
            dx, dy = bx - cx_u, by - cy_u
            dist = math.hypot(dx, dy) or 1.0
            # Shrink inward radially by 620 um (0.62 mm) along perimeter so rounded corners also stay clear
            scale = max(0.9, (dist - 620.0) / dist)
            out_coords.append(f"{cx_u + dx * scale:.1f}")
            out_coords.append(f"{cy_u + dy * scale:.1f}")
        return "(boundary\n      (path pcb 0 " + " ".join(out_coords) + ")\n    )"
    dsn_txt = re.sub(r'\(boundary\s*\(path\s+pcb\s+0\s+([^)]+)\)\s*\)', inset_boundary, dsn_txt, count=1)

    # 2) Reserve In1.Cu exclusively for solid GND plane (zero signal traces splitting In1.Cu!)
    dsn_txt = dsn_txt.replace(
        "(layer In1.Cu\n      (type signal)",
        "(layer In1.Cu\n      (type power)",
        1,
    )
    # 3) Move high-current & logic-power nets into wider netclasses INSIDE (class kicad_default ...) only
    power_nets = ["+BATT", "+5V", "VTX_PWR", '"Net-(U5-SW)"']
    usbpwr_nets = ["VBUS"]
    logic_nets = ["+3V3", "VDDA_3V3"]
    gnd_nets = ["GND"]
    cls_idx = dsn_txt.index("(class kicad_default")
    net_end = dsn_txt.index("  (wiring", cls_idx)
    head, mid, tail = dsn_txt[:cls_idx], dsn_txt[cls_idx:net_end], dsn_txt[net_end:]
    for tok in power_nets + usbpwr_nets + logic_nets + gnd_nets:
        mid = re.sub(rf'(?<=\s){re.escape(tok)}(?=[\s)])', "", mid, count=1)
    mid = mid.replace("(class kicad_default", "(class kicad_default\n      (circuit (use_layer F.Cu In2.Cu B.Cu))", 1)
    extra_classes = (
        '    (class Power +BATT +5V VTX_PWR "Net-(U5-SW)"\n'
        '      (circuit (use_via "Via[0-3]_450:250_um") (use_layer F.Cu In2.Cu B.Cu))\n'
        '      (rule (width 350) (clearance 100))\n'
        '    )\n'
        '    (class UsbPwr VBUS\n'
        '      (circuit (use_via "Via[0-3]_450:250_um") (use_layer F.Cu In2.Cu B.Cu))\n'
        '      (rule (width 250) (clearance 100))\n'
        '    )\n'
        '    (class LogicPwr +3V3 VDDA_3V3\n'
        '      (circuit (use_via "Via[0-3]_450:250_um") (use_layer F.Cu In2.Cu B.Cu))\n'
        '      (rule (width 140) (clearance 100))\n'
        '    )\n'
        '    (class GndTie GND\n'
        '      (circuit (use_via "Via[0-3]_450:250_um") (use_layer F.Cu In2.Cu B.Cu))\n'
        '      (rule (width 140) (clearance 100))\n'
        '    )\n'
        '  )\n'
    )
    mid = re.sub(r'  \)\s*$', extra_classes, mid, count=1)
    dsn_txt = head + mid + tail
    DSN_PATH.write_text(dsn_txt, encoding="utf-8")
    print(f"Exported DSN (In1.Cu plane locked, Power=0.35mm, VBUS=0.25mm, +3V3=0.18mm): {DSN_PATH}", flush=True)

    if "--import-only" not in sys.argv:
        print("Running FreeRouting 1.9.0 autorouter (-mp 10)...", flush=True)
        if SES_PATH.exists():
            SES_PATH.unlink()
        fr = subprocess.run(
            ["java", "-jar", str(FREEROUTING_JAR), "-de", str(DSN_PATH), "-do", str(SES_PATH), "-mp", "10"],
            timeout=200,
        )
        print(f"FreeRouting exit={fr.returncode}", flush=True)
        if not SES_PATH.exists():
            raise RuntimeError("FreeRouting did not produce .ses file!")

    if not pcbnew.ImportSpecctraSES(board, str(SES_PATH)):
        raise RuntimeError("ImportSpecctraSES failed!")

    # Pour solid GND copper plane on In1.Cu BEFORE A* cleanup so DRC recognizes GND plane connections!
    plane_pts = [(BX1 + 0.45, BY1 + 0.45), (BX2 - 0.45, BY1 + 0.45), (BX2 - 0.45, BY2 - 0.45), (BX1 + 0.45, BY2 - 0.45)]
    z_gnd = add_zone(board, net_items["GND"], in1, plane_pts, priority=0)
    z_gnd.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())

    # Complete any remaining unconnected items using exact multi-layer A* (never routing on In1.Cu GND plane)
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
                        obs[l].append(("__NPTH__", pcbnew.ToMM(bb.GetLeft()) - 0.12, pcbnew.ToMM(bb.GetTop()) - 0.12, pcbnew.ToMM(bb.GetRight()) + 0.12, pcbnew.ToMM(bb.GetBottom()) + 0.12))
                    continue
                for l in all_layers:
                    if p.IsOnLayer(l):
                        obs[l].append((p.GetNetname(), pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())))
        for t in board.GetTracks():
            net = t.GetNetname()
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
                    obs[l].append(("seg", net, tx1, ty1, tx2, ty2, hw))
        return obs

    def astar_route_pair(obs, net_name, sx, sy, sli, gx, gy, gli, trk_w=0.11):
        X1, X2, Y1, Y2 = BX1 + 0.56, BX2 - 0.56, BY1 + 0.56, BY2 - 0.56
        STEP = 0.10
        CELL = 2.0
        buckets = {l: {} for l in all_layers}
        via_pts = []
        for t in board.GetTracks():
            if isinstance(t, pcbnew.PCB_VIA):
                via_pts.append((pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y), t.GetNetname()))
        # Pad rectangles belonging to net_name (safe to traverse on their layer)
        own_pads = {l: [] for l in all_layers}
        for l in all_layers:
            for item in obs[l]:
                if item[0] != "seg" and item[0] == net_name:
                    own_pads[l].append(item[1:])
                if item[0] == "seg":
                    _, net, x1, y1, x2, y2, hw = item
                    if net == net_name:
                        continue
                    bx1, bx2 = int(math.floor((min(x1, x2) - hw - 0.5) / CELL)), int(math.floor((max(x1, x2) + hw + 0.5) / CELL))
                    by1, by2 = int(math.floor((min(y1, y2) - hw - 0.5) / CELL)), int(math.floor((max(y1, y2) + hw + 0.5) / CELL))
                else:
                    net, x1, y1, x2, y2 = item
                    if net == net_name:
                        continue
                    bx1, bx2 = int(math.floor((x1 - 0.5) / CELL)), int(math.floor((x2 + 0.5) / CELL))
                    by1, by2 = int(math.floor((y1 - 0.5) / CELL)), int(math.floor((y2 + 0.5) / CELL))
                for bx in range(bx1, bx2 + 1):
                    for by in range(by1, by2 + 1):
                        buckets[l].setdefault((bx, by), []).append(item)

        def in_own_pad(l, x, y):
            return any(x1 <= x <= x2 and y1 <= y <= y2 for x1, y1, x2, y2 in own_pads[l])

        def clear(l, x, y, rad, check_all_vias=False):
            if check_all_vias:
                for vx, vy, vnet in via_pts:
                    if vnet != net_name and math.hypot(x - vx, y - vy) < 0.45:
                        return False
                    if vnet == net_name and math.hypot(x - vx, y - vy) < 0.48 and math.hypot(x - vx, y - vy) > 0.05:
                        return False
            for item in buckets[l].get((int(math.floor(x / CELL)), int(math.floor(y / CELL))), ()):
                if item[0] == "seg":
                    _, _, x1, y1, x2, y2, hw = item
                    if pt_seg_dist(x, y, x1, y1, x2, y2) < hw + rad:
                        return False
                else:
                    _, x1, y1, x2, y2 = item
                    nx, ny = max(x1, min(x, x2)), max(y1, min(y, y2))
                    if math.hypot(x - nx, y - ny) < rad:
                        return False
            return True

        def to_g(x, y):
            return round((x - sx) / STEP), round((y - sy) / STEP)
        def to_xy(gxi, gyi):
            return round(sx + gxi * STEP, 4), round(sy + gyi * STEP, 4)

        start = (sli, 0, 0)
        goal = (gli, *to_g(gx, gy))
        pq = [(0, start)]
        prev = {start: None}
        cost = {start: 0}
        via_r = 0.225 + 0.11
        trk_r = trk_w / 2.0 + 0.105
        iters = 0
        while pq and iters < 35000:
            iters += 1
            _, cur = heapq.heappop(pq)
            if cur == goal:
                path = []
                c = cur
                while c:
                    path.append(c)
                    c = prev[c]
                path.reverse()
                pts = []
                for i, (li, xi, yi) in enumerate(path):
                    if i == 0 or i == len(path) - 1 or path[i - 1][0] != li or path[i + 1][0] != li or (path[i][1] - path[i - 1][1], path[i][2] - path[i - 1][2]) != (path[i + 1][1] - path[i][1], path[i + 1][2] - path[i][2]):
                        pts.append((li, *to_xy(xi, yi)))
                return pts
            li, xi, yi = cur
            cx, cy = to_xy(xi, yi)
            for dx, dy in [(1, 0), (-1, 0), (0, 1), (0, -1)]:
                nx, ny = xi + dx, yi + dy
                px, py = to_xy(nx, ny)
                if not (X1 <= px <= X2 and Y1 <= py <= Y2):
                    continue
                if not rect_clear_of_holes(px - 0.1, py - 0.1, px + 0.1, py + 0.1):
                    continue
                ns = (li == sli and (math.hypot(px - sx, py - sy) < 0.22 or in_own_pad(all_layers[li], px, py)))
                ng = (li == gli and (math.hypot(px - gx, py - gy) < 0.22 or in_own_pad(all_layers[li], px, py)))
                if not (ns or ng or clear(all_layers[li], px, py, trk_r)):
                    continue
                nxt = (li, nx, ny)
                nc = cost[cur] + 1
                if nc < cost.get(nxt, 1e9):
                    cost[nxt] = nc
                    prev[nxt] = cur
                    heapq.heappush(pq, (nc + abs(nx - goal[1]) + abs(ny - goal[2]), nxt))
            if all(clear(all_layers[k], cx, cy, via_r, check_all_vias=True) for k in range(4)):
                for nli in (0, 2, 3):
                    if nli == li:
                        continue
                    nxt = (nli, xi, yi)
                    nc = cost[cur] + 12
                    if nc < cost.get(nxt, 1e9):
                        cost[nxt] = nc
                        prev[nxt] = cur
                        heapq.heappush(pq, (nc + abs(xi - goal[1]) + abs(yi - goal[2]), nxt))
        return None

    # Save interim and ask KiCad DRC for any remaining unconnected pairs, then finish them cleanly
    def net_components(nname):
        """Return (nodes_list, comp_id_by_idx) for copper connectivity on nname."""
        nodes = []  # (li, x, y)
        edges = []
        idx_map = {}
        def get_id(li, x, y):
            k = (li, round(x, 3), round(y, 3))
            if k not in idx_map:
                idx_map[k] = len(nodes)
                nodes.append((li, round(x, 3), round(y, 3)))
            return idx_map[k]

        pad_nodes = []
        for fp in board.GetFootprints():
            for p in fp.Pads():
                if p.GetNetname() == nname:
                    bb = p.GetBoundingBox()
                    px, py = pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)
                    ls = [li for li, lay in enumerate(all_layers) if p.IsOnLayer(lay)]
                    ids = [get_id(li, px, py) for li in ls]
                    for a, b in zip(ids, ids[1:]):
                        edges.append((a, b))
                    pad_nodes.append((ids[0], ls, pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop()), pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())))
        for t in board.GetTracks():
            if t.GetNetname() == nname:
                if isinstance(t, pcbnew.PCB_VIA):
                    vx, vy = pcbnew.ToMM(t.GetPosition().x), pcbnew.ToMM(t.GetPosition().y)
                    ids = [get_id(li, vx, vy) for li in range(4)]
                    for a, b in zip(ids, ids[1:]):
                        edges.append((a, b))
                elif t.GetLayer() in all_layers:
                    li = all_layers.index(t.GetLayer())
                    a = get_id(li, pcbnew.ToMM(t.GetStart().x), pcbnew.ToMM(t.GetStart().y))
                    b = get_id(li, pcbnew.ToMM(t.GetEnd().x), pcbnew.ToMM(t.GetEnd().y))
                    edges.append((a, b))
        # Connect track endpoints / vias falling inside any pad bounding box on the same layer
        for pid, ls, x1, y1, x2, y2 in pad_nodes:
            for ni, (li, nx, ny) in enumerate(nodes):
                if ni != pid and li in ls and (x1 - 0.02) <= nx <= (x2 + 0.02) and (y1 - 0.02) <= ny <= (y2 + 0.02):
                    edges.append((pid, ni))
        # On GND, every via (li==1 is In1.Cu solid plane) is electrically bridged by the In1.Cu plane
        if nname == "GND":
            in1_nodes = [i for i, (li, _, _) in enumerate(nodes) if li == 1]
            for a, b in zip(in1_nodes, in1_nodes[1:]):
                edges.append((a, b))
        adj = [[] for _ in range(len(nodes))]
        for a, b in edges:
            adj[a].append(b)
            adj[b].append(a)
        comp = [-1] * len(nodes)
        cid = 0
        for i in range(len(nodes)):
            if comp[i] == -1:
                q = [i]
                comp[i] = cid
                while q:
                    u = q.pop()
                    for v in adj[u]:
                        if comp[v] == -1:
                            comp[v] = cid
                            q.append(v)
                cid += 1
        return nodes, comp

    for _pass in range(4):
        pcbnew.SaveBoard(str(PCB_PATH), board)
        subprocess.run([str(KICAD_CLI), "pcb", "drc", "--format", "json", "-o", str(DRC_PATH), str(PCB_PATH)], capture_output=True)
        unconns = json.loads(DRC_PATH.read_text(encoding="utf-8")).get("unconnected_items", [])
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
            l1 = 3 if "B.Cu" in d1 else (2 if "In2.Cu" in d1 else 0)
            l2 = 3 if "B.Cu" in d2 else (2 if "In2.Cu" in d2 else 0)
            pref_w = (
                0.35 if nname in {"+BATT", "+5V", "VTX_PWR", "Net-(U5-SW)"}
                else (0.25 if nname == "VBUS" else (0.18 if nname in {"+3V3", "VDDA_3V3", "GND"} else 0.11))
            )
            sx, sy, sl, gx, gy, gl = p1["x"], p1["y"], l1, p2["x"], p2["y"], l2
            w_used = pref_w
            pts = astar_route_pair(obs, nname, sx, sy, sl, gx, gy, gl, trk_w=w_used)
            if pts is None and pref_w > 0.11:
                w_used = 0.11
                pts = astar_route_pair(obs, nname, sx, sy, sl, gx, gy, gl, trk_w=0.11)
            if pts is None:
                nodes, comp = net_components(nname)
                def find_comp(li, px, py):
                    best_i = min(range(len(nodes)), key=lambda i: (0 if nodes[i][0] == li else 100) + math.hypot(nodes[i][1] - px, nodes[i][2] - py))
                    return comp[best_i]
                c1 = find_comp(l1, p1["x"], p1["y"])
                c2 = find_comp(l2, p2["x"], p2["y"])
                pairs = []
                for i1, (li1, x1, y1) in enumerate(nodes):
                    if comp[i1] != c1:
                        continue
                    for i2, (li2, x2, y2) in enumerate(nodes):
                        if comp[i2] == c2:
                            pairs.append((math.hypot(x2 - x1, y2 - y1), li1, x1, y1, li2, x2, y2))
                pairs.sort(key=lambda z: z[0])
                for _, li1, x1, y1, li2, x2, y2 in pairs[:4]:
                    for try_w in ([pref_w, 0.11] if pref_w > 0.11 else [0.11]):
                        pts = astar_route_pair(obs, nname, x1, y1, li1, x2, y2, li2, trk_w=try_w)
                        if pts is not None:
                            w_used = try_w
                            sx, sy, sl, gx, gy, gl = x1, y1, li1, x2, y2, li2
                            break
                    if pts is not None:
                        break
            if pts:
                # Snap final endpoint to exact goal
                if pts[-1][1:] != (gx, gy):
                    pts.append((gl, gx, gy))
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
                    else:
                        tr = pcbnew.PCB_TRACK(board)
                        tr.SetLayer(all_layers[la])
                        tr.SetWidth(pcbnew.FromMM(w_used))
                        tr.SetNet(ni)
                        tr.SetStart(pcbnew.VECTOR2I(pcbnew.FromMM(xa), pcbnew.FromMM(ya)))
                        tr.SetEnd(pcbnew.VECTOR2I(pcbnew.FromMM(xb), pcbnew.FromMM(yb)))
                        board.Add(tr)
                        obs[all_layers[la]].append(("seg", nname, xa, ya, xb, yb, w_used / 2.0))
                routed_any = True
                print(f"  Routed {nname} ({w_used:.2f}mm): ({sx:.2f},{sy:.2f}) -> ({gx:.2f},{gy:.2f}) [{len(pts)} pts]", flush=True)
        if not routed_any:
            break

    # Add direct GND stitching vias into In1.Cu plane where clear AFTER all signal/power routing completes
    n_stitch = place_gnd_fanout(avoid_tracks=True)
    print(f"Added {n_stitch} direct GND stitching vias into In1.Cu plane", flush=True)

    # Re-fill solid GND plane on In1.Cu to punch clearances around any new A* / stitching vias
    pcbnew.ZONE_FILLER(board).Fill(board.Zones())

    pcbnew.SaveBoard(str(PCB_PATH), board)
    # Inject 4-layer matte-black ENIG stackup definition and valid installed USB-C 3D STEP model
    pcb_txt = PCB_PATH.read_text(encoding="utf-8")
    pcb_txt = pcb_txt.replace(
        "USB_C_Receptacle_HRO_TYPE-C-31-M-12.step",
        "USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal.step",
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
    print(f"Saved routed & zone-filled board: {PCB_PATH}", flush=True)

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
