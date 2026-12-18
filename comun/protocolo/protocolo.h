/*
 ******************************************************************************
 * @file    protocolo.h
 * @author  Juan José Giraldo Arbeláez
 * @brief   Paquetes del enlace NRF24, compartidos por la boya y la estación
 ******************************************************************************
 *
 * ÚNICA FUENTE DE VERDAD del protocolo: los dos firmwares incluyen este mismo
 * archivo, así que no pueden desincronizarse. La app lo replica en
 * app/boya_app/protocolo.py y una prueba automática compara los códigos.
 *
 * REGLAS
 *  - Todo paquete cabe en 32 bytes (límite del NRF24L01+).
 *  - El primer byte siempre es el tipo de paquete.
 *  - Estructuras empaquetadas; el ESP32 es little-endian en ambos lados.
 *  - La integridad la cubre el CRC por hardware del NRF24.
 *  - Si se cambia algo aquí, se actualizan en el mismo commit los dos firmwares,
 *    la app y docs/protocolo.md.
 ******************************************************************************
 */

#pragma once
#include <stdint.h>

#define PROTOCOLO_VERSION 1

// Tipos de paquete (byte 0)
enum TipoPaquete : uint8_t {
  PAQ_MUESTRA = 1,   // boya -> estación: una muestra cruda de la IMU
  PAQ_ESTADO  = 2,   // boya -> estación: latido / estado
  PAQ_COMANDO = 3,   // estación -> boya: viaja en el ACK del NRF24 (opción A)
};

// Banderas de estado (PaqueteEstado.banderas)
enum BanderaEstado : uint8_t {
  EST_IMU_OK      = 1 << 0,  // acelerómetro y giroscopio responden
  EST_SD_OK       = 1 << 1,
  EST_RELOJ_OK    = 1 << 2,
  EST_GNSS_FIX    = 1 << 3,
  EST_RAFAGA      = 1 << 4,  // ráfaga en curso
  EST_WIFI_ACTIVO = 1 << 5,  // WiFi de mantenimiento encendido
  EST_CMD_RECHAZO = 1 << 6,  // el último comando se rechazó (fuera de rango)
  EST_MAG_OK      = 1 << 7,  // hay magnetómetro (AK8963 interno o QMC5883P externo)
};

// Códigos de comando (Comando.codigo)
enum CodigoComando : uint8_t {
  CMD_NINGUNO        = 0,
  CMD_INICIAR_RAFAGA = 1,  // valor = duración en s
  CMD_DETENER_RAFAGA = 2,  // valor ignorado
  CMD_FIJAR_FS       = 3,  // valor = frecuencia de muestreo en Hz
  CMD_WIFI_MANT      = 4,  // valor = minutos de WiFi de mantenimiento (0 = apagar)
  CMD_FIJAR_HORA     = 5,  // valor = hora Unix (s) que envía el PC
  CMD_PEDIR_ESTADO   = 6,  // valor ignorado
};

// Sin relleno entre campos: el tamaño en el aire es la suma exacta de los campos.
#pragma pack(push, 1)

// Una muestra cruda de la IMU. Unidades: cuentas del sensor.
// Las escalas están en config.h de la boya y en la cabecera del CSV.
// El magnetómetro va ya corregido con la sensibilidad de fábrica (ASA),
// en los ejes propios del AK8963 (la app los alinea con los del acelerómetro).
struct PaqueteMuestra {
  uint8_t  tipo;      // PAQ_MUESTRA
  uint8_t  id_boya;
  uint16_t seq;       // aumenta en cada paquete enviado; sirve para contar perdidos
  uint32_t t_ms;      // ms desde el inicio de la ráfaga
  int16_t  acc[3];
  int16_t  gir[3];
  int16_t  mag[3];
};

// Estado de la boya. Se envía cada LATIDO_MS fuera de ráfaga y después de cada comando.
struct PaqueteEstado {
  uint8_t  tipo;          // PAQ_ESTADO
  uint8_t  id_boya;
  uint16_t seq;
  uint32_t hora_unix;     // hora del reloj de la boya (0 si no es válida)
  uint16_t vbat_mv;       // 0 si no hay medición de batería
  uint8_t  banderas;      // BanderaEstado
  uint8_t  fs_hz;         // frecuencia de muestreo configurada
  uint16_t rafaga;        // número de la ráfaga actual o última
  uint8_t  ultimo_cmd;    // id del último comando aplicado (0 = ninguno)
};

// Orden para la boya. El id permite ignorar repetidos y confirmar cuál se aplicó.
struct Comando {
  uint8_t tipo;     // PAQ_COMANDO
  uint8_t id;       // 1..255, lo asigna el PC; 0 = vacío
  uint8_t codigo;   // CodigoComando
  int32_t valor;
};

#pragma pack(pop)

// El compilador rechaza un paquete que no quepa en el NRF24.
static_assert(sizeof(PaqueteMuestra) <= 32, "PaqueteMuestra excede 32 bytes");
static_assert(sizeof(PaqueteEstado)  <= 32, "PaqueteEstado excede 32 bytes");
static_assert(sizeof(Comando)        <= 32, "Comando excede 32 bytes");
