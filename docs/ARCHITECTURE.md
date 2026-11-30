# MiniF405-HD hardware architecture

Reference specification for the MiniF405-HD 20 x 20 mm flight controller (`rev 1.0`, KiCad 10).

## 1. Design goals and stackup

- **Target aircraft:** 2S to 4S (up to 6S capable, `6.5 V` to `26 V`) micro and sub-250 g freestyle or cinewhoop quads.
- **Outline and mount:** `30.5 x 30.5 mm` PCB (`3 mm` corner radii) with `20 x 20 mm` M3 mounting pattern (`3.2 mm` holes for soft-mount grommets).
- **4-layer stackup (1.6 mm FR4, matte black mask, ENIG gold):**
  - `F.Cu`: `STM32F405RGT6` MCU, `TPS54302` 5V/3A buck stage, `J1` ESC 8-pin header, `J2` HD VTX 6-pin header, `J3` USB-C port (`383` segments).
  - `In1.Cu`: Solid stitched `GND` plane (`0` signal or power tracks, `39` direct `GND` vias).
  - `In2.Cu`: Inner `+5V`, `+BATT`, `+3V3`, and cross-under signal traces (`164` segments).
  - `B.Cu`: `ICM-42688-P` IMU, `BMP280` barometer, `W25Q128` flash, `AP2112K` 3.3 V LDO, `USBLC6` USB ESD, `SMBJ28A` TVS, `JP1` VTX jumper, and `19` solder pads (`520` segments).
- **Digital HD focus:** Drops the legacy `AT7456E` analog OSD IC and video passives, saving roughly 2.50 to 4.00 USD per board and freeing routing room around the MCU.

## 2. Power tree

```text
  8-pin ESC Plug J1 (+BATT: 2S-6S)
        |
        +---> SMBJ28A TVS Surge Diode (D1)
        +---> VBAT_ADC Divider (100k / 10k = 11:1 -> PC2)
        +---> J2 Pin 1 (via Solder Jumper JP1: +BATT or +5V)
        +---> TPS54302DDCR (U5 + L1 10uH: 5V / 3A Sync Buck)
                   |
                   v
                +5V Rail <--- B5819W Schottky (D2) <--- USB-C VBUS (5V)
                   |
                   +---> RX Pads (ELRS/CRSF), GPS Pads, LED Strip, BZ+
                   +---> AP2112K-3.3TRG1 (U6: 3.3V / 600mA LDO)
                              |
                              v
                           +3V3 Rail
                              +---> STM32F405RGT6 (VDD, VDDA via bead/RC, VBAT)
                              +---> ICM-42688-P IMU (VDD, VDDIO)
                              +---> W25Q128JVSIQ (16MB Blackbox Flash)
                              +---> BMP280 Barometer (I2C1)
```

## 3. STM32F405RGT6 (LQFP-64) pin allocation

| Function | Net name | STM32 pin | Pin # | Peripheral and connection |
|---|---|---|---:|---|
| Motor 1 | `MOTOR1` | `PB0` | 26 | `TIM3_CH3` -> `J1` Pin 3 |
| Motor 2 | `MOTOR2` | `PB1` | 27 | `TIM3_CH4` -> `J1` Pin 4 |
| Motor 3 | `MOTOR3` | `PB5` | 57 | `TIM3_CH2` -> `J1` Pin 5 |
| Motor 4 | `MOTOR4` | `PB4` | 56 | `TIM3_CH1` -> `J1` Pin 6 |
| Gyro SPI1 SCK | `SPI1_SCK` | `PA5` | 21 | `SPI1_SCK` -> `U2` Pin 13 |
| Gyro SPI1 MISO | `SPI1_MISO` | `PA6` | 22 | `SPI1_MISO` -> `U2` Pin 1 |
| Gyro SPI1 MOSI | `SPI1_MOSI` | `PA7` | 23 | `SPI1_MOSI` -> `U2` Pin 14 |
| Gyro CS | `GYRO_CS` | `PA4` | 20 | `SPI1_NSS` (`10k` pull-up) -> `U2` Pin 12 |
| Gyro INT | `GYRO_INT` | `PC4` | 24 | `EXTI4` -> `U2` Pin 4 (`INT1`) |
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
| HD VTX SBUS RX6 | `UART6_RX` | `PC7` | 38 | `USART6_RX` -> `J2` Pin 6 (`SBUS`) |
| Spare TX6 | `UART6_TX` | `PC6` | 37 | `USART6_TX` -> `TP15` |
| VBAT Sense | `VBAT_ADC` | `PC2` | 10 | `ADC1_IN12` (`100k / 10k = 11:1` divider) |
| Current Sense | `CURR_ADC` | `PC1` | 9 | `ADC1_IN11` (`1k` + `100 nF` RC) -> `J1` Pin 7 |
| LED Strip | `LED_STRIP` | `PA8` | 41 | `TIM1_CH1` -> `TP13` |
| Status LED | `LED0` | `PC3` | 11 | `LED1` (Blue status LED) |
| Beeper | `BEEPER` | `PC13` | 2 | Drives `Q1` (`2N7002`) low-side gate -> `TP12` (`BZ-`) |
| USB D- / D+ | `USB_DM` / `USB_DP` | `PA11` / `PA12` | 44 / 45 | `OTG_FS` via `U7` (`USBLC6-2SC6`) |
| USB VBUS Detect | `USB_DETECT` | `PC5` | 25 | `10k / 20k` divider from `VBUS` |
| HSE Crystal | `OSC_IN` / `OSC_OUT` | `PH0` / `PH1` | 5 / 6 | `Y1` 8 MHz crystal + two `18 pF` load caps |
| SWD Debug | `SWDIO` / `SWCLK` | `PA13` / `PA14` | 46 / 49 | `TP18` / `TP19` debug pads |
| Boot / Reset | `BOOT0` / `NRST` | `BOOT0` / `NRST` | 60 / 7 | `10k` pulldown + `SW1` DFU button; `100 nF` reset cap |
| Core LDO Caps | `VCAP_1` / `VCAP_2` | `VCAP_1` / `VCAP_2` | 31 / 47 | `2.2 uF` ceramic cap to `GND` on each |

