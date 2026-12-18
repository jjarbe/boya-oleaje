/*
 ******************************************************************************
 * @file    config.h (estación)
 * @author  Juan José Giraldo Arbeláez
 * @brief   Pines, radio, servo, buzzer y tiempos de falla segura de la estación
 ******************************************************************************
 *
 * Etiquetas [DATO], [PROPUESTA], [PROVISIONAL] y [VERIFICAR]: ver el config.h de la
 * boya. El canal y la dirección de la radio deben ser iguales en los dos.
 ******************************************************************************
 */

#pragma once

#define VERSION_FIRMWARE   "0.1.0"

// ---------------------------------------------------------------- Pines
// Placa: ESP32 DevKit 38 pines, USB-C (la misma que la boya; cambio del 2026-12-11).
// Pines confirmados en la serigrafía de la placa. [DATO] Asignación: [PROPUESTA]
// Conexiones completas en docs/conexiones.md.
// NRF24L01+PA+LNA en VSPI (pines por defecto)
#define PIN_NRF_SCK        18
#define PIN_NRF_MISO       19
#define PIN_NRF_MOSI       23
#define PIN_NRF_CSN        5
#define PIN_NRF_CE         4

#define PIN_SERVO          13
#define PIN_BUZZER         27

// Canales LEDC: servo y buzzer en temporizadores distintos (canales 0 y 2),
// porque el tono del buzzer cambia la frecuencia de su temporizador.
#define LEDC_CANAL_SERVO   0
#define LEDC_CANAL_BUZZER  2

// ---------------------------------------------------------------- Radio (igual que la boya)
#define NRF_CANAL          108
#define NRF_DIRECCION      "BOYA1"
#define NRF_POTENCIA       RF24_PA_LOW   // [PROPUESTA]

// ---------------------------------------------------------------- Servo SG92R
// Pulso típico 500–2400 us para 0–180°. [VERIFICAR con el servo real]
#define SERVO_PULSO_MIN_US 500
#define SERVO_PULSO_MAX_US 2400
// Ángulo del servo para cada nivel: 0 sin datos, 1 verde, 2 amarillo, 3 rojo.
// Valores de fábrica: la app los cambia (línea A) y la estación los guarda en
// su memoria (NVS). [PROVISIONAL] se miden al montar los banderines.
static const int ANGULO_NIVEL[4] = {0, 45, 90, 135};
// Al calibrar, la posición de prueba (línea P) se mantiene este tiempo y luego
// el servo vuelve al ángulo del nivel. [PROPUESTA]
#define SERVO_PRUEBA_MS    30000
#define NIVEL_PRUEBA_MAX_S 60          // prueba de nivel desde la app (línea Q), aunque la boya no transmita

// ---------------------------------------------------------------- Buzzer pasivo
// Valores de fábrica; la app los cambia (línea B) y se guardan en la NVS.
// Tono por nivel (Hz). 0 = silencio; el nivel 0 (sin datos) siempre calla. [PROVISIONAL]
static const int TONO_NIVEL_HZ[4] = {0, 1000, 1500, 2500};
#define BUZZER_PITIDO_MS   200
#define BUZZER_CADA_MS     5000
// Límites que acepta la estación [PROPUESTA]
#define TONO_MIN_HZ        50
#define TONO_MAX_HZ        10000
#define PITIDO_MIN_MS      20
#define PITIDO_MAX_MS      5000
#define CADA_MIN_MS        300
#define CADA_MAX_MS        600000

// ---------------------------------------------------------------- Falla segura
// Si pasa este tiempo sin datos de la boya o sin nivel del PC, se pasa a
// "sin datos" (nivel 0). [PROVISIONAL]
#define TIMEOUT_BOYA_MS    15000
#define TIMEOUT_PC_MS      15000
