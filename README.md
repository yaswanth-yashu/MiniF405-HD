# MiniF405-HD

Open-source 20 x 20 mm drone flight controller designed in KiCad 10 for micro and sub-250 g Digital HD quads (2S to 6S LiPo).

Most off-the-shelf 20 x 20 mm F405 flight controllers cost 35 to 60 USD and still carry legacy analog OSD hardware (`AT7456E`) that Digital HD pilots never use. I built MiniF405-HD with KiCad 10 and AI-assisted generation while driving the cost tradeoffs, checking all 4 copper layers, auditing current track widths and noise isolation, and running ERC/DRC checks. Every file here is real CAD and firmware config output, and this repo stays open about what is finished in KiCad and what still waits on physical boards.

[Study guide page (`docs/index.html`)](docs/index.html) | [Hardware architecture](docs/ARCHITECTURE.md) | [Design notes and test plan](docs/STUDY_GUIDE.md)

![MiniF405-HD pinout and wiring diagram](media/06_pinout_diagram.png)

## Where this project stands

The CAD design, checks, and fabrication outputs are done. No physical board has been fabricated, soldered, flashed, or flown yet.

### Done

- Full schematic in KiCad 10.0.8 (90 parts across 81 nets, 0 ERC errors and 0 ERC warnings in `hardware/erc_report.json`).
- 4-layer PCB layout (`30.5 x 30.5 mm`, `20 x 20 mm` M3 mounting) with matte black soldermask and ENIG finish.
- Clean DRC run with schematic parity checked (`0` errors, `0` unconnected items, `4` minor silkscreen height/clearance warnings in `hardware/drc_report.json`).
- Unbroken inner ground plane on `In1.Cu` (`0` routed signal or power tracks cutting across `In1.Cu`, stitched with `39` direct GND vias).
- Wider `0.35 mm` copper traces on `+BATT`, `+5V`, `VTX_PWR`, and the buck switch node (`U5-SW`), plus `0.25 mm` on `VBUS`.
- Complete fabrication export in `fab/`: Gerbers, Excellon drill files, grouped BOM (`56` line items, `86` total entries), Pick-and-Place CPL (`66` SMT placements), and 3D STEP model (`5.3 MB`).
- Betaflight unified target header at `firmware/MINIF405_HD/config.h`.

### Not done yet

- Ordering bare boards and SMT assembly from a fab house (JLCPCB / PCBWay).
- Bench smoke-stopper bring-up and unloaded rail checks (`5.0 V` buck output, `3.3 V` LDO output, ripple under load with an oscilloscope).
- Compiling and flashing Betaflight `MINIF405_HD` over USB DFU and verifying `ICM-42688-P`, `BMP280`, and `W25Q128` probe in Configurator.
- Motor spin checks, blackbox gyro noise spectrum logging, tethered hover tuning, and outdoor flight tests.

## Hardware specification

| Part or spec | Choice on MiniF405-HD | Notes |
|---|---|---|
| MCU | STM32F405RGT6 (168 MHz, 1 MB Flash, LQFP-64) | F405 keeps BOM cost low while leaving 5 usable UARTs free |
| Gyro and accel | ICM-42688-P on `SPI1` | Bottom side (`B.Cu`), fed by `AP2112K` 3.3 V LDO with local decoupling |
| Barometer | Bosch BMP280 on `I2C1` | External `SCL`/`SDA` edge pads share `I2C1` for GPS compass |
| Blackbox flash | W25Q128JVSIQ (16 MB) on `SPI2` | Standard SPI NOR flash for Betaflight logging |
| Main 5 V regulator | TPS54302DDCR synchronous buck (5 V / 3 A) | `2S` to `6S` (`4.5 V` to `28 V` rating), `SMBJ28A` TVS on `+BATT` |
| Logic 3.3 V rail | AP2112K-3.3TRG1 (600 mA LDO) | Feeds MCU, IMU, barometer, and flash |
| USB interface | USB Type-C (`5.1k` CC pulldowns) | `USBLC6-2SC6` ESD array, `B5819W` Schottky power OR-ing, `BOOT0` DFU button |
| Digital HD VTX plug | 6-pin JST-SH 1.0 mm (`J2`) | `UART1` MSP DisplayPort, `UART6_RX` SBUS/HDL, `JP1` selects `VBAT` or `5V` |
| 4-in-1 ESC plug | 8-pin JST-SH 1.0 mm (`J1`) | `VBAT`, `GND`, `M1` to `M4` (`TIM3`), `CURR_ADC`, `UART4_RX` ESC telemetry |
| Size and mount | `30.5 x 30.5 mm`, `20 x 20 mm` M3 (`3.2 mm` holes) | 4-layer FR4, `1.6 mm` thickness |
| Estimated low-qty cost | About 8 to 10 USD per board (parts + 4L PCB) | Excludes shipping and PCBA setup fees; dropping `AT7456E` analog OSD saves cost and space |

## Layer stack and board views

| Top 3D view (`F.Cu`) | Bottom 3D view (`B.Cu`) |
|---|---|
| ![Top 3D view](media/03_pcb_3d_top.png) | ![Bottom 3D view](media/05_pcb_3d_bottom.png) |

