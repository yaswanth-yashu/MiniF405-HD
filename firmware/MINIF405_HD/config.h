/*
 * Betaflight Unified Target Configuration: MINIF405_HD (rev 1.1)
 * Single-Sided 30.5x30.5mm Mount (38x38mm PCB) STM32F405RGT6 + ICM-42688-P + Digital HD VTX FC
 */

#pragma once

#define FC_TARGET_MCU     STM32F405

#define BOARD_NAME        MINIF405_HD
#define MANUFACTURER_ID   OPEN

#define USE_GYRO
#define USE_GYRO_SPI_ICM42688P
#define USE_ACC
#define USE_ACC_SPI_ICM42688P
#define USE_GYRO_CLKIN
#define USE_BARO
#define USE_BARO_BMP280
#define USE_FLASH
#define USE_FLASH_W25Q128FV

#define BEEPER_PIN           PB3

#define MOTOR1_PIN           PB0
#define MOTOR2_PIN           PB1
#define MOTOR3_PIN           PB5
#define MOTOR4_PIN           PB6

#define LED_STRIP_PIN        PA8

#define UART1_TX_PIN         PA9
#define UART1_RX_PIN         PA10
#define UART2_TX_PIN         PA2
#define UART2_RX_PIN         PA3
#define UART3_TX_PIN         PB10
#define UART3_RX_PIN         PB11
#define UART4_TX_PIN         PA0
#define UART4_RX_PIN         PA1
#define UART6_TX_PIN         PC6
#define UART6_RX_PIN         PC7

#define I2C1_SCL_PIN         PB8
#define I2C1_SDA_PIN         PB9

#define LED0_PIN             PC3

#define SPI1_SCK_PIN         PA5
#define SPI1_SDI_PIN         PA6
#define SPI1_SDO_PIN         PA7
#define GYRO_1_CS_PIN        PA4
#define GYRO_1_EXTI_PIN      PC4
#define GYRO_1_CLKIN_PIN     PA15

#define SPI2_SCK_PIN         PB13
#define SPI2_SDI_PIN         PB14
#define SPI2_SDO_PIN         PB15
#define FLASH_CS_PIN         PB12

#define ADC_VBAT_PIN         PC2
#define ADC_CURR_PIN         PC1

#define USB_DETECT_PIN       PC5

#define TIMER_PIN_MAPPING \
    TIMER_PIN_MAP( 0, PB0,  2,  0 ) \
    TIMER_PIN_MAP( 1, PB1,  2,  0 ) \
    TIMER_PIN_MAP( 2, PB5,  1,  0 ) \
    TIMER_PIN_MAP( 3, PB6,  1,  0 ) \
    TIMER_PIN_MAP( 4, PA8,  1,  0 ) \
    TIMER_PIN_MAP( 5, PA15, 1, -1 )

#define ADC1_DMA_OPT         1

#define DEFAULT_BLACKBOX_DEVICE      BLACKBOX_DEVICE_FLASH
#define DEFAULT_CURRENT_METER_SOURCE CURRENT_METER_ADC
#define DEFAULT_VOLTAGE_METER_SOURCE VOLTAGE_METER_ADC
#define DEFAULT_VOLTAGE_METER_SCALE  110
#define DEFAULT_FEATURES             (FEATURE_OSD | FEATURE_TELEMETRY)

#define SERIALRX_UART        SERIAL_PORT_USART2
#define MSP_DISPLAYPORT_UART SERIAL_PORT_USART1
#define ESC_SENSOR_UART      SERIAL_PORT_UART4

#define SYSTEM_HSE_MHZ       8
#define GYRO_1_SPI_INSTANCE  SPI1
#define GYRO_1_ALIGN         CW0_DEG
#define FLASH_SPI_INSTANCE   SPI2
#define BARO_I2C_INSTANCE    I2CDEV_1
