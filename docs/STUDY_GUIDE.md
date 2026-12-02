# MiniF405-HD design notes and study guide

This guide walks through how MiniF405-HD (`rev 1.1`) works, why specific parts and layout choices were changed after review, and what testing still has to happen once physical boards are built.

## How the board works

A flight controller reads motion and pressure sensors thousands of times per second, runs the Betaflight PID loop in the MCU, and outputs Bidirectional DShot motor commands to the 4-in-1 ESC without dropping samples or rebooting under voltage sag.

### 1. Power path (2S to 6S battery down to dual 3.3 V rails)

1. Battery power (`+BATT`, `6.5 V` to `26 V`) enters through pin 1 of the 8-pin ESC connector (`J1`). Thick XT30 or XT60 battery wires solder onto the 4-in-1 ESC itself; the flight controller only carries MCU, receiver, GPS, and optional VTX power.
2. `D1` (`SMBJ28A` TVS diode) sits right next to `J1` on `F.Cu` to keep surge inductance low. `U5` is a `TPS54360DDA` (`4.5 V` to `60 V` operating, `65 V` absolute max) paired with a `B360A` `60 V` catch diode (`D5`) and a `6 x 6 mm` `SWPA6045S` `8.2 uH / 5 A` inductor (`L1`) so `6S` ESC regenerative braking spikes have generous headroom.
3. Plugging in USB Type-C (`J3`) powers `VCC_5V_LOGIC` through `D2` (`B5819W`) while `D3` blocks current from flowing backwards into the `+5V` buck output, `L1`, `+BATT`, a 5 V VTX, or the buzzer.
4. Two independent `AP2112K-3.3` LDOs drop `VCC_5V_LOGIC` to `3.3 V`: `U6` feeds `STM32F405RGT6`, `W25Q128` flash, and `BMP280`, while `U8` feeds strictly `ICM-42688-P` (`U2`) so SPI flash writes and MCU switching noise stay off the gyro rail.

### 2. Signal flow in Betaflight

- IMU (`SPI1`, `U2`): `ICM-42688-P` sits right-side up on `F.Cu` (`CW0_DEG`) on `PA5/PA6/PA7` (`CS` on `PA4`, `INT1` on `PC4`), with `PA15` (`TIM2_CH1`) wired to `CLKIN` through a `33 ohm` resistor (`R22`) for hardware clock sync.
- Blackbox (`SPI2`, `U3`): `W25Q128` logs flight data on `PB12` to `PB15`.
- Motors (`TIM3` and `TIM4`, `J1`): `M1` (`PB0`), `M2` (`PB1`), and `M3` (`PB5`) stay on `TIM3`, while `M4` moves to `PB6` (`TIM4_CH1`, DMA1 Stream 0) so `SPI2_TX` on DMA1 Stream 4 never collides with Bidirectional DShot telemetry.
- Telemetry, inverted SBUS, and peripherals: `UART1` carries MSP DisplayPort to `J2`, `UART6_RX` (`PC7`) receives hardware-inverted SBUS from `J2` pin 6 through `2N7002` `Q2`, `UART2` takes ELRS/CRSF on `TP3`/`TP4`, `UART3` connects GPS beside `I2C1` (`PB8`/`PB9`), and `UART4_RX` (`PA1`) reads ESC telemetry from `J1`.

## Why Sig+Pwr / GND / GND / Sig+Pwr on 4 layers

In `rev 1.0`, placing active ICs on both sides forced `In2.Cu` to carry mixed power and signal lines next to `520` bottom-side traces, coupling switching noise across return paths and triggering double-sided PCBA tooling fees. `rev 1.1` consolidates all `80` SMT components onto `F.Cu` inside a `38.0 x 38.0 mm` outline (`30.5 x 30.5 mm` `4.0 mm` M3 grommet pattern):

| Layer | Role on MiniF405-HD rev 1.1 | Routed segments | Why it matters |
|---|---|---:|---|
| `F.Cu` (Top) | All `80` SMT parts (`U1` to `U8`, `L1`, `J1` to `J3`, `20` pads) plus full-connect pours | `1098` + 4 pours | Keeps power loops short and makes assembly single-sided SMT |
| `In1.Cu` (Inner 1) | Solid unbroken `GND` plane | `0` | Gives `F.Cu` ICs and SPI1 gyro traces an unbroken ground reference |
| `In2.Cu` (Inner 2) | Second solid unbroken `GND` plane | `0` | Shields `B.Cu` cross-under traces and couples both planes via `69` GND vias |
| `B.Cu` (Bottom) | Copper-only cross-under traces (`0` components) | `883` | Avoids bottom stencil/reflow setup fees at prototype runs |

## Problems fixed from review to rev 1.1

### 1. 6S voltage headroom, inductor saturation, and TVS response
`TPS54302` (`28 V` operating, `30 V` abs max) paired with a `4 x 4 mm` inductor and `SMBJ28A` (which clamps around `45 V`) left thin margin above a `25.2 V` 6S pack during ESC regenerative braking. Upgrading to `TPS54360DDA` (`60 V` / `65 V` abs max), `B360A`, and a `6 x 6 mm` `SWPA6045S` `8.2 uH / 5 A` inductor ensures `D1` (`SMBJ28A` beside `J1`) clamps well below the regulator ceiling without inductor saturation.

