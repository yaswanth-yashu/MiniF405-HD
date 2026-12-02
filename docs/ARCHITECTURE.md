# MiniF405-HD hardware architecture

Reference specification for the MiniF405-HD flight controller (`rev 1.1`, KiCad 10).

## 1. Design goals and stackup

MiniF405-HD targets `2S` to `6S` LiPo micro and full-size Digital HD quads while eliminating double-sided SMT setup charges and legacy `AT7456E` analog OSD circuitry.

- Target aircraft: `2S` to `6S` (`6.5 V` to `26 V` battery input with `60 V` rated buck margin) Digital HD builds using `30.5 x 30.5 mm` stack mounting.
- Outline and mount: `38.0 x 38.0 mm` PCB (`3.0 mm` corner radii) with `30.5 x 30.5 mm` M3 mounting pattern (`4.0 mm` holes sized for standard M3 silicone soft-mount grommets).
- Stackup (`1.6 mm` FR4, `Sig+Pwr / GND / GND / Sig+Pwr`, ENIG gold finish):
  - `F.Cu` (`1098` segments plus copper pours): Houses all `80` SMT components (`0` bottom components), `STM32F405RGT6` MCU, `TPS54360DDA` `60 V` buck stage (`+BATT`, `+5V`, `VTX_PWR`, `SW` pours), dual `AP2112K-3.3` LDOs (`U6` and `U8`), `ICM-42688-P` gyro, `BMP280` barometer, `W25Q128` flash, inline `USBLC6-2SC6` ESD behind USB-C `J3`, discrete `2N7002` SBUS inverter `Q2`, `SMBJ28A` TVS `D1`, `J1`, `J2`, `JP1`, and `20` enlarged edge solder pads (`TP1` to `TP15`, `TP17` to `TP21`).
  - `In1.Cu` (`0` routed signal or power tracks): Solid unbroken `GND` plane directly beneath `F.Cu`, stitched with `69` direct `GND` vias.
  - `In2.Cu` (`0` routed signal or power tracks): Second solid unbroken `GND` plane shielding `B.Cu` cross-under traces from `F.Cu` switching currents.
  - `B.Cu` (`883` segments): Copper-only signal and cross-under return routing (`0` placed parts), reducing prototype assembly to single-sided SMT.

## 2. Power tree

```text
  8-pin ESC Plug J1 (+BATT: 2S-6S)
        |
        +---> SMBJ28A TVS Surge Diode (D1) right beside J1
        +---> VBAT_ADC Divider (100k / 10k = 11:1 + 100nF C25 -> PC2)
        +---> J2 Pin 1 & TP20 (via JP1: +BATT, +5V, or external 9-10V BEC wired to TP20/TP21)
        +---> TPS54360DDA (U5 + B360A D5 + 8.2uH/5A SWPA6045S L1: 5V / 3.5A Buck)
                   |
                   v
                +5V Rail (Buzzer BZ+, LED Strip, GPS/RX power option)
                   |
                   +---> B5819W Schottky (D3) ---+
                                                +---> VCC_5V_LOGIC <--- B5819W Schottky (D2) <--- USB-C VBUS
                                                |
                                                +---> AP2112K-3.3 (U6: 3.3V / 600mA Logic Rail)
                                                |        +---> STM32F405RGT6 (VDD, VDDA via FB1, VBAT)
                                                |        +---> W25Q128JVSIQ (16MB Blackbox Flash)
                                                |        +---> BMP280 Barometer (I2C1)
                                                |
                                                +---> AP2112K-3.3 (U8: 3.3V Dedicated Gyro Rail)
                                                         +---> ICM-42688-P IMU (VDD, VDDIO only)
```

Using `D2` (`VBUS -> VCC_5V_LOGIC`) and `D3` (`+5V -> VCC_5V_LOGIC`) prevents bench USB power from back-feeding into `L1`, `U5`'s body diode, `+BATT`, a high-draw VTX, or the buzzer. Leaving the `SWD` `3V3` pad (`TP16`) off the board edge also keeps accidental external shorts out of the logic and gyro `3.3 V` rails.

