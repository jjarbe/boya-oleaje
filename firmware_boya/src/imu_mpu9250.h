/*
 ******************************************************************************
 * @file    imu_mpu9250.h
 * @author  Juan José Giraldo Arbeláez
 * @brief   Driver mínimo del MPU-9250 / MPU-6500 y del magnetómetro AK8963, por I2C
 ******************************************************************************
 *
 * Escrito a mano para no depender de bibliotecas archivadas y para poder
 * diagnosticar el módulo real con su registro WHO_AM_I:
 *
 *    0x71 = MPU-9250  (acelerómetro, giróscopo y magnetómetro AK8963)
 *    0x70 = MPU-6500  (sin magnetómetro; es el que trae el GY-91 de la boya 1)
 *
 * Los registros del acelerómetro y del giróscopo son los mismos en los dos, así
 * que el driver sirve para ambos y solo cambia magOk().
 *
 * Entrega cuentas crudas. La conversión a unidades, la calibración y la
 * alineación de ejes se hacen en la app (app/boya_app/procesamiento.py).
 ******************************************************************************
 */

#pragma once
#include <Arduino.h>
#include <Wire.h>

// Una lectura de los nueve ejes, en cuentas del sensor.
struct LecturaImu {
  int16_t acc[3];
  int16_t gir[3];
  int16_t mag[3];   // corregido con ASA, ejes del AK8963
  bool    mag_nueva;
};

class ImuMpu9250 {
 public:
  // Devuelve true si el MPU responde y el AK8963 también.
  // Con un MPU-6500 devuelve false (no hay magnetómetro), pero ok() queda en true.
  //   rango_acc_g: 2, 4, 8 o 16 g; rango_gir_dps: 250, 500, 1000 o 2000 °/s;
  //   dlpf_cfg: filtro pasabajas interno (registro CONFIG, 0 a 7).
  bool iniciar(TwoWire &bus, uint8_t direccion, uint8_t rango_acc_g,
               uint16_t rango_gir_dps, uint8_t dlpf_cfg);
  // Lee acelerómetro y giróscopo en una sola transacción, así las seis medidas son
  // del mismo instante. Devuelve false si falla el I2C.
  bool leer(LecturaImu &l);

  uint8_t whoAmI() const { return who_am_i_; }
  bool    magOk() const { return mag_ok_; }
  bool    ok() const { return ok_; }

 private:
  // Acceso a registros por I2C.
  bool escribir(uint8_t dir, uint8_t reg, uint8_t valor);
  bool leerBytes(uint8_t dir, uint8_t reg, uint8_t n, uint8_t *dst);
  bool iniciarMagnetometro();

  TwoWire *bus_ = nullptr;
  uint8_t  dir_ = 0x68;
  uint8_t  who_am_i_ = 0;
  bool     ok_ = false;
  bool     mag_ok_ = false;
  // Sensibilidad de fábrica del AK8963 y último dato válido del magnetómetro.
  float    asa_[3] = {1.0f, 1.0f, 1.0f};
  int16_t  ultimo_mag_[3] = {0, 0, 0};
};