### 2. Trace ampacity on buck power paths
`0.35 mm` tracks carry roughly `0.5 A` for a `10 C` rise on 1 oz copper. `rev 1.1` locks wider `0.55` to `1.10 mm` switch pre-routes and places full-connect `F.Cu` copper pours across `+BATT`, `+5V`, `VTX_PWR`, and the switch node, plus enlarged `1.55 x 2.00 mm` `TP20`/`TP21` VTX pads (`1.25 x 1.85 mm` on all other edge pads) so an optional external `9 V` to `10 V` BEC can power high-draw HD VTX units cleanly.

### 3. DMA1 Stream 4 collision on Motor 4 vs. Blackbox
Putting `MOTOR4` on `PB4` (`TIM3_CH1`) shared DMA1 Stream 4 with `SPI2_TX`, forcing a choice between Bidirectional DShot and Blackbox logging. Moving `MOTOR4` to `PB6` (`TIM4_CH1`, DMA1 Stream 0) in both schematic and `config.h` resolves the conflict cleanly.

### 4. Gyro power isolation, orientation, and clock input
Sharing a single `3.3 V` LDO across MCU, flash, and gyro while bringing `3V3` out to an exposed SWD edge pad risked coupling noise or shorts into `U2`. `rev 1.1` gives `ICM-42688-P` its own `AP2112K-3.3` (`U8`), adds `PA15` `TIM2_CH1` `32 kHz` `CLKIN`, mounts `U2` right-side up on `F.Cu` (`CW0_DEG`), moves `BMP280` off the hot ESC-facing side, and removes the `3V3` SWD edge pad.

### 5. Discrete SBUS inversion, USB back-feed, ESD, and buzzer protection
Because STM32F405 UARTs cannot invert signals in hardware, `rev 1.1` inserts `2N7002` inverter `Q2` between `J2:6` (`VTX_SBUS`) and `UART6_RX` (`PC7`). Dual `B5819W` diodes (`D2`/`D3`) isolate `VCC_5V_LOGIC` from `+5V` so USB never back-feeds `+BATT`, `USBLC6-2SC6` (`U7`) sits directly behind `J3` on `F.Cu`, `BEEPER` moves off low-current backup pin `PC13` onto `PB3` with a `1N4148W` flyback diode (`D4`), and `VBAT_ADC` (`PC2`) gets `100 nF` cap `C25`.

## Verification results vs. remaining unknowns

| Check | Status | Actual result on files in this repo |
|---|---|---|
| Schematic ERC (`kicad-cli sch erc --severity-all`) | Done | `0` errors, `0` warnings (`hardware/erc_report.json`) |
| PCB DRC (`kicad-cli pcb drc --schematic-parity --severity-all`) | Done | `0` errors, `0` unconnected items, `134` warnings (`hardware/drc_report.json`) |
| Fabrication export | Done | Gerbers, drill files, `64`-row BOM (`101` entries), `80`-row top-only CPL, and `5.6 MB` STEP in `fab/` |
| Betaflight firmware compile | Not done yet | Target definition in `firmware/MINIF405_HD/config.h`; needs clean compile inside `betaflight` repo |
| Physical bring-up and smoke test | Not done yet | Needs cold continuity check, `12 V` to `25 V` current-limited PSU check, and scope ripple measurement |
| Sensor, DShot, and USB checks | Not done yet | Needs `DFU` boot check, `CW0_DEG` alignment check, Bidirectional DShot + Blackbox simultaneous test |
| Tethered hover and flight tests | Not done yet | Needs Blackbox gyro FFT inspection before untethered flight |

## Bring-up plan when the first boards arrive

Never power a custom flight controller straight from a LiPo pack. Run through these checks in order:

1. Cold resistance check: Probe `+BATT` to `GND`, `+5V` to `GND`, `VCC_5V_LOGIC` to `GND`, `+3V3` to `GND`, and `VCC_3V3_GYRO` to `GND` with a multimeter first.
2. USB-only bench check: Plug USB-C into a current-limited hub. Confirm `VCC_5V_LOGIC` reads near `4.7 V`, `+5V` remains unpowered (verifying `D3` blocks reverse current), and both `U6` (`+3V3`) and `U8` (`VCC_3V3_GYRO`) regulate cleanly to `3.30 V`. Hold `SW1` (`BOOT0`) and confirm STM32 DFU enumeration.
3. Firmware flash and sensor check: Compile Betaflight with `MINIF405_HD/config.h`, flash over DFU, and verify `ICM-42688-P` (`CW0_DEG`, `CLKIN`), `BMP280`, and `W25Q128` respond in Configurator.
4. Current-limited battery check: Connect a `12 V` to `24 V` bench PSU (`200 mA` current limit) to `J1` (`+BATT`/`GND`) with no VTX or spinning motors. Verify `U5` holds `5.0 V` and measure switching ripple on `+5V` and `VCC_3V3_GYRO`.
5. Props-off ESC, SBUS, and DShot + Blackbox check: Connect a 4-in-1 ESC on `J1`, spin `M1` to `M4` (`PB0`, `PB1`, `PB5`, `PB6`) with Bidirectional DShot enabled while recording a Blackbox log to `W25Q128`, and confirm zero DMA dropped frames.
6. Tethered hover and Blackbox FFT: Run a short low hover over grass, pull the Blackbox log from `W25Q128`, and inspect raw gyro noise before tuning filters or flying untethered.
