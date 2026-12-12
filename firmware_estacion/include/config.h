// Configuración de la estación en tierra.
// Etiquetas: [DATO], [PROPUESTA], [PROVISIONAL], [VERIFICAR] (ver config.h de la boya).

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

// ---------------------------------------------------------------- Servo SG90
// Servo recibido: SG92R (no SG90). Pulso típico 500–2400 us para 0–180°. [VERIFICAR con el servo real]
#define SERVO_PULSO_MIN_US 500
#define SERVO_PULSO_MAX_US 2400
// Ángulo del servo para cada nivel: 0 sin datos, 1 verde, 2 amarillo, 3 rojo.
// [PROVISIONAL] se miden al montar los banderines.
static const int ANGULO_NIVEL[4] = {0, 45, 90, 135};

// ---------------------------------------------------------------- Buzzer pasivo
// Tono por nivel (Hz). 0 = silencio. [PROVISIONAL]
static const int TONO_NIVEL_HZ[4] = {0, 1000, 1500, 2500};
#define BUZZER_PITIDO_MS   200
#define BUZZER_CADA_MS     5000

// ---------------------------------------------------------------- Falla segura
// Si pasa este tiempo sin datos de la boya o sin nivel del PC, se pasa a
// "sin datos" (nivel 0). [PROVISIONAL]
#define TIMEOUT_BOYA_MS    15000
#define TIMEOUT_PC_MS      15000