## 3. STM32F405RGT6 (LQFP-64) pin allocation

| Function | Net name | STM32 pin | Pin # | Peripheral and connection |
|---|---|---|---:|---|
| Motor 1 | `MOTOR1` | `PB0` | 26 | `TIM3_CH3` -> `J1` Pin 3 |
| Motor 2 | `MOTOR2` | `PB1` | 27 | `TIM3_CH4` -> `J1` Pin 4 |
| Motor 3 | `MOTOR3` | `PB5` | 57 | `TIM3_CH2` -> `J1` Pin 5 |
| Motor 4 | `MOTOR4` | `PB6` | 58 | `TIM4_CH1` (DMA1 Stream 0, free of SPI2 conflict) -> `J1` Pin 6 |
| Gyro SPI1 SCK | `SPI1_SCK` | `PA5` | 21 | `SPI1_SCK` -> `U2` Pin 13 |
| Gyro SPI1 MISO | `SPI1_MISO` | `PA6` | 22 | `SPI1_MISO` -> `U2` Pin 1 |
| Gyro SPI1 MOSI | `SPI1_MOSI` | `PA7` | 23 | `SPI1_MOSI` -> `U2` Pin 14 |
| Gyro CS | `GYRO_CS` | `PA4` | 20 | `SPI1_NSS` (`10k` pull-up) -> `U2` Pin 12 |
| Gyro INT | `GYRO_INT` | `PC4` | 24 | `EXTI4` -> `U2` Pin 4 (`INT1`) |
| Gyro CLKIN | `PA15_TIM2` / `GYRO_CLKIN` | `PA15` | 50 | `TIM2_CH1` `32 kHz` clock via `33 ohm` `R22` -> `U2` Pin 9 |
| Flash SPI2 SCK | `SPI2_SCK` | `PB13` | 34 | `SPI2_SCK` -> `U3` Pin 6 |
| Flash SPI2 MISO | `SPI2_MISO` | `PB14` | 35 | `SPI2_MISO` -> `U3` Pin 2 |
| Flash SPI2 MOSI | `SPI2_MOSI` | `PB15` | 36 | `SPI2_MOSI` -> `U3` Pin 5 |
| Flash CS | `FLASH_CS` | `PB12` | 33 | `SPI2_NSS` (`10k` pull-up) -> `U3` Pin 1 |
| Baro / I2C1 SCL | `I2C1_SCL` | `PB8` | 61 | `I2C1_SCL` (`4.7k` pull-up) -> `U4` and `TP9` |
| Baro / I2C1 SDA | `I2C1_SDA` | `PB9` | 62 | `I2C1_SDA` (`4.7k` pull-up) -> `U4` and `TP10` |
| HD VTX TX1 | `UART1_TX` | `PA9` | 42 | `USART1_TX` -> `J2` Pin 3 (to VTX RX) |
| HD VTX RX1 | `UART1_RX` | `PA10` | 43 | `USART1_RX` -> `J2` Pin 4 (to VTX TX) |
| RC RX TX2 | `UART2_TX` | `PA2` | 16 | `USART2_TX` -> `TP3` (ELRS/CRSF RX pad) |
| RC RX RX2 | `UART2_RX` | `PA3` | 17 | `USART2_RX` -> `TP4` (ELRS/CRSF TX pad) |
| GPS TX3 | `UART3_TX` | `PB10` | 29 | `USART3_TX` -> `TP7` (GPS pad) |
| GPS RX3 | `UART3_RX` | `PB11` | 30 | `USART3_RX` -> `TP8` (GPS pad) |
| ESC Telem RX4 | `UART4_RX` | `PA1` | 15 | `UART4_RX` -> `J1` Pin 8 (`TLM`) |
| Spare TX4 | `UART4_TX` | `PA0` | 14 | `UART4_TX` -> `TP14` |
| HD VTX SBUS RX6 | `UART6_RX` | `PC7` | 38 | `USART6_RX` <- discrete `2N7002` inverter `Q2` <- `J2` Pin 6 (`SBUS`) |
| Spare TX6 | `UART6_TX` | `PC6` | 37 | `USART6_TX` -> `TP15` |
| VBAT Sense | `VBAT_ADC` | `PC2` | 10 | `ADC1_IN12` (`100k / 10k = 11:1` divider + `100 nF` `C25`) |
| Current Sense | `CURR_ADC` | `PC1` | 9 | `ADC1_IN11` (`1k` + `100 nF` RC) -> `J1` Pin 7 |
| LED Strip | `LED_STRIP` | `PA8` | 41 | `TIM1_CH1` -> `TP13` |
| Status LED | `LED0` | `PC3` | 11 | `LED1` (Blue status LED) |
| Beeper | `BEEPER` | `PB3` | 55 | Active HIGH -> `Q1` (`2N7002`) gate with `1N4148W` `D4` flyback -> `TP12` (`BZ-`) |
| USB D- / D+ | `USB_DM` / `USB_DP` | `PA11` / `PA12` | 44 / 45 | `OTG_FS` via inline `F.Cu` `U7` (`USBLC6-2SC6`) |
| USB VBUS Detect | `USB_DETECT` | `PC5` | 25 | `10k / 20k` divider from `VBUS` |
| HSE Crystal | `OSC_IN` / `OSC_OUT` | `PH0` / `PH1` | 5 / 6 | `Y1` `8 MHz` crystal + two `18 pF` load caps |
| SWD Debug | `SWDIO` / `SWCLK` | `PA13` / `PA14` | 46 / 49 | `TP18` / `TP19` (with `TP17` `GND`) |
| Boot / Reset | `BOOT0` / `NRST` | `BOOT0` / `NRST` | 60 / 7 | `10k` pulldown + `SW1` DFU button; `100 nF` reset cap |
| Core LDO Caps | `VCAP_1` / `VCAP_2` | `VCAP_1` / `VCAP_2` | 31 / 47 | `2.2 uF` ceramic cap to `GND` on each |