Splitting the board across 4 copper layers solved most of the congestion inside `30.5 x 30.5 mm`. High-current switching and connectors sit on `F.Cu`, `In1.Cu` stays a continuous ground reference plane, `In2.Cu` handles cross-under routing for power and signals, and sensitive digital sensors sit on `B.Cu`.

![MiniF405-HD final 4-layer PCB inside KiCad 10 PCB Editor](media/07_kicad_pcb_editor.png)

![4-layer copper breakdown](media/02_pcb_layers_grid.png)

<details>
<summary>Schematic capture and combined 2D copper SVG</summary>

![Schematic capture](media/01_schematic.png)
![Combined 2D layout](media/02_pcb_2d_layout.png)

</details>

## What we ran into and fixed while building it

1. Analog OSD would not fit at low cost. Putting an `AT7456E` chip and analog video passives onto a `20 x 20 mm` board drives up BOM cost and eats routing space. Dropping analog OSD for a 6-pin Digital HD JST-SH port freed space around the MCU and cut roughly 3 USD per unit.
2. Switching noise sat too close to the gyro path. Earlier layouts risked pulling noisy `+5V` buck return currents across the gyro area. Moving the `TPS54302` buck stage (`U5`, `L1`) to the left edge of `F.Cu` and locking `In1.Cu` so zero traces cut the ground plane keeps return loops short and shields the `ICM-42688-P` on `B.Cu`.
3. Default autorouted tracks were too thin for power rails. Default signal width (`0.14 mm`) works for SPI and UARTs, not for `VBAT`, `5V`, or a VTX feed. We added explicit KiCad netclasses so `+BATT`, `+5V`, `VTX_PWR`, and `U5-SW` route at `0.35 mm`, and `VBUS` routes at `0.25 mm`.
4. USB-C had empty geometry in the 3D STEP export. KiCad exported empty space for the USB-C housing until the footprint pointed to the installed KiCad 10 GCT `USB4105` 3D STEP model.
5. The first pinout diagram had overlapping labels. Early versions stacked badges, crossed leader wires, and covered labels with the `JP1` jumper inset. Rebuilding `scripts/render_pinout.py` widened the layout to `2720 x 1360` and moved `JP1` to the clear top-right slot with zero crossing lines.

## Repository layout

```text
MiniF405-HD/
├── .github/workflows/pages.yml  # GitHub Actions deployment for GitHub Pages
├── docs/
│   ├── index.html               # Interactive GitHub Pages study guide
│   ├── ARCHITECTURE.md          # Complete STM32 pinout, power tree, and BOM table
│   ├── STUDY_GUIDE.md           # Plain-spoken design decisions, fixes, and test roadmap
│   └── assets/                  # Static PNGs used by GitHub Pages
├── fab/
│   ├── MiniF405_HD_gerbers.zip  # 4-layer Gerbers + Excellon drill archive
│   ├── MiniF405_HD_BOM.csv      # Bill of materials (56 grouped rows)
│   ├── MiniF405_HD_CPL.csv      # SMT pick-and-place coordinates (66 parts)
│   ├── MiniF405_HD.step         # Full 3D board + component assembly
│   └── gerbers/                 # Unpacked Gerber and drill map files
├── firmware/
│   └── MINIF405_HD/config.h     # Betaflight 4.5+ unified target header (untested on silicon)
├── hardware/
│   ├── MiniF405_HD.kicad_sch    # Schematic (0 ERC errors)
│   ├── MiniF405_HD.kicad_pcb    # 4-layer board (0 DRC errors, 0 unconnected)
│   ├── MiniF405_HD.kicad_pro    # KiCad 10 project constraints and netclasses
│   ├── MiniF405_HD.kicad_sym    # Custom ICM-42688-P symbol
│   └── erc_report.json, drc_report.json
├── media/                       # Full-resolution schematic, 2D layer, 3D, and pinout PNGs
└── scripts/
    ├── generate_schematic.py    # Scripted KiCad schematic generator
    ├── generate_pcb.py          # Automated placement, DSN/SES routing, and A* cleanup
    ├── render_layers.py         # Layer-by-layer PNG exporter
    └── render_pinout.py         # Pinout and wiring diagram generator
```

## Studying and rebuilding this repo

You do not need special setup to read the design:

1. Open [docs/STUDY_GUIDE.md](docs/STUDY_GUIDE.md) or load the GitHub Pages site (`docs/index.html`) in any browser to inspect all 4 copper layers, the power tree, and the challenges solved.
2. Open `hardware/MiniF405_HD.kicad_pro` in KiCad 10 to trace nets between the schematic and PCB.
3. To enable the study site on your own GitHub fork, open **Settings > Pages**, pick **Deploy from a branch** (`main` and `/docs`), or use the included `.github/workflows/pages.yml` GitHub Actions workflow.
4. For the full testing steps needed before putting this board in the air, see the bench-to-flight checklist in [docs/STUDY_GUIDE.md](docs/STUDY_GUIDE.md).