## 4. Connector pinouts and edge pads

### J1 (4-in-1 ESC connector, JST-SH 1.0 mm 8-pin, SM08B-SRSS-TB)

1. `+BATT` (2S to 6S battery input)
2. `GND`
3. `M1` (`PB0`)
4. `M2` (`PB1`)
5. `M3` (`PB5`)
6. `M4` (`PB4`)
7. `CURR` (`PC1` current sensor analog input)
8. `TLM` (`PA1` / `UART4_RX` ESC telemetry)

### J2 (Digital HD VTX connector, JST-SH 1.0 mm 6-pin, SM06B-SRSS-TB)

Compatible with DJI O3 Air Unit, Caddx Vista, Walksnail Avatar, and HDZero plug wiring (verify voltage selection on `JP1` before plugging in a 5 V-only VTX).

1. `VTX_PWR` (`+BATT` by default, or `+5V` if cut and bridged left on `JP1`)
2. `GND`
3. `TX1` (`PA9` -> VTX RX)
4. `RX1` (`PA10` -> VTX TX)
5. `GND`
6. `SBUS` (`PC7` / `UART6_RX` -> VTX HDL/SBUS)

### J3 (USB Type-C receptacle, 16-pin SMD)

Standard USB 2.0 Full-Speed (`D+`, `D-`, `VBUS`, `GND`) with `5.1k` resistors on `CC1` and `CC2`.

### Edge solder pads (1.0 x 1.0 mm ENIG pads, `TP1` to `TP19`)

- **Top edge (ELRS / CRSF + aux):** `5V`, `GND`, `TX2`, `RX2`, `TX4`, `TX6`
- **Right edge (GPS / I2C):** `5V`, `GND`, `TX3`, `RX3`, `SCL`, `SDA`
- **Bottom edge (Buzzer, LED, SWD):** `BZ+` (`5V`), `BZ-`, `LED_STRIP`, `3V3`, `GND`, `SWDIO`, `SWCLK`

## 5. Target bill of materials (estimated low-volume unit cost)

Exact part list is exported in [fab/MiniF405_HD_BOM.csv](../fab/MiniF405_HD_BOM.csv) (`56` grouped rows, `86` total BOM lines including `19` solder pads and `JP1`; `66` SMT placements in [fab/MiniF405_HD_CPL.csv](../fab/MiniF405_HD_CPL.csv)).

| Ref | Component | Package | Qty | Approx. USD | Role |
|---|---|---|---:|---:|---|
| `U1` | `STM32F405RGT6` | LQFP-64 (10x10) | 1 | 2.30 | Main MCU, 168 MHz, 1 MB Flash |
| `U2` | `ICM-42688-P` | LGA-14 (2.5x3.0) | 1 | 1.60 | 6-axis SPI gyro and accel |
| `U3` | `W25Q128JVSIQ` | SOIC-8 | 1 | 0.45 | 16 MB Blackbox flash |
| `U4` | `BMP280` | LGA-8 (2.0x2.5) | 1 | 0.50 | Barometer (`I2C1`) |
| `U5` | `TPS54302DDCR` | SOT-23-6 | 1 | 0.55 | 4.5 V to 28 V -> 5 V / 3 A Sync Buck |
| `U6` | `AP2112K-3.3TRG1` | SOT-23-5 | 1 | 0.12 | 3.3 V / 600 mA LDO |
| `U7` | `USBLC6-2SC6` | SOT-23-6 | 1 | 0.10 | USB ESD diode array |
| `L1` | `10 uH` power inductor (3.5 A+) | 4x4x2 mm | 1 | 0.18 | Buck inductor |
| `D1` | `SMBJ28A` | SMB (DO-214AA) | 1 | 0.10 | VBAT surge TVS |
| `D2` | `B5819W` | SOD-123 | 1 | 0.04 | USB VBUS Schottky diode |
| `Q1` | `2N7002` | SOT-23 | 1 | 0.03 | Buzzer N-MOSFET |
| `Y1` | `8 MHz` crystal | 3.2x2.5 mm 4-pin | 1 | 0.12 | External HSE clock |
| `J1` | `SM08B-SRSS-TB` | JST-SH 8P | 1 | 0.18 | 4-in-1 ESC plug |
| `J2` | `SM06B-SRSS-TB` | JST-SH 6P | 1 | 0.15 | Digital HD VTX plug |
| `J3` | USB-C 16-pin receptacle | SMD | 1 | 0.15 | USB Type-C port |
| `SW1` | Tactile button | 3x4 mm SMD | 1 | 0.04 | DFU `BOOT0` switch |
| Passives | 26 caps, 21 resistors, 2 LEDs, 1 bead | 0402/0603/0805 | 50 | 0.75 | Decoupling, dividers, pull-ups, indicators |
| Total | 66 placed parts + 4L PCB | | 66 | ~8 to 10 | Excludes shipping and PCBA setup fees (5 to 10 pc qty) |