## 4. Connector pinouts and edge pads

### J1 (4-in-1 ESC connector, JST-SH 1.0 mm 8-pin, SM08B-SRSS-TB)

1. `+BATT` (`2S` to `6S` battery input)
2. `GND`
3. `M1` (`PB0`)
4. `M2` (`PB1`)
5. `M3` (`PB5`)
6. `M4` (`PB6`)
7. `CURR` (`PC1` current sensor analog input)
8. `TLM` (`PA1` / `UART4_RX` ESC telemetry)

### J2 (Digital HD VTX connector, JST-SH 1.0 mm 6-pin, SM06B-SRSS-TB)

Compatible with DJI O3 Air Unit, Caddx Vista, Walksnail Avatar, and HDZero wiring. Verify `JP1` voltage selection before connecting a 5 V-only VTX, or cut `JP1` completely open and feed clean `9 V` to `10 V` into `TP20`/`TP21` from an external BEC.

1. `VTX_PWR` (`+BATT` by default via `JP1`, `+5V` if bridged left, or external BEC via `TP20`)
2. `GND`
3. `TX1` (`PA9` -> VTX RX)
4. `RX1` (`PA10` -> VTX TX)
5. `GND`
6. `SBUS` (inverted via `Q2` `2N7002` -> `PC7` / `UART6_RX`)

### J3 (USB Type-C receptacle, 16-pin SMD)

Standard USB 2.0 Full-Speed (`D+`, `D-`, `VBUS`, `GND`) with `5.1k` resistors on `CC1` and `CC2` and `U7` (`USBLC6-2SC6`) placed inline behind `J3` on `F.Cu`.

### Edge solder pads (`20` ENIG pads on `F.Cu`: `TP1` to `TP15`, `TP17` to `TP21`)

Pads `TP1` to `TP15` and `TP17` to `TP19` are `1.25 x 1.85 mm` (`0.45 mm+` board-edge clearance), and `TP20` (`VTX_PWR`) and `TP21` (`VTX_GND`) are `1.55 x 2.00 mm` for heavier VTX power wires or an external `9 V` BEC.

