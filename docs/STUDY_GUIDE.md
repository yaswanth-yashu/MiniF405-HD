# MiniF405-HD design notes and study guide

This guide walks through how MiniF405-HD works, why specific parts and layout choices were made, what bugs came up during design, and what testing still has to happen once physical boards are built.

## How the board works

A flight controller has one main job: read motion and orientation sensors several thousand times per second, compute motor corrections in the MCU, and send DShot commands to the 4-in-1 ESC without dropping samples or rebooting under voltage sag.

### 1. Power path (2S to 6S battery down to 3.3 V)

1. Battery power (`+BATT`, `6.5 V` to `26 V`) enters through pin 1 of the 8-pin ESC connector (`J1`). Thick battery XT30 or XT60 leads solder onto the 4-in-1 ESC itself; the flight controller only carries MCU, receiver, GPS, and optional VTX power.
2. `D1` (`SMBJ28A` TVS diode) sits right near the input to clamp inductive voltage spikes above `28 V` when motors brake aggressively.
3. `U5` (`TPS54302DDCR`) and `L1` (`10 uH`) step `+BATT` down to `+5V` (rated up to `3 A`) for receivers, GPS modules, buzzer, LED strip, and optional 5 V VTX setups.
4. When you plug in USB Type-C (`J3`), `VBUS` feeds the `+5V` rail through a Schottky diode (`D2`, `B5819W`) so you can configure Betaflight on the bench without a battery plugged in, without back-feeding USB into `+BATT`.
5. `U6` (`AP2112K-3.3`) regulates `+5V` down to a quiet `+3V3` rail for `U1` (STM32F405), `U2` (ICM-42688-P gyro), `U3` (16 MB flash), and `U4` (BMP280 barometer). `VDDA` on the MCU gets extra RC/bead filtering to keep `VBAT` and current ADC readings stable.

### 2. Signal flow in Betaflight

- **IMU (`SPI1`, `U2`):** `ICM-42688-P` runs on `PA5/PA6/PA7` (`CS` on `PA4`, interrupt `INT1` on `PC4`) so the gyro loop runs independently of flash logging.
- **Blackbox (`SPI2`, `U3`):** `W25Q128` logs flight data on `PB12..PB15` without sharing bandwidth with `SPI1`.
- **Motors (`TIM3`, `J1`):** `PB0`, `PB1`, `PB5`, and `PB4` drive `M1` through `M4`.
- **Telemetry and peripherals:** `UART1` talks MSP DisplayPort to the Digital HD VTX (`J2`), `UART2` takes ELRS/CRSF on top edge pads, `UART3` connects a GPS (`TX3`/`RX3`) alongside `I2C1` (`PB8`/`PB9`), `UART4_RX` (`PA1`) reads ESC telemetry from `J1`, and `UART6_RX` (`PC7`) reads SBUS/HDL from the VTX plug.

## Why 4 layers instead of 2

Trying to pack an LQFP-64 MCU, a switching buck converter, 2 JST connectors, USB-C, 3 sensors, and 19 edge solder pads into `30.5 x 30.5 mm` on 2 layers forces long detours and splits the ground return path. Going to 4 layers adds modest cost at low prototype runs while solving two real problems:

| Layer | Role on MiniF405-HD | Routed segments | Why it matters |
|---|---|---:|---|
| `F.Cu` (Top) | MCU (`U1`), 5V buck (`U5`, `L1`), USB-C (`J3`), ESC (`J1`), VTX (`J2`) | 383 | Keeps high-current buck switching and plugs on one face |
| `In1.Cu` (Inner 1) | Solid unbroken `GND` plane | 0 | Zero cutting traces means short return currents and lower EMI into the gyro |
| `In2.Cu` (Inner 2) | Inner power drops and cross-under signals | 164 | Lets UART, SPI, and power nets cross without slicing `In1.Cu` |
| `B.Cu` (Bottom) | Gyro (`U2`), Baro (`U4`), Flash (`U3`), 3.3V LDO (`U6`), ESD (`U7`), TVS (`D1`), 19 pads | 520 | Places the gyro away from the buck inductor with direct GND via stitching |

## Problems we hit and how we fixed them

### Problem 1: Power tracks were too thin under default netclasses
The initial autorouted pass used `0.14 mm` tracks on everything, including `+BATT`, `+5V`, and the buck switch node. Thin tracks add resistance, voltage drop, and heating if a 5 V peripheral or VTX pulls sustained current.

**Fix:** Added explicit width rules in `scripts/generate_pcb.py` (`0.35 mm` on `+BATT`, `+5V`, `VTX_PWR`, and `Net-(U5-SW)`, and `0.25 mm` on `VBUS`) and re-ran DRC.

