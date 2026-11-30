#!/usr/bin/env python3
"""Generate the complete MiniF405-HD KiCad 10 schematic and verify via ERC."""

import json
import math
import pathlib
import re
import subprocess
import sys
import uuid

KICAD_ROOT = pathlib.Path(r"C:\Users\HP\AppData\Local\Programs\KiCad\10.0")
SYM_DIR = KICAD_ROOT / "share" / "kicad" / "symbols"
KICAD_CLI = KICAD_ROOT / "bin" / "kicad-cli.exe"

ROOT_DIR = pathlib.Path(__file__).resolve().parent.parent
HW_DIR = ROOT_DIR / "hardware"
LOCAL_SYM = HW_DIR / "MiniF405_HD.kicad_sym"
SCH_PATH = HW_DIR / "MiniF405_HD.kicad_sch"
ERC_PATH = HW_DIR / "erc_report.json"

GRID = 1.27


def snap(val: float) -> float:
    return round(round(val / GRID) * GRID, 4)


def uid() -> str:
    return str(uuid.uuid4())


def extract_balanced(text: str, marker: str, start_pos: int = 0) -> tuple[str, int, int] | None:
    start = text.find(marker, start_pos)
    if start < 0:
        return None
    depth = 0
    in_str = False
    esc = False
    for i in range(start, len(text)):
        c = text[i]
        if esc:
            esc = False
            continue
        if c == "\\" and in_str:
            esc = True
            continue
        if c == '"':
            in_str = not in_str
            continue
        if in_str:
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[start : i + 1], start, i + 1
    raise ValueError(f"Unbalanced S-expression for {marker!r}")


def extract_sexpr(text: str, sym_name: str) -> str:
    res = extract_balanced(text, f'(symbol "{sym_name}"')
    if res is None:
        raise KeyError(f"Symbol {sym_name!r} not found")
    return res[0]


def extract_top_properties(blk: str) -> dict[str, str]:
    props: dict[str, str] = {}
    pos = 0
    while True:
        res = extract_balanced(blk, '(property "', pos)
        if res is None:
            break
        pblk, s, e = res
        m = re.match(r'\(property\s+"([^"]+)"', pblk)
        if m:
            props[m.group(1)] = pblk
        pos = e
    return props


def load_lib_symbol(lib_name: str, sym_name: str) -> str:
    lib_file = LOCAL_SYM if lib_name == "MiniF405_HD" else (SYM_DIR / f"{lib_name}.kicad_sym")
    text = lib_file.read_text(encoding="utf-8")
    blk = extract_sexpr(text, sym_name)
    ext = re.search(r'\(extends\s+"([^"]+)"\)', blk)
    if ext:
        parent_name = ext.group(1)
        parent_blk = extract_sexpr(text, parent_name)
        child_props = extract_top_properties(blk)
        merged = parent_blk.replace(f'(symbol "{parent_name}"', f'(symbol "{lib_name}:{sym_name}"', 1)
        merged = merged.replace(f'(symbol "{parent_name}_', f'(symbol "{sym_name}_')
        for k, pblk in child_props.items():
            existing = extract_balanced(merged, f'(property "{k}"')
            if existing:
                merged = merged[: existing[1]] + pblk + merged[existing[2] :]
            else:
                ins = merged.find(f'(symbol "{sym_name}_')
                if ins > 0:
                    merged = merged[:ins] + pblk + "\n\t\t" + merged[ins:]
        blk = merged
    else:
        blk = blk.replace(f'(symbol "{sym_name}"', f'(symbol "{lib_name}:{sym_name}"', 1)
    return blk


def get_symbol_pins(lib_blk: str) -> dict[str, list[tuple[float, float, float]]]:
    """Return mapping pin_number -> list of (px, py, prot_deg) in symbol coords."""
    pins: dict[str, list[tuple[float, float, float]]] = {}
    for m in re.finditer(
        r'\(pin\s+\S+\s+\S+\s+\(at\s+([-\d.]+)\s+([-\d.]+)\s+([-\d.]+)\)\s+\(length\s+([-\d.]+)\).*?\(number\s+"([^"]*)"',
        lib_blk,
        re.S,
    ):
        px, py, prot, pnum = float(m.group(1)), float(m.group(2)), float(m.group(3)), m.group(5)
        pins.setdefault(pnum, []).append((px, py, prot))
    return pins


def pin_sch_xy(
    sx: float, sy: float, rot_deg: int, px: float, py: float
) -> tuple[float, float]:
    rad = math.radians(rot_deg)
    rx = px * math.cos(rad) - py * math.sin(rad)
    ry = px * math.sin(rad) + py * math.cos(rad)
    return round(sx + rx, 4), round(sy - ry, 4)


def pin_outward_dir(sym_rot_deg: int, pin_rot_deg: float) -> tuple[int, int]:
    """Return unit (dx, dy) in schematic coordinates pointing AWAY from the symbol body."""
    # In KiCad .kicad_sym, pin angle points FROM wire tip TOWARD symbol body:
    # 0 -> body is right (+x), tip is left -> outward is (-1, 0)
    # 180 -> body is left (-x), tip is right -> outward is (+1, 0)
    # 90 -> body is up (+y_sym = -y_sch), tip is down -> outward is (0, +1) in sch
    # 270 -> body is down (-y_sym = +y_sch), tip is up -> outward is (0, -1) in sch
    total = int(round((sym_rot_deg + pin_rot_deg) % 360))
    mapping = {
        0: (-1, 0),
        90: (0, 1),
        180: (1, 0),
        270: (0, -1),
    }
    return mapping[total]