- Top edge (VTX power & aux): `TP20` (`VTX_PWR`), `TP21` (`GND`), `TP5` (`5V` logic), `TP6` (`GND`).
- Left edge (ELRS/CRSF RX, spare UARTs, SWCLK): `TP1` (`5V` logic), `TP2` (`GND`), `TP3` (`TX2`), `TP4` (`RX2`), `TP14` (`TX4`), `TP15` (`TX6`), `TP19` (`SWCLK`).
- Right edge (GPS, I2C, SWDIO): `TP7` (`TX3`), `TP8` (`RX3`), `TP10` (`SDA`), `TP9` (`SCL`), `TP18` (`SWDIO`).
- Bottom edge (LED strip, SWD GND, buzzer): `TP13` (`LED_STRIP`), `TP17` (`GND`), `TP11` (`BZ+` `5V`), `TP12` (`BZ-`).

## 5. Bill of materials summary

Exact grouped part list is exported in [fab/MiniF405_HD_BOM.csv](../fab/MiniF405_HD_BOM.csv) (`64` grouped rows, `101` total BOM entries excluding `4` mounting holes; `80` top-only SMT placements in [fab/MiniF405_HD_CPL.csv](../fab/MiniF405_HD_CPL.csv)).

| Ref | Component | Package | Qty | Role |
|---|---|---|---:|---|
| `U1` | `STM32F405RGT6` | LQFP-64 (`10 x 10 mm`) | 1 | Main MCU, `168 MHz`, `1 MB` Flash |
| `U2` | `ICM-42688-P` | LGA-14 (`2.5 x 3.0 mm`) | 1 | 6-axis SPI gyro and accel (`F.Cu`, `CW0_DEG`) |
| `U3` | `W25Q128JVSIQ` | SOIC-8 | 1 | `16 MB` Blackbox NOR flash (`SPI2`) |
| `U4` | `BMP280` | LGA-8 (`2.0 x 2.5 mm`) | 1 | Barometer (`I2C1`, `F.Cu`) |
| `U5` | `TPS54360DDA` | TI SO-PowerPAD-8 | 1 | `4.5 V` to `60 V` buck converter (`5 V / 3.5 A`) |
| `U6`, `U8` | `AP2112K-3.3` | SOT-23-5 | 2 | `U6`: MCU/flash/baro `3.3 V`; `U8`: dedicated gyro `3.3 V` |
| `U7` | `USBLC6-2SC6` | SOT-23-6 | 1 | Inline `F.Cu` USB ESD protection array |
| `L1` | `8.2 uH 5 A` (`SWPA6045S`) | `6 x 6 mm` SMD | 1 | High-saturation buck power inductor |
| `D1` | `SMBJ28A` | SMB (DO-214AA) | 1 | VBAT surge TVS next to `J1` |
| `D5` | `B360A` | SMA (DO-214AC) | 1 | `60 V / 3 A` buck catch Schottky diode |
| `D2`, `D3` | `B5819W` | SOD-123 | 2 | Dual Schottky USB/buck `VCC_5V_LOGIC` OR-ing |
| `D4` | `1N4148W` | SOD-323 | 1 | Buzzer flyback clamping diode |
| `Q1`, `Q2` | `2N7002` | SOT-23 | 2 | `Q1`: buzzer low-side driver; `Q2`: SBUS hardware inverter |
| `Y1` | `8 MHz` crystal | `3.2 x 2.5 mm` 4-pin | 1 | External HSE clock |
| `J1` | `SM08B-SRSS-TB` | JST-SH 8P | 1 | 4-in-1 ESC plug |
| `J2` | `SM06B-SRSS-TB` | JST-SH 6P | 1 | Digital HD VTX plug |
| `J3` | USB-C 16-pin receptacle | SMD | 1 | USB Type-C port |
| `SW1` | Tactile button | `3 x 4 mm` SMD | 1 | DFU `BOOT0` switch |
| Passives | 30 caps, 26 resistors, 2 LEDs, 1 bead | 0402/0603/0805/1206 | 59 | Buck network, feedback, decoupling, dividers, pull-ups |
| Total | `80` SMT placed parts + 4L single-sided PCB | | 80 | Ready for single-sided SMT PCBA |
