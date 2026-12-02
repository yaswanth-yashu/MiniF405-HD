# MiniF405-HD

Open-source `30.5 x 30.5 mm` mounted (`38.0 x 38.0 mm` PCB) drone flight controller designed in KiCad 10 for Digital HD quads (`2S` to `6S` LiPo).

Most off-the-shelf F405 flight controllers cost 35 to 60 USD and still carry legacy analog OSD hardware (`AT7456E`) that Digital HD pilots never use. I built MiniF405-HD (`rev 1.1`) with KiCad 10 and AI-assisted generation while driving the cost tradeoffs, checking all 4 copper layers, sizing high-current switching pours, and verifying ERC and DRC rules. Every file here is real CAD and firmware config output, and this repo stays open about what is finished in KiCad and what still waits on physical boards.

[Interactive study guide (GitHub Pages)](https://yaswanth-yashu.github.io/MiniF405-HD/) | [Hardware architecture](docs/ARCHITECTURE.md) | [Design notes and test plan](docs/STUDY_GUIDE.md)

![MiniF405-HD rev 1.1 pinout and wiring diagram](media/06_pinout_diagram.png)

## Where this project stands

The `rev 1.1` CAD design, checks, and fabrication outputs are done. No physical board has been fabricated, soldered, flashed, or flown yet.

### Done

- Full `rev 1.1` schematic in KiCad 10.0.8 (`105` parts across `89` nets, `0` ERC errors and `0` ERC warnings in `hardware/erc_report.json`).
- 4-layer single-sided SMT PCB (`38.0 x 38.0 mm` outline, `30.5 x 30.5 mm` M3 pattern with `4.0 mm` holes for soft-mount grommets, ENIG gold finish).
- Clean DRC run with schematic parity checked (`0` errors, `0` unconnected items, `134` warnings in `hardware/drc_report.json` for silkscreen clearances and single-layer via/stub flags).
- Unbroken inner ground planes on both `In1.Cu` and `In2.Cu` (`Sig+Pwr / GND / GND / Sig+Pwr` stackup, `0` routed signal or power tracks on inner layers, stitched with `69` direct `GND` vias).
- 6S-safe power stage using `TPS54360DDA` (`4.5` to `60 V`), `B360A` Schottky catch diode, `SWPA6045S` `8.2 uH / 5 A` `6 x 6 mm` inductor, input `SMBJ28A` TVS right next to `J1`, and full-connect `F.Cu` copper pours on `+BATT`, `+5V`, `VTX_PWR`, and the switch node.
- Isolated `ICM-42688-P` gyro on `F.Cu` (`CW0_DEG`), fed by its own dedicated `AP2112K-3.3` LDO (`U8`) plus `32 kHz` `CLKIN` drive on `PA15`, discrete `2N7002` SBUS inverter on `UART6_RX`, dual `B5819W` USB OR-ing diodes blocking `+BATT` back-feed, `PB6` (`TIM4_CH1`) Motor 4 pin avoiding DMA1 Stream 4 collision with `SPI2` Blackbox, and inline `USBLC6-2SC6` ESD on `F.Cu`.
- Complete fabrication export in `fab/`: Gerbers and Excellon drills (`14` files), grouped BOM (`64` line items, `101` BOM entries excluding mounting holes), Pick-and-Place CPL (`80` top SMT placements, `0` bottom SMT placements), and 3D STEP model (`5.6 MB`).
- Betaflight unified target header at `firmware/MINIF405_HD/config.h`.

### Not done yet

- Ordering bare boards and single-sided SMT assembly from a fab house (JLCPCB / PCBWay).
- Bench smoke-stopper bring-up and unloaded rail checks (`5.0 V` buck output, `3.3 V` dual LDO outputs, ripple under load with an oscilloscope).
- Compiling and flashing Betaflight `MINIF405_HD` over USB DFU and checking `ICM-42688-P` (`CW0_DEG` + `CLKIN`), `BMP280`, and `W25Q128` probe in Configurator.
- Bidirectional DShot + Blackbox simultaneous DMA test, motor spin checks, tethered hover tuning, and outdoor flight tests.

## Hardware specification

| Part or spec | Choice on MiniF405-HD rev 1.1 | Notes |
|---|---|---|
| MCU | STM32F405RGT6 (168 MHz, 1 MB Flash, LQFP-64) | Keeps BOM cost low while leaving 5 UARTs available |
| Gyro and accel | ICM-42688-P on `SPI1` (`CW0_DEG` on `F.Cu`) | Dedicated `AP2112K-3.3` LDO (`U8`) plus `PA15` `TIM2_CH1` `32 kHz` `CLKIN` |
| Barometer | Bosch BMP280 on `I2C1` | Moved to top side (`F.Cu`) away from hot 4-in-1 ESCs |
| Blackbox flash | W25Q128JVSIQ (16 MB) on `SPI2` | `MOTOR4` moved to `PB6` (`TIM4_CH1`) to avoid DMA1 Stream 4 conflict |
| Main 5 V regulator | TPS54360DDA synchronous/nonsync buck (`5 V / 3.5 A`, `60 V` max) | `B360A` catch diode, `SWPA6045S` `8.2 uH / 5 A` `6 x 6 mm` inductor, `SMBJ28A` TVS at `J1` |
| Logic 3.3 V rail | Second AP2112K-3.3TRG1 (`U6`) | Powers MCU, flash, and barometer separately from gyro `U8` |
| USB interface | USB Type-C (`5.1k` CC pulldowns) | Inline `F.Cu` `USBLC6-2SC6` ESD, dual `B5819W` OR-ing blocks back-feed, `BOOT0` DFU button |
| Digital HD VTX plug | 6-pin JST-SH 1.0 mm (`J2`) + `TP20`/`TP21` | `UART1` MSP DisplayPort, discrete `2N7002` inverter for `UART6_RX` SBUS, `JP1` (`VBAT`/`5V`) or external BEC via `TP20`/`TP21` |
| 4-in-1 ESC plug | 8-pin JST-SH 1.0 mm (`J1`) | `VBAT`, `GND`, `M1` (`PB0`), `M2` (`PB1`), `M3` (`PB5`), `M4` (`PB6`), `CURR_ADC`, `UART4_RX` |
| Size and mount | `38.0 x 38.0 mm`, `30.5 x 30.5 mm` M3 (`4.0 mm` holes) | 4-layer FR4, `1.6 mm`, 100% single-sided `F.Cu` SMT (`80` top, `0` bottom) |

## Layer stack and board views

| Top 3D view (`F.Cu`) | Bottom 3D view (`B.Cu`) |
|---|---|
| ![Top 3D view](media/03_pcb_3d_top.png) | ![Bottom 3D view](media/05_pcb_3d_bottom.png) |

`rev 1.1` moves every component onto `F.Cu` (`80` SMT placements, `0` bottom parts) and locks both `In1.Cu` and `In2.Cu` as solid unbroken ground planes (`Sig+Pwr / GND / GND / Sig+Pwr`). High-current buck switching stays in the upper-left corner with `F.Cu` copper pours while the `ICM-42688-P` sits on the quiet upper-right island over solid ground copper.

![MiniF405-HD rev 1.1 combined layout](media/07_kicad_pcb_editor.png)

![4-layer copper breakdown](media/02_pcb_layers_grid.png)

<details>
<summary>Schematic capture and combined 2D layout</summary>

![Schematic capture](media/01_schematic.png)
![Combined 2D layout](media/02_pcb_2d_layout.png)

</details>

## What changed from rev 1.0 to rev 1.1

1. Up-rated buck converter for real 6S voltage spikes. Swapped `TPS54302` (`28 V` operating / `30 V` max) and the `4 x 4 mm` inductor for `TPS54360DDA` (`60 V` operating / `65 V` max), `B360A` `60 V` Schottky, and a `6 x 6 mm` `SWPA6045S` `8.2 uH / 5 A` inductor, with `F.Cu` copper pours on `+BATT`, `+5V`, `VTX_PWR`, and the switch node.
2. Fixed the DMA1 Stream 4 collision. Moved `MOTOR4` from `PB4` (`TIM3_CH1`, which shares DMA1 Stream 4 with `SPI2_TX`) to `PB6` (`TIM4_CH1`, DMA1 Stream 0) so Bidirectional DShot and Blackbox logging run without conflict.
3. Isolated the gyro supply and orientation. Added a dedicated `AP2112K-3.3` LDO (`U8`) strictly for `ICM-42688-P`, added `32 kHz` `CLKIN` support from `PA15`, moved `U2` to `F.Cu` (`CW0_DEG`), and removed the exposed `3V3` SWD pad so shorts on the bench cannot hit the IMU.
4. Added discrete SBUS hardware inversion and USB isolation. Built a `2N7002` inverter (`Q2`) ahead of `UART6_RX` (`PC7`) because STM32F405 UARTs cannot invert RX in silicon, and added dual `B5819W` OR-ing (`D2`/`D3`) so USB `VBUS` feeds only `VCC_5V_LOGIC` without back-feeding `+BATT` or powering high-draw VTX/buzzer rails.
5. Switched to single-sided `F.Cu` SMT and `Sig+Pwr / GND / GND / Sig+Pwr`. Expanded the board to `38.0 x 38.0 mm` with `4.0 mm` M3 silicone-grommet mounting holes (`30.5 x 30.5 mm` pitch), moved `USBLC6-2SC6` (`U7`) directly behind `J3` on `F.Cu`, moved `BMP280` off the ESC-facing bottom side, enlarged edge solder pads to `1.25 x 1.85 mm` (`1.55 x 2.00 mm` on `TP20`/`TP21`), moved `BEEPER` from `PC13` to `PB3` with a `1N4148W` flyback diode (`D4`), and added `100 nF` (`C25`) filtering on `VBAT_ADC`.

## Repository layout

```text
MiniF405-HD/
├── docs/
│   ├── index.html               # Interactive GitHub Pages study guide
│   ├── ARCHITECTURE.md          # Complete STM32 pinout, power tree, and BOM summary
│   ├── STUDY_GUIDE.md           # Plain-spoken design decisions, fixes, and test roadmap
│   └── assets/                  # Static PNGs used by GitHub Pages
├── fab/
│   ├── MiniF405_HD_gerbers.zip  # 4-layer Gerbers + Excellon drill archive
│   ├── MiniF405_HD_BOM.csv      # Bill of materials (64 grouped rows)
│   ├── MiniF405_HD_CPL.csv      # Top-only SMT pick-and-place coordinates (80 parts)
│   ├── MiniF405_HD.step         # Full 3D board + component assembly
│   └── gerbers/                 # Unpacked Gerber and drill map files
├── firmware/
│   └── MINIF405_HD/config.h     # Betaflight 4.5+ unified target header (untested on silicon)
├── hardware/
│   ├── MiniF405_HD.kicad_sch    # Schematic (105 parts, 89 nets, 0 ERC errors)
│   ├── MiniF405_HD.kicad_pcb    # 4-layer board (0 DRC errors, 0 unconnected)
│   ├── MiniF405_HD.kicad_pro    # KiCad 10 project constraints and netclasses
│   ├── MiniF405_HD.kicad_sym    # Custom ICM-42688-P symbol
│   └── erc_report.json, drc_report.json
├── media/                       # Full-resolution schematic, 2D layer, 3D, and pinout PNGs
└── scripts/
    ├── generate_schematic.py    # Scripted KiCad schematic generator
    ├── generate_pcb.py          # Automated placement, DSN/SES routing, and A* cleanup
    ├── render_layers.py         # Layer-by-layer PNG exporter
    └── render_pinout.py         # Pinout and placement diagram generator
```

## Studying and rebuilding this repo

You do not need special setup to read the design:

1. Open [docs/STUDY_GUIDE.md](docs/STUDY_GUIDE.md) or load the GitHub Pages site (`docs/index.html`) in any browser to inspect all 4 copper layers, the power tree, and the `rev 1.1` fixes.
2. Open `hardware/MiniF405_HD.kicad_pro` in KiCad 10 to trace nets between the schematic and PCB.
3. To enable the study site on your own GitHub fork, open Settings then Pages, pick Deploy from a branch, and select `main` with `/docs`.
4. For the full testing steps needed before putting this board in the air, see the bench-to-flight checklist in [docs/STUDY_GUIDE.md](docs/STUDY_GUIDE.md).