class SchematicBuilder:
    def __init__(self, project_name: str):
        self.project_name = project_name
        self.root_uuid = uid()
        self.lib_symbols: dict[str, str] = {}
        self.lib_pins: dict[str, dict[str, list[tuple[float, float, float]]]] = {}
        self.elements: list[str] = []
        self.pwr_counter = 1

    def ensure_lib(self, lib_id: str) -> None:
        if lib_id not in self.lib_symbols:
            lib_name, sym_name = lib_id.split(":", 1)
            blk = load_lib_symbol(lib_name, sym_name)
            self.lib_symbols[lib_id] = blk
            self.lib_pins[lib_id] = get_symbol_pins(blk)

    def add_box(self, x1: float, y1: float, x2: float, y2: float, title: str) -> None:
        self.elements.append(
            f'  (rectangle (start {x1} {y1}) (end {x2} {y2}) '
            f'(stroke (width 0.254) (type dash) (color 80 120 180 1)) '
            f'(fill (type none)) (uuid "{uid()}"))'
        )
        self.elements.append(
            f'  (text "{title}" (exclude_from_sim no) (at {x1 + 2.54} {y1 + 3.81} 0) '
            f'(effects (font (size 2.54 2.54) (bold yes) (color 30 70 140 1)) (justify left bottom)) '
            f'(uuid "{uid()}"))'
        )

    def add_note(self, x: float, y: float, text: str) -> None:
        self.elements.append(
            f'  (text "{text}" (exclude_from_sim no) (at {x} {y} 0) '
            f'(effects (font (size 1.524 1.524)) (justify left top)) (uuid "{uid()}"))'
        )

    def add_wire(self, x1: float, y1: float, x2: float, y2: float) -> None:
        x1, y1, x2, y2 = round(x1, 4), round(y1, 4), round(x2, 4), round(y2, 4)
        if (x1, y1) == (x2, y2):
            return
        self.elements.append(
            f'  (wire (pts (xy {x1} {y1}) (xy {x2} {y2})) '
            f'(stroke (width 0) (type default)) (uuid "{uid()}"))'
        )

    def add_junction(self, x: float, y: float) -> None:
        self.elements.append(
            f'  (junction (at {round(x, 4)} {round(y, 4)}) (diameter 0) (color 0 0 0 0) (uuid "{uid()}"))'
        )

    def add_no_connect(self, x: float, y: float) -> None:
        self.elements.append(f'  (no_connect (at {round(x, 4)} {round(y, 4)}) (uuid "{uid()}"))')

    def add_global_label(
        self, name: str, x: float, y: float, angle: int = 0, shape: str = "bidirectional"
    ) -> None:
        self.elements.append(
            f'  (global_label "{name}" (shape {shape}) (at {round(x, 4)} {round(y, 4)} {angle}) '
            f'(effects (font (size 1.27 1.27)) (justify {"right" if angle == 180 else "left"})) '
            f'(uuid "{uid()}") '
            f'(property "Intersheetrefs" "${{INTERSHEET_REFS}}" (at 0 0 0) (effects (font (size 1.27 1.27)) (hide yes))))'
        )

    def add_power(self, pwr_name: str, x: float, y: float, rot: int = 0) -> None:
        lib_id = f"power:{pwr_name}"
        self.ensure_lib(lib_id)
        ref = f"#PWR{self.pwr_counter:03d}"
        self.pwr_counter += 1
        x, y = snap(x), snap(y)
        val_y = y + 3.81 if pwr_name == "GND" else y - 3.81
        val_x = x
        if rot == 90:
            val_x, val_y = x - 3.81 if pwr_name != "GND" else x + 3.81, y
        elif rot == 270:
            val_x, val_y = x + 3.81 if pwr_name != "GND" else x - 3.81, y
        self.elements.append(
            f'  (symbol (lib_id "{lib_id}") (at {x} {y} {rot}) (unit 1) '
            f'(in_bom yes) (on_board yes) (dnp no) (uuid "{uid()}")\n'
            f'    (property "Reference" "{ref}" (at {x} {y + 6.35} 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
            f'    (property "Value" "{pwr_name}" (at {val_x} {val_y} 0) (effects (font (size 1.27 1.27))))\n'
            f'    (property "Footprint" "" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
            f'    (property "Datasheet" "" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
            f'    (pin "1" (uuid "{uid()}"))\n'
            f'    (instances (project "{self.project_name}" (path "/{self.root_uuid}" (reference "{ref}") (unit 1))))\n'
            f'  )'
        )

    def add_pwr_flag(self, x: float, y: float) -> None:
        lib_id = "power:PWR_FLAG"
        self.ensure_lib(lib_id)
        ref = f"#FLG{self.pwr_counter:03d}"
        self.pwr_counter += 1
        x, y = snap(x), snap(y)
        self.elements.append(
            f'  (symbol (lib_id "{lib_id}") (at {x} {y} 0) (unit 1) '
            f'(in_bom yes) (on_board yes) (dnp no) (uuid "{uid()}")\n'
            f'    (property "Reference" "{ref}" (at {x} {y + 3.81} 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
            f'    (property "Value" "PWR_FLAG" (at {x} {y - 3.81} 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
            f'    (property "Footprint" "" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
            f'    (property "Datasheet" "" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
            f'    (pin "1" (uuid "{uid()}"))\n'
            f'    (instances (project "{self.project_name}" (path "/{self.root_uuid}" (reference "{ref}") (unit 1))))\n'
            f'  )'
        )

    def place(
        self,
        lib_id: str,
        ref: str,
        value: str,
        footprint: str,
        x: float,
        y: float,
        rot: int = 0,
        ref_offset: tuple[float, float] = (0.0, -3.81),
        val_offset: tuple[float, float] = (0.0, 3.81),
        in_bom: bool = True,
        on_board: bool = True,
        lcsc: str = "",
    ) -> dict[str, tuple[float, float, int, int]]:
        """Place symbol and return pin_num -> (sch_x, sch_y, out_dx, out_dy)."""
        self.ensure_lib(lib_id)
        x, y = snap(x), snap(y)
        pin_map = self.lib_pins[lib_id]
        pin_lines = "\n".join(
            f'    (pin "{pnum}" (uuid "{uid()}"))'
            for pnum in sorted(pin_map.keys(), key=lambda s: (len(s), s))
        )
        lcsc_prop = (
            f'\n    (property "LCSC" "{lcsc}" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))'
            if lcsc
            else ""
        )
        self.elements.append(
            f'  (symbol (lib_id "{lib_id}") (at {x} {y} {rot}) (unit 1) '
            f'(in_bom {"yes" if in_bom else "no"}) (on_board {"yes" if on_board else "no"}) (dnp no) (uuid "{uid()}")\n'
            f'    (property "Reference" "{ref}" (at {x + ref_offset[0]} {y + ref_offset[1]} 0) (effects (font (size 1.27 1.27))))\n'
            f'    (property "Value" "{value}" (at {x + val_offset[0]} {y + val_offset[1]} 0) (effects (font (size 1.27 1.27))))\n'
            f'    (property "Footprint" "{footprint}" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes)))\n'
            f'    (property "Datasheet" "" (at {x} {y} 0) (effects (font (size 1.27 1.27)) (hide yes))){lcsc_prop}\n'
            f'{pin_lines}\n'
            f'    (instances (project "{self.project_name}" (path "/{self.root_uuid}" (reference "{ref}") (unit 1))))\n'
            f'  )'
        )
        resolved: dict[str, tuple[float, float, int, int]] = {}
        for pnum, pts in pin_map.items():
            px, py, prot = pts[0]
            sx, sy = pin_sch_xy(x, y, rot, px, py)
            odx, ody = pin_outward_dir(rot, prot)
            resolved[pnum] = (sx, sy, odx, ody)
        return resolved

    def wire_net_on_pins(
        self,
        pins_info: dict[str, tuple[float, float, int, int]],
        pin_nets: dict[str, str],
        wire_len: float = 5.08,
        power_nets: set[str] | None = None,
    ) -> None:
        """Attach wires + labels/power/no_connect strictly outward along each pin's axis."""
        power_nets = power_nets or {"GND", "+3V3", "+5V", "+BATT", "VBUS"}

        by_coord: dict[tuple[float, float], list[tuple[str, int, int]]] = {}
        for pnum, (px, py, odx, ody) in pins_info.items():
            by_coord.setdefault((px, py), []).append((pnum, odx, ody))

        for (px, py), items in by_coord.items():
            pnums = [it[0] for it in items]
            odx, ody = items[0][1], items[0][2]
            nets = {pin_nets.get(p, "NC") for p in pnums}
            if len(nets) > 1:
                raise ValueError(f"Stacked pins {pnums} at {(px, py)} have conflicting nets: {nets}")
            net = next(iter(nets))
            if net == "NC":
                self.add_no_connect(px, py)
                continue

            ex = snap(px + odx * wire_len)
            ey = snap(py + ody * wire_len)
            self.add_wire(px, py, ex, ey)

            if net in power_nets:
                if odx > 0:
                    # pointing right: GND rot=90 points right; +power rot=270 points right
                    rot = 90 if net == "GND" else 270
                elif odx < 0:
                    rot = 270 if net == "GND" else 90
                elif ody > 0:
                    # pointing down: GND rot=0 points down; +power rot=180 points down
                    rot = 0 if net == "GND" else 180
                else:
                    rot = 180 if net == "GND" else 0
                self.add_power(net, ex, ey, rot=rot)
            else:
                if odx > 0:
                    ang = 0
                elif odx < 0:
                    ang = 180
                elif ody < 0:
                    ang = 90
                else:
                    ang = 270
                self.add_global_label(net, ex, ey, angle=ang)

    def build(self) -> str:
        libs = "\n".join(f"    {blk}" for blk in self.lib_symbols.values())
        elems = "\n".join(self.elements)
        return f'''(kicad_sch
  (version 20250610)
  (generator "eeschema")
  (generator_version "10.0")
  (uuid "{self.root_uuid}")
  (paper "A2")
  (title_block
    (title "MiniF405-HD — Cost-Effective 20x20mm Drone Flight Controller")
    (date "2026-11-29")
    (rev "1.0")
    (company "Open-Source Hardware (Betaflight / STM32F405 + ICM-42688-P)")
    (comment 1 "30.5x30.5mm 4-Layer ENIG Matte-Black PCBA | Digital HD VTX Ready")
  )
  (lib_symbols
{libs}
  )
{elems}
  (sheet_instances
    (path "/" (page "1"))
  )
)
'''


