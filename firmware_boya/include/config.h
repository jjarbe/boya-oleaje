/*
 ******************************************************************************
 * @file    config.h (boya)
 * @author  Juan José Giraldo Arbeláez
 * @brief   Pines, sensores, muestreo, radio y WiFi de la boya
 ******************************************************************************
 *
 * Todo lo ajustable del firmware está aquí; el resto del código no lleva números
 * sueltos. Etiquetas de los comentarios:
 *
 *   [DATO]        viene de una hoja de datos o de una decisión tomada.
 *   [PROPUESTA]   valor de diseño razonable, cambiable.
 *   [PROVISIONAL] falta un dato para fijarlo.
 *   [VERIFICAR]   confirmar con el hardware real antes de confiar en él.
 ******************************************************************************
 */

#pragma once

// ---------------------------------------------------------------- Identidad
#define ID_BOYA            1          // [PROPUESTA]
#define VERSION_FIRMWARE   "0.1.0"

// ---------------------------------------------------------------- Pines
// Placa: ESP32 DevKit 38 pines, USB-C (ESP32-WROOM-32). Pines confirmados en la
// serigrafía de la placa (2026-12-11). [DATO] Asignación: [PROPUESTA]
// Conexiones completas en docs/conexiones.md.
// Se evitan los pines de arranque (0, 2, 12, 15) salvo GPIO5 como CS de la
// microSD, que es el uso habitual del bus VSPI.

// I2C: GY-91 (IMU + BMP280) y GY-273 (magnetómetro)
#define PIN_I2C_SDA        21
#define PIN_I2C_SCL        22

// microSD TARUSD-CN-03 en VSPI (pines por defecto)
#define PIN_SD_SCK         18
#define PIN_SD_MISO        19
#define PIN_SD_MOSI        23
#define PIN_SD_CS          5

// NRF24L01+PA+LNA en HSPI con pines reasignados (bus separado de la microSD
// para evitar conflictos de MISO entre módulos)
#define PIN_NRF_SCK        25
#define PIN_NRF_MISO       26
#define PIN_NRF_MOSI       27
#define PIN_NRF_CSN        32
#define PIN_NRF_CE         33

// Reloj DS1302 (3 hilos). Opcional: la boya 1 no lo tiene instalado.
#define PIN_RTC_IO         4
#define PIN_RTC_SCLK       14
#define PIN_RTC_CE         13

// GNSS LC76G por UART2: pines reservados, el firmware todavía no lo lee.
#define PIN_GNSS_RX        16         // RX del ESP32 <- TX del LC76G
#define PIN_GNSS_TX        17
#define BAUD_GNSS          115200     // [DATO] tabla del documento de hardware: UART 115200

// Batería: requiere un divisor resistivo, aplazado por espacio (diseño en docs/conexiones.md).
// -1 = sin medición (se reporta 0 mV).
#define PIN_VBAT           -1         // [PROVISIONAL] p. ej. GPIO34 con divisor 1:2
#define FACTOR_DIVISOR_VBAT 2.0f

// ---------------------------------------------------------------- IMU
// WHO_AM_I: 0x71 = MPU-9250, 0x73 = MPU-9255, 0x70 = MPU-6500 (el de la boya 1: sin
// magnetómetro, por eso la dirección usa el GY-273).
#define IMU_DIR_I2C        0x68       // AD0 a GND; 0x69 si AD0 a VCC [VERIFICAR]
#define IMU_RANGO_ACC_G    2          // ±2 g -> 16384 cuentas/g [DATO]
#define IMU_RANGO_GIR_DPS  250        // ±250 °/s -> 131 cuentas/(°/s) [DATO]
#define IMU_DLPF_CFG       5          // filtro interno: giroscopio ~10 Hz, acelerómetro ~10 Hz [PROPUESTA]
                                      // debe quedar por debajo de fs/2

// Magnetómetro externo GY-273 con QMC5883P (el GY-91 de la boya 1 trae MPU-6500,
// sin AK8963). Hoja de datos QST QMC5883P Rev. C [DATO].
#define MAG_QMC_DIR_I2C    0x2C       // dirección por defecto del QMC5883P [DATO]; confirmada con el escaneo
#define MAG_QMC_CTRL1      0xC9       // OSR2=8, OSR1=8, ODR=100 Hz, modo normal [PROPUESTA]
#define MAG_QMC_CTRL2      0x08       // set/reset activo, rango ±8 G -> 3750 cuentas/G [DATO] [PROPUESTA el rango]

// ---------------------------------------------------------------- Muestreo
#define FS_HZ_DEFECTO      20         // [PROPUESTA] valor de fábrica; los ensayos se hicieron a 25 Hz
#define FS_HZ_MIN          5
#define FS_HZ_MAX          50
#define RAFAGA_S_DEFECTO   600        // [PROVISIONAL] en campo 20–30 min; laboratorio por definir
#define RAFAGA_S_MAX       3600

// ---------------------------------------------------------------- Radio NRF24
#define NRF_CANAL          108        // [PROPUESTA] por encima de los canales WiFi (2.508 GHz)
#define NRF_DIRECCION      "BOYA1"    // 5 bytes; debe ser igual en la estación
#define NRF_REINTENTOS     3          // reintentos automáticos por paquete
#define NRF_RETARDO_REINT  5          // (5+1)*250 us entre reintentos
#define LATIDO_MS          2000       // estado cada 2 s cuando no hay ráfaga [PROPUESTA]
#define NRF_POTENCIA       RF24_PA_LOW  // [PROPUESTA] bajo en el laboratorio; subir en campo
// Velocidad fija: 250 kbps (documento de hardware).

// ---------------------------------------------------------------- WiFi de mantenimiento
// Red propia de la boya (punto de acceso) para: estado, descargar CSV y
// actualizar el firmware por OTA sin abrir el casco.
#define WIFI_AP_SSID       "BOYA-01"
#define WIFI_MIN_AL_ENCENDER 10       // minutos activo después de encender [PROPUESTA]
// Claves (WIFI_AP_CLAVE, OTA_CLAVE): en secretos.h, que no se sube al repositorio.
#if __has_include("secretos.h")
#include "secretos.h"
#else
#warning "Falta include/secretos.h: se usan las claves de ejemplo (copiar secretos.ejemplo.h)"
#include "secretos.ejemplo.h"
#endif