### Problem 2: Traces cutting through the inner ground plane
Automated routing will happily use `In1.Cu` as just another signal layer, slicing up the ground plane right underneath the MCU and gyro.

**Fix:** Locked `In1.Cu` out of signal/power routing in the DSN export (`protect` / layer rule in `generate_pcb.py`) and added `39` direct `GND` vias. The final board has `0` routed segments on `In1.Cu`.

### Problem 3: Legacy analog OSD cost too much space and money
Keeping an `AT7456E` analog OSD IC meant fitting a 28-pin TSSOP chip, analog filters, and video sync passives onto an already crowded `20 x 20 mm` layout.

**Fix:** Targeted modern Digital HD systems (DJI O3, Walksnail, HDZero) using `MSP DisplayPort` over `UART1` on a 6-pin JST-SH port (`J2`), with `JP1` selecting `VBAT` (default) or `+5V`.

### Problem 4: Empty USB-C geometry in the 3D STEP file
Early 3D renders and STEP exports showed bare pads where `J3` (USB-C) belonged because KiCad's default path did not resolve the connector STEP file.

**Fix:** Updated the footprint 3D path to point directly to KiCad 10's installed `USB_C_Receptacle_GCT_USB4105-xx-A_16P_TopMnt_Horizontal.step` model and re-exported `fab/MiniF405_HD.step`.

### Problem 5: Overlapping labels in the pinout guide
Early versions of `06_pinout_diagram.png` had narrow side margins, shared vertical elbows on the left column, `U1` crossing `U5`, and the `JP1` jumper card covering component badges.

**Fix:** Widened the canvas to `2720 x 1360` in `scripts/render_pinout.py`, gave each callout its own elbow spacing, routed `U1` out the upper-right, and placed `JP1` in the open top-right corner of the bottom panel so zero lines cross.

## Verification results vs. remaining unknowns

| Check | Status | Actual result on files in this repo |
|---|---|---|
| Schematic ERC (`kicad-cli sch erc --severity-all`) | Done | `0` errors, `0` warnings (`hardware/erc_report.json`) |
| PCB DRC (`kicad-cli pcb drc --schematic-parity --severity-all`) | Done | `0` errors, `0` unconnected items, `4` silkscreen height/clearance warnings (`hardware/drc_report.json`) |
| Fabrication export | Done | Gerbers, drill files, `56`-row BOM (`86` items), `66`-row CPL, and `MiniF405_HD.step` in `fab/` |
| Betaflight firmware compile | Not done yet | Pin mapping exists in `firmware/MINIF405_HD/config.h`; needs clean build inside `betaflight` repo |
| Physical bring-up and smoke test | Not done yet | Needs multimeter short check, current-limited bench PSU at 12 V to 25 V, and scope ripple measurement on `5V` and `3V3` |
| Sensor, blackbox, and USB checks | Not done yet | Needs DFU boot button check, Configurator gyro orientation check (`CW0_DEG`), barometer response, and flash erase/read test |
| Tethered hover and flight tests | Not done yet | Needs vibration spectrum analysis from Blackbox before untethered outdoor flight |

## Bring-up plan when the first boards arrive

Never power a new custom PCB directly from a LiPo battery. Follow this sequence on the bench first:

1. **Cold resistance check:** Probe `+BATT` to `GND`, `+5V` to `GND`, and `+3V3` to `GND` with a multimeter before plugging anything in.
2. **USB only first:** Plug into USB-C through a current-limited hub. Confirm `+5V` reads near `4.7 V` (after the `D2` Schottky drop) and `+3V3` reads `3.30 V`, hold `BOOT0` (`SW1`), and verify STM32 DFU enumeration.
3. **Flash firmware and verify sensors:** Compile Betaflight with `MINIF405_HD/config.h`, flash over DFU, and check in Betaflight Configurator that `ICM-42688-P`, `BMP280`, and `W25Q128` initialize and the 3D model tilts cleanly in every axis.
4. **Current-limited battery test:** Connect a `12 V` bench power supply set to `200 mA` current limit (or a smoke stopper) to `J1` (`+BATT`/`GND`) with no VTX or ESC motors spinning. Verify `U5` outputs `5.0 V` cleanly and check switching ripple on an oscilloscope.
5. **Props-off ESC and receiver test:** Wire an ELRS receiver on `UART2` and a 4-in-1 ESC on `J1`, spin each motor in the Motor tab with propellers removed, and verify `VBAT` and current scaling.
6. **Tethered hover and blackbox FFT check:** Conduct a short low hover over grass or a test stand, pull the Blackbox log from `W25Q128`, and inspect raw gyro noise before doing full PID/filter tuning or GPS flights.