def main() -> int:
    sb = SchematicBuilder("MiniF405_HD")

    # =========================================================================
    # SECTION 1: POWER & PROTECTION (Top Left)
    # =========================================================================
    sb.add_box(20.32, 20.32, 185.42, 154.94, "1. POWER SUPPLY & PROTECTION (2S-6S VBAT -> +5V / +3V3)")

    # D1: SMBJ28A TVS across +BATT (top) and GND (bottom)
    # D_TVS pins: 1=(-3.81,0), 2=(+3.81,0). At rot=270: pin 1 is top (y - 3.81), pin 2 is bottom (y + 3.81)
    d1 = sb.place("Device:D_TVS", "D1", "SMBJ28A", "Diode_SMD:D_SMB", 40.64, 43.18, rot=270, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    sb.add_wire(d1["1"][0], d1["1"][1], d1["1"][0], 35.56)
    sb.add_power("+BATT", d1["1"][0], 35.56)
    sb.add_pwr_flag(d1["1"][0], 35.56)
    sb.add_wire(d1["2"][0], d1["2"][1], d1["2"][0], 50.80)
    sb.add_power("GND", d1["2"][0], 50.80)
    sb.add_pwr_flag(d1["2"][0], 50.80)

    # U5: TPS54302 5V/3A Sync Buck
    u5 = sb.place("Regulator_Switching:TPS54302", "U5", "TPS54302DDCR", "Package_TO_SOT_SMD:SOT-23-6", 83.82, 55.88, ref_offset=(0, -10.16), val_offset=(0, 12.7))
    sb.add_wire(u5["3"][0], u5["3"][1], 60.96, u5["3"][1])
    sb.add_power("+BATT", 60.96, u5["3"][1])
    c1 = sb.place("Device:C", "C1", "10uF 35V", "Capacitor_SMD:C_0805_2012Metric", 63.50, 62.23, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    sb.add_wire(c1["1"][0], c1["1"][1], c1["1"][0], u5["3"][1])
    sb.add_junction(c1["1"][0], u5["3"][1])
    sb.add_power("GND", c1["2"][0], c1["2"][1] + 2.54)
    sb.add_wire(c1["2"][0], c1["2"][1], c1["2"][0], c1["2"][1] + 2.54)
    c2 = sb.place("Device:C", "C2", "100nF", "Capacitor_SMD:C_0402_1005Metric", 69.85, 62.23, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    sb.add_wire(c2["1"][0], c2["1"][1], c2["1"][0], u5["3"][1])
    sb.add_junction(c2["1"][0], u5["3"][1])
    sb.add_power("GND", c2["2"][0], c2["2"][1] + 2.54)
    sb.add_wire(c2["2"][0], c2["2"][1], c2["2"][0], c2["2"][1] + 2.54)

    r1 = sb.place("Device:R", "R1", "100k", "Resistor_SMD:R_0402_1005Metric", 54.61, 55.88, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    sb.add_wire(u5["5"][0], u5["5"][1], 66.04, u5["5"][1])
    sb.add_wire(66.04, u5["5"][1], 66.04, 62.23)
    sb.add_wire(66.04, 62.23, 54.61, 62.23)
    sb.add_wire(54.61, 62.23, r1["2"][0], r1["2"][1])
    sb.add_power("+BATT", r1["1"][0], r1["1"][1] - 2.54)
    sb.add_wire(r1["1"][0], r1["1"][1], r1["1"][0], r1["1"][1] - 2.54)

    sb.add_wire(u5["1"][0], u5["1"][1], u5["1"][0], u5["1"][1] + 3.81)
    sb.add_power("GND", u5["1"][0], u5["1"][1] + 3.81)

    c3 = sb.place("Device:C", "C3", "100nF", "Capacitor_SMD:C_0402_1005Metric", 104.14, 48.26, rot=90, ref_offset=(0, -2.54), val_offset=(0, 2.54))
    sb.add_wire(u5["6"][0], u5["6"][1], 97.79, u5["6"][1])
    sb.add_wire(97.79, u5["6"][1], 97.79, c3["1"][1])
    sb.add_wire(97.79, c3["1"][1], c3["1"][0], c3["1"][1])
    sb.add_wire(c3["2"][0], c3["2"][1], 111.76, c3["2"][1])
    sb.add_wire(111.76, c3["2"][1], 111.76, u5["2"][1])
    sb.add_wire(u5["2"][0], u5["2"][1], 111.76, u5["2"][1])
    sb.add_junction(111.76, u5["2"][1])

    l1 = sb.place("Device:L", "L1", "10uH 3.5A", "Inductor_SMD:L_Sunlord_SWPA4020S", 120.65, u5["2"][1], rot=90, ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.add_wire(111.76, u5["2"][1], l1["1"][0], l1["1"][1])
    sb.add_wire(l1["2"][0], l1["2"][1], 148.59, l1["2"][1])
    sb.add_wire(148.59, l1["2"][1], 148.59, l1["2"][1] - 2.54)
    sb.add_power("+5V", 148.59, l1["2"][1] - 2.54)
    sb.add_pwr_flag(148.59, l1["2"][1])

    c4 = sb.place("Device:C", "C4", "22uF 10V", "Capacitor_SMD:C_0805_2012Metric", 139.70, 62.23, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    c5 = sb.place("Device:C", "C5", "22uF 10V", "Capacitor_SMD:C_0805_2012Metric", 146.05, 62.23, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    for cx in (c4, c5):
        sb.add_wire(cx["1"][0], cx["1"][1], cx["1"][0], l1["2"][1])
        sb.add_junction(cx["1"][0], l1["2"][1])
        sb.add_wire(cx["2"][0], cx["2"][1], cx["2"][0], cx["2"][1] + 2.54)
        sb.add_power("GND", cx["2"][0], cx["2"][1] + 2.54)

    r2 = sb.place("Device:R", "R2", "100k 1%", "Resistor_SMD:R_0402_1005Metric", 130.81, 63.50, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    r3 = sb.place("Device:R", "R3", "13.3k 1%", "Resistor_SMD:R_0402_1005Metric", 130.81, 74.93, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    sb.add_wire(r2["1"][0], r2["1"][1], r2["1"][0], l1["2"][1])
    sb.add_junction(r2["1"][0], l1["2"][1])
    sb.add_wire(r2["2"][0], r2["2"][1], r3["1"][0], r3["1"][1])
    fb_y = snap((r2["2"][1] + r3["1"][1]) / 2)
    sb.add_junction(r2["2"][0], fb_y)
    sb.add_wire(r2["2"][0], fb_y, 118.11, fb_y)
    sb.add_wire(118.11, fb_y, 118.11, 71.12)
    sb.add_wire(118.11, 71.12, 97.79, 71.12)
    sb.add_wire(97.79, 71.12, 97.79, u5["4"][1])
    sb.add_wire(97.79, u5["4"][1], u5["4"][0], u5["4"][1])
    sb.add_wire(r3["2"][0], r3["2"][1], r3["2"][0], r3["2"][1] + 2.54)
    sb.add_power("GND", r3["2"][0], r3["2"][1] + 2.54)

    # D2: B5819W USB VBUS -> +5V ORing Schottky
    d2 = sb.place("Device:D_Schottky", "D2", "B5819W", "Diode_SMD:D_SOD-123", 162.56, 40.64, rot=180, ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.add_wire(d2["2"][0], d2["2"][1], 154.94, d2["2"][1])
    sb.add_wire(154.94, d2["2"][1], 154.94, d2["2"][1] - 2.54)
    sb.add_power("VBUS", 154.94, d2["2"][1] - 2.54)
    sb.add_wire(d2["1"][0], d2["1"][1], 170.18, d2["1"][1])
    sb.add_wire(170.18, d2["1"][1], 170.18, d2["1"][1] - 2.54)
    sb.add_power("+5V", 170.18, d2["1"][1] - 2.54)

    # U6: AP2112K-3.3 3.3V / 600mA LDO
    u6 = sb.place("Regulator_Linear:AP2112K-3.3", "U6", "AP2112K-3.3", "Package_TO_SOT_SMD:SOT-23-5", 83.82, 114.30, ref_offset=(0, -10.16), val_offset=(0, 11.43))
    sb.add_wire(u6["1"][0], u6["1"][1], 64.77, u6["1"][1])
    sb.add_wire(u6["3"][0], u6["3"][1], 69.85, u6["3"][1])
    sb.add_wire(69.85, u6["3"][1], 69.85, u6["1"][1])
    sb.add_junction(69.85, u6["1"][1])
    sb.add_wire(64.77, u6["1"][1], 64.77, u6["1"][1] - 2.54)
    sb.add_power("+5V", 64.77, u6["1"][1] - 2.54)
    c6 = sb.place("Device:C", "C6", "1uF", "Capacitor_SMD:C_0402_1005Metric", 64.77, 121.92, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    sb.add_wire(c6["1"][0], c6["1"][1], c6["1"][0], u6["1"][1])
    sb.add_junction(c6["1"][0], u6["1"][1])
    sb.add_wire(c6["2"][0], c6["2"][1], c6["2"][0], c6["2"][1] + 2.54)
    sb.add_power("GND", c6["2"][0], c6["2"][1] + 2.54)
    sb.add_wire(u6["2"][0], u6["2"][1], u6["2"][0], u6["2"][1] + 2.54)
    sb.add_power("GND", u6["2"][0], u6["2"][1] + 2.54)
    sb.add_no_connect(u6["4"][0], u6["4"][1])
    sb.add_wire(u6["5"][0], u6["5"][1], 106.68, u6["5"][1])
    sb.add_wire(106.68, u6["5"][1], 106.68, u6["5"][1] - 2.54)
    sb.add_power("+3V3", 106.68, u6["5"][1] - 2.54)
    c7 = sb.place("Device:C", "C7", "4.7uF", "Capacitor_SMD:C_0603_1608Metric", 100.33, 121.92, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    sb.add_wire(c7["1"][0], c7["1"][1], c7["1"][0], u6["5"][1])
    sb.add_junction(c7["1"][0], u6["5"][1])
    sb.add_wire(c7["2"][0], c7["2"][1], c7["2"][0], c7["2"][1] + 2.54)
    sb.add_power("GND", c7["2"][0], c7["2"][1] + 2.54)

    r4 = sb.place("Device:R", "R4", "1k", "Resistor_SMD:R_0402_1005Metric", 132.08, 114.30, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    led2 = sb.place("Device:LED", "LED2", "PWR_GREEN", "LED_SMD:LED_0603_1608Metric", 132.08, 127.00, rot=90, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    sb.add_wire(r4["1"][0], r4["1"][1], r4["1"][0], r4["1"][1] - 2.54)
    sb.add_power("+3V3", r4["1"][0], r4["1"][1] - 2.54)
    sb.add_wire(r4["2"][0], r4["2"][1], led2["2"][0], led2["2"][1])
    sb.add_wire(led2["1"][0], led2["1"][1], led2["1"][0], led2["1"][1] + 2.54)
    sb.add_power("GND", led2["1"][0], led2["1"][1] + 2.54)

    # =========================================================================
    # SECTION 2: USB-C & ESD PROTECTION (Bottom Left)
    # =========================================================================
    sb.add_box(20.32, 162.56, 185.42, 266.70, "2. USB TYPE-C INTERFACE, ESD PROTECTION & VBUS DETECT")

    j3 = sb.place("Connector:USB_C_Receptacle_USB2.0_16P", "J3", "USB-C 16P", "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", 50.80, 213.36, ref_offset=(0, -25.40), val_offset=(0, 27.94))
    sb.add_wire(j3["A1"][0], j3["A1"][1], j3["A1"][0], j3["A1"][1] + 5.08)
    sb.add_power("GND", j3["A1"][0], j3["A1"][1] + 5.08)
    sb.add_wire(j3["SH"][0], j3["SH"][1], j3["SH"][0], j3["SH"][1] + 5.08)
    sb.add_power("GND", j3["SH"][0], j3["SH"][1] + 5.08)
    sb.add_no_connect(j3["A8"][0], j3["A8"][1])
    sb.add_no_connect(j3["B8"][0], j3["B8"][1])

    sb.add_wire(j3["A4"][0], j3["A4"][1], j3["A4"][0] + 5.08, j3["A4"][1])
    sb.add_wire(j3["A4"][0] + 5.08, j3["A4"][1], j3["A4"][0] + 5.08, j3["A4"][1] - 2.54)
    sb.add_power("VBUS", j3["A4"][0] + 5.08, j3["A4"][1] - 2.54)
    sb.add_pwr_flag(j3["A4"][0] + 5.08, j3["A4"][1])

    r5 = sb.place("Device:R", "R5", "5.1k", "Resistor_SMD:R_0402_1005Metric", 80.01, 200.66, rot=90, ref_offset=(0, -2.54), val_offset=(0, 2.54))
    r6 = sb.place("Device:R", "R6", "5.1k", "Resistor_SMD:R_0402_1005Metric", 80.01, 208.28, rot=90, ref_offset=(0, -2.54), val_offset=(0, 2.54))
    sb.add_wire(j3["A5"][0], j3["A5"][1], 73.66, j3["A5"][1])
    sb.add_wire(73.66, j3["A5"][1], 73.66, r5["1"][1])
    sb.add_wire(73.66, r5["1"][1], r5["1"][0], r5["1"][1])
    sb.add_wire(r5["2"][0], r5["2"][1], 88.90, r5["2"][1])
    sb.add_wire(j3["B5"][0], j3["B5"][1], 71.12, j3["B5"][1])
    sb.add_wire(71.12, j3["B5"][1], 71.12, r6["1"][1])
    sb.add_wire(71.12, r6["1"][1], r6["1"][0], r6["1"][1])
    sb.add_wire(r6["2"][0], r6["2"][1], 88.90, r6["2"][1])
    sb.add_wire(88.90, r5["2"][1], 88.90, 213.36)
    sb.add_junction(88.90, r6["2"][1])
    sb.add_power("GND", 88.90, 213.36)

    u7 = sb.place("Power_Protection:USBLC6-2SC6", "U7", "USBLC6-2SC6", "Package_TO_SOT_SMD:SOT-23-6", 111.76, 220.98, ref_offset=(0, -10.16), val_offset=(0, 11.43))
    sb.add_wire(j3["A6"][0], j3["A6"][1], 80.01, j3["A6"][1])
    sb.add_wire(j3["B6"][0], j3["B6"][1], 80.01, j3["B6"][1])
    sb.add_wire(80.01, j3["A6"][1], 80.01, j3["B6"][1])
    sb.add_junction(80.01, j3["B6"][1])
    sb.add_wire(80.01, j3["B6"][1], 95.25, j3["B6"][1])
    sb.add_wire(95.25, j3["B6"][1], 95.25, u7["1"][1])
    sb.add_wire(95.25, u7["1"][1], u7["1"][0], u7["1"][1])

    sb.add_wire(j3["A7"][0], j3["A7"][1], 77.47, j3["A7"][1])
    sb.add_wire(j3["B7"][0], j3["B7"][1], 77.47, j3["B7"][1])
    sb.add_wire(77.47, j3["A7"][1], 77.47, j3["B7"][1])
    sb.add_junction(77.47, j3["B7"][1])
    sb.add_wire(77.47, j3["B7"][1], 92.71, j3["B7"][1])
    sb.add_wire(92.71, j3["B7"][1], 92.71, u7["3"][1])
    sb.add_wire(92.71, u7["3"][1], u7["3"][0], u7["3"][1])

    sb.add_wire(u7["2"][0], u7["2"][1], u7["2"][0], u7["2"][1] + 2.54)
    sb.add_power("GND", u7["2"][0], u7["2"][1] + 2.54)
    sb.add_wire(u7["5"][0], u7["5"][1], u7["5"][0], u7["5"][1] - 2.54)
    sb.add_power("VBUS", u7["5"][0], u7["5"][1] - 2.54)
    c8 = sb.place("Device:C", "C8", "100nF", "Capacitor_SMD:C_0402_1005Metric", 134.62, 217.17, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    sb.add_wire(c8["1"][0], c8["1"][1], u7["5"][0], u7["5"][1] - 2.54)
    sb.add_wire(c8["2"][0], c8["2"][1], c8["2"][0], c8["2"][1] + 2.54)
    sb.add_power("GND", c8["2"][0], c8["2"][1] + 2.54)

    sb.add_wire(u7["6"][0], u7["6"][1], u7["6"][0] + 5.08, u7["6"][1])
    sb.add_global_label("USB_DP", u7["6"][0] + 5.08, u7["6"][1], angle=0)
    sb.add_wire(u7["4"][0], u7["4"][1], u7["4"][0] + 5.08, u7["4"][1])
    sb.add_global_label("USB_DM", u7["4"][0] + 5.08, u7["4"][1], angle=0)

    r7 = sb.place("Device:R", "R7", "10k", "Resistor_SMD:R_0402_1005Metric", 154.94, 213.36, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    r8 = sb.place("Device:R", "R8", "20k", "Resistor_SMD:R_0402_1005Metric", 154.94, 224.79, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    sb.add_wire(r7["1"][0], r7["1"][1], r7["1"][0], r7["1"][1] - 2.54)
    sb.add_power("VBUS", r7["1"][0], r7["1"][1] - 2.54)
    sb.add_wire(r7["2"][0], r7["2"][1], r8["1"][0], r8["1"][1])
    mid_vd = snap((r7["2"][1] + r8["1"][1]) / 2)
    sb.add_junction(r7["2"][0], mid_vd)
    sb.add_wire(r7["2"][0], mid_vd, r7["2"][0] + 6.35, mid_vd)
    sb.add_global_label("USB_DETECT", r7["2"][0] + 6.35, mid_vd, angle=0)
    sb.add_wire(r8["2"][0], r8["2"][1], r8["2"][0], r8["2"][1] + 2.54)
    sb.add_power("GND", r8["2"][0], r8["2"][1] + 2.54)

    # =========================================================================
    # SECTION 3: STM32F405RGT6 MCU, CLOCKS, BOOT0 & DECOUPLING (Center)
    # =========================================================================
    sb.add_box(193.04, 20.32, 396.24, 266.70, "3. STM32F405RGT6 MCU, 8MHz HSE, VCAP, BOOT0 & DECOUPLING")

    u1 = sb.place("MCU_ST_STM32F4:STM32F405RGTx", "U1", "STM32F405RGT6", "Package_QFP:LQFP-64_10x10mm_P0.5mm", 294.64, 121.92, ref_offset=(0, -63.50), val_offset=(0, 62.23))

    mcu_nets = {
        "1": "+3V3",       "2": "BEEPER",     "3": "NC",         "4": "NC",
        "5": "OSC_IN",     "6": "OSC_OUT",    "7": "NRST",       "8": "NC",
        "9": "CURR_ADC",   "10": "VBAT_ADC",  "11": "LED_STATUS","12": "GND",
        "13": "VDDA_3V3",  "14": "UART4_TX",  "15": "UART4_RX",  "16": "UART2_TX",
        "17": "UART2_RX",  "18": "GND",       "19": "+3V3",      "20": "GYRO_CS",
        "21": "SPI1_SCK",  "22": "SPI1_MISO", "23": "SPI1_MOSI", "24": "GYRO_INT",
        "25": "USB_DETECT","26": "MOTOR1",    "27": "MOTOR2",    "28": "NC",
        "29": "UART3_TX",  "30": "UART3_RX",  "31": "VCAP_1",    "32": "+3V3",
        "33": "FLASH_CS",  "34": "SPI2_SCK",  "35": "SPI2_MISO", "36": "SPI2_MOSI",
        "37": "UART6_TX",  "38": "UART6_RX",  "39": "NC",        "40": "NC",
        "41": "LED_STRIP", "42": "UART1_TX",  "43": "UART1_RX",  "44": "USB_DM",
        "45": "USB_DP",    "46": "SWDIO",     "47": "VCAP_2",    "48": "+3V3",
        "49": "SWCLK",     "50": "NC",        "51": "NC",        "52": "NC",
        "53": "NC",        "54": "NC",        "55": "NC",        "56": "MOTOR4",
        "57": "MOTOR3",    "58": "NC",        "59": "NC",        "60": "BOOT0",
        "61": "I2C1_SCL",  "62": "I2C1_SDA",  "63": "GND",       "64": "+3V3",
    }
    sb.wire_net_on_pins(u1, mcu_nets, wire_len=5.08)

    y1 = sb.place("Device:Crystal_GND24", "Y1", "8MHz 12pF", "Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm", 226.06, 200.66, ref_offset=(0, -5.08), val_offset=(0, 6.35))
    sb.add_wire(y1["1"][0], y1["1"][1], y1["1"][0] - 5.08, y1["1"][1])
    sb.add_global_label("OSC_IN", y1["1"][0] - 5.08, y1["1"][1], angle=180)
    sb.add_wire(y1["3"][0], y1["3"][1], y1["3"][0] + 5.08, y1["3"][1])
    sb.add_global_label("OSC_OUT", y1["3"][0] + 5.08, y1["3"][1], angle=0)
    sb.add_wire(y1["2"][0], y1["2"][1], y1["2"][0], y1["2"][1] + 2.54)
    sb.add_power("GND", y1["2"][0], y1["2"][1] + 2.54)
    c9 = sb.place("Device:C", "C9", "18pF", "Capacitor_SMD:C_0402_1005Metric", 218.44, 212.09, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    c10 = sb.place("Device:C", "C10", "18pF", "Capacitor_SMD:C_0402_1005Metric", 233.68, 212.09, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    sb.add_wire(c9["1"][0], c9["1"][1], c9["1"][0], y1["1"][1])
    sb.add_junction(c9["1"][0], y1["1"][1])
    sb.add_wire(c10["1"][0], c10["1"][1], c10["1"][0], y1["3"][1])
    sb.add_junction(c10["1"][0], y1["3"][1])
    sb.add_wire(c9["2"][0], c9["2"][1], c9["2"][0], c9["2"][1] + 2.54)
    sb.add_power("GND", c9["2"][0], c9["2"][1] + 2.54)
    sb.add_wire(c10["2"][0], c10["2"][1], c10["2"][0], c10["2"][1] + 2.54)
    sb.add_power("GND", c10["2"][0], c10["2"][1] + 2.54)

    for cname, net, cx in [("C11", "VCAP_1", 254.00), ("C12", "VCAP_2", 266.70), ("C13", "NRST", 279.40)]:
        val = "2.2uF" if "VCAP" in net else "100nF"
        cap = sb.place("Device:C", cname, val, "Capacitor_SMD:C_0402_1005Metric", cx, 212.09, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
        sb.add_wire(cap["1"][0], cap["1"][1], cap["1"][0], cap["1"][1] - 3.81)
        sb.add_global_label(net, cap["1"][0], cap["1"][1] - 3.81, angle=0)
        sb.add_wire(cap["2"][0], cap["2"][1], cap["2"][0], cap["2"][1] + 2.54)
        sb.add_power("GND", cap["2"][0], cap["2"][1] + 2.54)

    fb1 = sb.place("Device:FerriteBead", "FB1", "600R@100MHz", "Inductor_SMD:L_0603_1608Metric", 304.80, 207.01, rot=90, ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.add_wire(fb1["1"][0], fb1["1"][1], fb1["1"][0] - 3.81, fb1["1"][1])
    sb.add_wire(fb1["1"][0] - 3.81, fb1["1"][1], fb1["1"][0] - 3.81, fb1["1"][1] - 2.54)
    sb.add_power("+3V3", fb1["1"][0] - 3.81, fb1["1"][1] - 2.54)
    sb.add_wire(fb1["2"][0], fb1["2"][1], fb1["2"][0] + 10.16, fb1["2"][1])
    sb.add_global_label("VDDA_3V3", fb1["2"][0] + 10.16, fb1["2"][1], angle=0)
    sb.add_pwr_flag(fb1["2"][0] + 10.16, fb1["2"][1])
    c14 = sb.place("Device:C", "C14", "1uF", "Capacitor_SMD:C_0402_1005Metric", 311.15, 214.63, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    c15 = sb.place("Device:C", "C15", "100nF", "Capacitor_SMD:C_0402_1005Metric", 317.50, 214.63, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    for cap in (c14, c15):
        sb.add_wire(cap["1"][0], cap["1"][1], cap["1"][0], fb1["2"][1])
        sb.add_junction(cap["1"][0], fb1["2"][1])
        sb.add_wire(cap["2"][0], cap["2"][1], cap["2"][0], cap["2"][1] + 2.54)
        sb.add_power("GND", cap["2"][0], cap["2"][1] + 2.54)

    for i, (val, pkg) in enumerate([("4.7uF", "Capacitor_SMD:C_0603_1608Metric"), ("100nF", "Capacitor_SMD:C_0402_1005Metric"), ("100nF", "Capacitor_SMD:C_0402_1005Metric"), ("100nF", "Capacitor_SMD:C_0402_1005Metric"), ("100nF", "Capacitor_SMD:C_0402_1005Metric")]):
        cx = 213.36 + i * 10.16
        cap = sb.place("Device:C", f"C{16 + i}", val, pkg, cx, 241.30, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
        sb.add_wire(cap["1"][0], cap["1"][1], cap["1"][0], cap["1"][1] - 2.54)
        sb.add_power("+3V3", cap["1"][0], cap["1"][1] - 2.54)
        sb.add_wire(cap["2"][0], cap["2"][1], cap["2"][0], cap["2"][1] + 2.54)
        sb.add_power("GND", cap["2"][0], cap["2"][1] + 2.54)

    sw1 = sb.place("Switch:SW_Push", "SW1", "DFU_BOOT", "Button_Switch_SMD:SW_SPST_B3U-1000P", 349.25, 207.01, ref_offset=(0, -3.81), val_offset=(0, 3.81))
    sb.add_wire(sw1["1"][0], sw1["1"][1], sw1["1"][0] - 2.54, sw1["1"][1])
    sb.add_wire(sw1["1"][0] - 2.54, sw1["1"][1], sw1["1"][0] - 2.54, sw1["1"][1] - 2.54)
    sb.add_power("+3V3", sw1["1"][0] - 2.54, sw1["1"][1] - 2.54)
    r9 = sb.place("Device:R", "R9", "10k", "Resistor_SMD:R_0402_1005Metric", 358.14, 214.63, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    sb.add_wire(sw1["2"][0], sw1["2"][1], r9["1"][0], sw1["2"][1])
    sb.add_wire(r9["1"][0], sw1["2"][1], r9["1"][0], r9["1"][1])
    sb.add_junction(r9["1"][0], sw1["2"][1])
    sb.add_wire(r9["1"][0], sw1["2"][1], r9["1"][0] + 5.08, sw1["2"][1])
    sb.add_global_label("BOOT0", r9["1"][0] + 5.08, sw1["2"][1], angle=0)
    sb.add_wire(r9["2"][0], r9["2"][1], r9["2"][0], r9["2"][1] + 2.54)
    sb.add_power("GND", r9["2"][0], r9["2"][1] + 2.54)

    r10 = sb.place("Device:R", "R10", "470R", "Resistor_SMD:R_0402_1005Metric", 381.00, 214.63, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    led1 = sb.place("Device:LED", "LED1", "ACT_BLUE", "LED_SMD:LED_0603_1608Metric", 381.00, 227.33, rot=90, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    sb.add_wire(r10["1"][0], r10["1"][1], r10["1"][0], r10["1"][1] - 3.81)
    sb.add_global_label("LED_STATUS", r10["1"][0], r10["1"][1] - 3.81, angle=0)
    sb.add_wire(r10["2"][0], r10["2"][1], led1["2"][0], led1["2"][1])
    sb.add_wire(led1["1"][0], led1["1"][1], led1["1"][0], led1["1"][1] + 2.54)
    sb.add_power("GND", led1["1"][0], led1["1"][1] + 2.54)

    # =========================================================================
    # SECTION 4: SENSORS & BLACKBOX FLASH (Top Right)
    # =========================================================================
    sb.add_box(403.86, 20.32, 574.04, 165.10, "4. SENSORS (ICM-42688-P IMU, BMP280 BARO) & 16MB BLACKBOX FLASH")

    u2 = sb.place("MiniF405_HD:ICM-42688-P", "U2", "ICM-42688-P", "Package_LGA:LGA-14_3x2.5mm_P0.5mm_LayoutBorder3x4y", 439.42, 50.80, ref_offset=(0, -15.24), val_offset=(0, 15.24))
    sb.wire_net_on_pins(u2, {
        "8": "+3V3", "5": "+3V3", "12": "GYRO_CS", "13": "SPI1_SCK",
        "14": "SPI1_MOSI", "1": "SPI1_MISO", "4": "GYRO_INT", "9": "NC",
        "6": "GND", "2": "GND", "3": "GND", "7": "GND", "10": "GND", "11": "GND",
    }, wire_len=5.08)
    c21 = sb.place("Device:C", "C21", "100nF", "Capacitor_SMD:C_0402_1005Metric", 419.10, 78.74, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    c22 = sb.place("Device:C", "C22", "100nF", "Capacitor_SMD:C_0402_1005Metric", 427.99, 78.74, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    for cap in (c21, c22):
        sb.add_wire(cap["1"][0], cap["1"][1], cap["1"][0], cap["1"][1] - 2.54)
        sb.add_power("+3V3", cap["1"][0], cap["1"][1] - 2.54)
        sb.add_wire(cap["2"][0], cap["2"][1], cap["2"][0], cap["2"][1] + 2.54)
        sb.add_power("GND", cap["2"][0], cap["2"][1] + 2.54)
    r11 = sb.place("Device:R", "R11", "10k", "Resistor_SMD:R_0402_1005Metric", 439.42, 78.74, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    sb.add_wire(r11["1"][0], r11["1"][1], r11["1"][0], r11["1"][1] - 2.54)
    sb.add_power("+3V3", r11["1"][0], r11["1"][1] - 2.54)
    sb.add_wire(r11["2"][0], r11["2"][1], r11["2"][0], r11["2"][1] + 2.54)
    sb.add_global_label("GYRO_CS", r11["2"][0], r11["2"][1] + 2.54, angle=0)

    u3 = sb.place("Memory_Flash:W25Q128JVS", "U3", "W25Q128JVSIQ", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm", 533.40, 50.80, ref_offset=(0, -15.24), val_offset=(0, 15.24))
    sb.wire_net_on_pins(u3, {
        "1": "FLASH_CS", "6": "SPI2_SCK", "5": "SPI2_MOSI", "2": "SPI2_MISO",
        "3": "FLASH_WP", "7": "FLASH_HOLD", "8": "+3V3", "4": "GND",
    }, wire_len=5.08)
    c23 = sb.place("Device:C", "C23", "100nF", "Capacitor_SMD:C_0402_1005Metric", 495.30, 78.74, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    sb.add_wire(c23["1"][0], c23["1"][1], c23["1"][0], c23["1"][1] - 2.54)
    sb.add_power("+3V3", c23["1"][0], c23["1"][1] - 2.54)
    sb.add_wire(c23["2"][0], c23["2"][1], c23["2"][0], c23["2"][1] + 2.54)
    sb.add_power("GND", c23["2"][0], c23["2"][1] + 2.54)
    for rname, net, rx in [("R12", "FLASH_CS", 508.00), ("R19", "FLASH_WP", 523.24), ("R20", "FLASH_HOLD", 538.48)]:
        r = sb.place("Device:R", rname, "10k", "Resistor_SMD:R_0402_1005Metric", rx, 78.74, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
        sb.add_wire(r["1"][0], r["1"][1], r["1"][0], r["1"][1] - 2.54)
        sb.add_power("+3V3", r["1"][0], r["1"][1] - 2.54)
        sb.add_wire(r["2"][0], r["2"][1], r["2"][0], r["2"][1] + 2.54)
        sb.add_global_label(net, r["2"][0], r["2"][1] + 2.54, angle=0)

    u4 = sb.place("Sensor_Pressure:BMP280", "U4", "BMP280", "Package_LGA:Bosch_LGA-8_2x2.5mm_P0.65mm_ClockwisePinNumbering", 449.58, 127.00, ref_offset=(0, -17.78), val_offset=(0, 17.78))
    sb.wire_net_on_pins(u4, {
        "8": "+3V3", "6": "+3V3", "2": "+3V3", "4": "I2C1_SCL", "3": "I2C1_SDA",
        "5": "BMP_SDO", "1": "GND", "7": "GND",
    }, wire_len=5.08)
    c24 = sb.place("Device:C", "C24", "100nF", "Capacitor_SMD:C_0402_1005Metric", 482.60, 127.00, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    sb.add_wire(c24["1"][0], c24["1"][1], c24["1"][0], c24["1"][1] - 2.54)
    sb.add_power("+3V3", c24["1"][0], c24["1"][1] - 2.54)
    sb.add_wire(c24["2"][0], c24["2"][1], c24["2"][0], c24["2"][1] + 2.54)
    sb.add_power("GND", c24["2"][0], c24["2"][1] + 2.54)
    for rname, net, rx in [("R13", "I2C1_SCL", 502.92), ("R14", "I2C1_SDA", 518.16)]:
        r = sb.place("Device:R", rname, "4.7k", "Resistor_SMD:R_0402_1005Metric", rx, 127.00, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
        sb.add_wire(r["1"][0], r["1"][1], r["1"][0], r["1"][1] - 2.54)
        sb.add_power("+3V3", r["1"][0], r["1"][1] - 2.54)
        sb.add_wire(r["2"][0], r["2"][1], r["2"][0], r["2"][1] + 2.54)
        sb.add_global_label(net, r["2"][0], r["2"][1] + 2.54, angle=0)
    # BMP280 SDO 10k pull-down to GND -> I2C address 0x76
    r21 = sb.place("Device:R", "R21", "10k", "Resistor_SMD:R_0402_1005Metric", 533.40, 127.00, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    sb.add_wire(r21["1"][0], r21["1"][1], r21["1"][0], r21["1"][1] - 2.54)
    sb.add_global_label("BMP_SDO", r21["1"][0], r21["1"][1] - 2.54, angle=0)
    sb.add_wire(r21["2"][0], r21["2"][1], r21["2"][0], r21["2"][1] + 2.54)
    sb.add_power("GND", r21["2"][0], r21["2"][1] + 2.54)

    # =========================================================================
    # SECTION 5: ESC, HD VTX, ADC, BEEPER & SOLDER PADS (Bottom Right)
    # =========================================================================
    sb.add_box(403.86, 170.18, 574.04, 396.24, "5. ESC & HD VTX CONNECTORS, ADC SENSING, BEEPER & SOLDER PADS")

    j1 = sb.place("Connector_Generic_MountingPin:Conn_01x08_MountingPin", "J1", "ESC_8P", "Connector_JST:JST_SH_SM08B-SRSS-TB_1x08-1MP_P1.00mm_Horizontal", 436.88, 203.20, ref_offset=(0, -13.97), val_offset=(0, 17.78))
    sb.wire_net_on_pins(j1, {
        "1": "+BATT", "2": "GND", "3": "MOTOR1", "4": "MOTOR2",
        "5": "MOTOR3", "6": "MOTOR4", "7": "CURR_RAW", "8": "UART4_RX", "MP": "GND",
    }, wire_len=5.08)

    j2 = sb.place("Connector_Generic_MountingPin:Conn_01x06_MountingPin", "J2", "HD_VTX_6P", "Connector_JST:JST_SH_SM06B-SRSS-TB_1x06-1MP_P1.00mm_Horizontal", 533.40, 203.20, ref_offset=(0, -11.43), val_offset=(0, 16.51))
    sb.wire_net_on_pins(j2, {
        "1": "VTX_PWR", "2": "GND", "3": "UART1_TX", "4": "UART1_RX",
        "5": "GND", "6": "UART6_RX", "MP": "GND",
    }, wire_len=5.08)

    jp1 = sb.place("Jumper:SolderJumper_3_Bridged12", "JP1", "VTX_PWR_SEL", "Jumper:SolderJumper-3_P1.3mm_Bridged12_RoundedPad1.0x1.5mm", 528.32, 241.30, ref_offset=(0, -7.62), val_offset=(0, 8.89))
    sb.add_wire(jp1["1"][0], jp1["1"][1], jp1["1"][0] - 3.81, jp1["1"][1])
    sb.add_wire(jp1["1"][0] - 3.81, jp1["1"][1], jp1["1"][0] - 3.81, jp1["1"][1] - 2.54)
    sb.add_power("+BATT", jp1["1"][0] - 3.81, jp1["1"][1] - 2.54)
    sb.add_wire(jp1["3"][0], jp1["3"][1], jp1["3"][0] + 3.81, jp1["3"][1])
    sb.add_wire(jp1["3"][0] + 3.81, jp1["3"][1], jp1["3"][0] + 3.81, jp1["3"][1] - 2.54)
    sb.add_power("+5V", jp1["3"][0] + 3.81, jp1["3"][1] - 2.54)
    sb.add_wire(jp1["2"][0], jp1["2"][1], jp1["2"][0], jp1["2"][1] + 3.81)
    sb.add_global_label("VTX_PWR", jp1["2"][0], jp1["2"][1] + 3.81, angle=0)

    r15 = sb.place("Device:R", "R15", "100k 1%", "Resistor_SMD:R_0402_1005Metric", 426.72, 266.70, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    r16 = sb.place("Device:R", "R16", "10k 1%", "Resistor_SMD:R_0402_1005Metric", 426.72, 279.40, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    c25 = sb.place("Device:C", "C25", "100nF", "Capacitor_SMD:C_0402_1005Metric", 436.88, 279.40, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    sb.add_wire(r15["1"][0], r15["1"][1], r15["1"][0], r15["1"][1] - 2.54)
    sb.add_power("+BATT", r15["1"][0], r15["1"][1] - 2.54)
    sb.add_wire(r15["2"][0], r15["2"][1], r16["1"][0], r16["1"][1])
    vadc_y = snap((r15["2"][1] + r16["1"][1]) / 2)
    sb.add_junction(r15["2"][0], vadc_y)
    sb.add_wire(r15["2"][0], vadc_y, c25["1"][0], vadc_y)
    sb.add_wire(c25["1"][0], vadc_y, c25["1"][0], c25["1"][1])
    sb.add_junction(c25["1"][0], vadc_y)
    sb.add_wire(c25["1"][0], vadc_y, c25["1"][0] + 6.35, vadc_y)
    sb.add_global_label("VBAT_ADC", c25["1"][0] + 6.35, vadc_y, angle=0)
    sb.add_wire(r16["2"][0], r16["2"][1], r16["2"][0], r16["2"][1] + 2.54)
    sb.add_power("GND", r16["2"][0], r16["2"][1] + 2.54)
    sb.add_wire(c25["2"][0], c25["2"][1], c25["2"][0], c25["2"][1] + 2.54)
    sb.add_power("GND", c25["2"][0], c25["2"][1] + 2.54)

    r17 = sb.place("Device:R", "R17", "1k", "Resistor_SMD:R_0402_1005Metric", 472.44, 266.70, rot=90, ref_offset=(0, -2.54), val_offset=(0, 2.54))
    c26 = sb.place("Device:C", "C26", "100nF", "Capacitor_SMD:C_0402_1005Metric", 482.60, 274.32, ref_offset=(3.81, -1.27), val_offset=(3.81, 1.27))
    sb.add_wire(r17["1"][0], r17["1"][1], r17["1"][0] - 5.08, r17["1"][1])
    sb.add_global_label("CURR_RAW", r17["1"][0] - 5.08, r17["1"][1], angle=180)
    sb.add_wire(r17["2"][0], r17["2"][1], c26["1"][0], r17["2"][1])
    sb.add_wire(c26["1"][0], r17["2"][1], c26["1"][0], c26["1"][1])
    sb.add_junction(c26["1"][0], r17["2"][1])
    sb.add_wire(c26["1"][0], r17["2"][1], c26["1"][0] + 6.35, r17["2"][1])
    sb.add_global_label("CURR_ADC", c26["1"][0] + 6.35, r17["2"][1], angle=0)
    sb.add_wire(c26["2"][0], c26["2"][1], c26["2"][0], c26["2"][1] + 2.54)
    sb.add_power("GND", c26["2"][0], c26["2"][1] + 2.54)

    q1 = sb.place("Transistor_FET:2N7002", "Q1", "2N7002", "Package_TO_SOT_SMD:SOT-23", 533.40, 274.32, ref_offset=(-5.08, -3.81), val_offset=(-5.08, 3.81))
    r18 = sb.place("Device:R", "R18", "10k", "Resistor_SMD:R_0402_1005Metric", 521.97, 281.94, ref_offset=(-3.81, -1.27), val_offset=(-3.81, 1.27))
    sb.add_wire(q1["1"][0], q1["1"][1], r18["1"][0], q1["1"][1])
    sb.add_wire(r18["1"][0], q1["1"][1], r18["1"][0], r18["1"][1])
    sb.add_junction(r18["1"][0], q1["1"][1])
    sb.add_wire(r18["1"][0], q1["1"][1], r18["1"][0] - 5.08, q1["1"][1])
    sb.add_global_label("BEEPER", r18["1"][0] - 5.08, q1["1"][1], angle=180)
    sb.add_wire(r18["2"][0], r18["2"][1], r18["2"][0], r18["2"][1] + 2.54)
    sb.add_power("GND", r18["2"][0], r18["2"][1] + 2.54)
    sb.add_wire(q1["2"][0], q1["2"][1], q1["2"][0], q1["2"][1] + 2.54)
    sb.add_power("GND", q1["2"][0], q1["2"][1] + 2.54)
    sb.add_wire(q1["3"][0], q1["3"][1], q1["3"][0] + 5.08, q1["3"][1])
    sb.add_global_label("BZ_NEG", q1["3"][0] + 5.08, q1["3"][1], angle=0)

    pad_defs = [
        ("TP1", "RX_5V", "+5V", 419.10, 314.96, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP2", "RX_GND", "GND", 419.10, 325.12, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP3", "RX_TX2", "UART2_TX", 419.10, 335.28, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP4", "RX_RX2", "UART2_RX", 419.10, 345.44, "TestPoint:TestPoint_Pad_1.0x1.0mm"),

        ("TP5", "GPS_5V", "+5V", 459.74, 314.96, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP6", "GPS_GND", "GND", 459.74, 325.12, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP7", "GPS_TX3", "UART3_TX", 459.74, 335.28, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP8", "GPS_RX3", "UART3_RX", 459.74, 345.44, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP9", "I2C_SCL", "I2C1_SCL", 459.74, 355.60, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP10", "I2C_SDA", "I2C1_SDA", 459.74, 365.76, "TestPoint:TestPoint_Pad_1.0x1.0mm"),

        ("TP11", "BZ+", "+5V", 500.38, 314.96, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP12", "BZ-", "BZ_NEG", 500.38, 325.12, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP13", "LED_STRIP", "LED_STRIP", 500.38, 335.28, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP14", "TX4", "UART4_TX", 500.38, 345.44, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP15", "TX6", "UART6_TX", 500.38, 355.60, "TestPoint:TestPoint_Pad_1.0x1.0mm"),

        ("TP16", "SWD_3V3", "+3V3", 541.02, 314.96, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP17", "SWD_GND", "GND", 541.02, 325.12, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP18", "SWDIO", "SWDIO", 541.02, 335.28, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
        ("TP19", "SWCLK", "SWCLK", 541.02, 345.44, "TestPoint:TestPoint_Pad_1.0x1.0mm"),
    ]
    for ref, val, net, px, py, fp in pad_defs:
        tp = sb.place("Connector:TestPoint", ref, val, fp, px, py, rot=0, ref_offset=(-5.08, -1.27), val_offset=(-5.08, 1.27))
        sb.add_wire(tp["1"][0], tp["1"][1], tp["1"][0] + 5.08, tp["1"][1])
        if net in {"GND", "+3V3", "+5V", "+BATT", "VBUS"}:
            if net == "GND":
                sb.add_power("GND", tp["1"][0] + 5.08, tp["1"][1], rot=90)
            else:
                sb.add_power(net, tp["1"][0] + 5.08, tp["1"][1], rot=270)
        else:
            sb.add_global_label(net, tp["1"][0] + 5.08, tp["1"][1], angle=0)

    # =========================================================================
    # SECTION 6: MECHANICAL MOUNTING HOLES & DESIGN NOTES
    # =========================================================================
    sb.add_box(20.32, 274.32, 396.24, 396.24, "6. MECHANICAL (20x20mm M3 MOUNTING HOLES) & DESIGN NOTES")
    for idx, mx in enumerate([45.72, 76.20, 106.68, 137.16], start=1):
        sb.place("Mechanical:MountingHole", f"H{idx}", "MountingHole_3.2mm_M3", "MountingHole:MountingHole_3.2mm_M3", mx, 304.80, in_bom=False)

    sb.add_note(45.72, 330.20, "Target: Betaflight 4.5+ MINIF405_HD (STM32F405RGT6, 8MHz HSE)")
    sb.add_note(45.72, 337.82, "Board: 30.5x30.5mm 4-Layer ENIG Matte-Black PCB (20x20mm M3, 3.2mm mounting holes)")
    sb.add_note(45.72, 345.44, "Assembly: Compact Double-Sided SMT (67 mounted parts, ~$8-10/unit BOM + 4L PCB)")
    sb.add_note(45.72, 353.06, "Power: 2S-6S VBAT -> TPS54302 5V/3A Buck + AP2112K 3.3V LDO; JP1 selects VTX +BATT/+5V")

    SCH_PATH.write_text(sb.build(), encoding="utf-8")
    print(f"Wrote {SCH_PATH}")

    res = subprocess.run(
        [str(KICAD_CLI), "sch", "erc", "--severity-all", "--format", "json", "-o", str(ERC_PATH), str(SCH_PATH)],
        capture_output=True,
        text=True,
    )
    print(f"ERC exit code: {res.returncode}")
    if res.stdout:
        print(res.stdout)
    if res.stderr:
        print(res.stderr)

    data = json.loads(ERC_PATH.read_text(encoding="utf-8"))
    violations = []
    for sheet in data.get("sheets", []):
        violations.extend(sheet.get("violations", []))
    errors = [v for v in violations if v["severity"] == "error"]
    warnings = [v for v in violations if v["severity"] == "warning"]
    print(f"ERC Summary: {len(errors)} errors, {len(warnings)} warnings")
    for v in violations[:20]:
        print(f"  [{v['severity'].upper()}] {v['type']}: {v['description']}")
        for item in v.get("items", [])[:3]:
            print(f"      -> {item.get('description')} @ {item.get('pos')}")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
