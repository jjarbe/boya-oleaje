// Driver mínimo del MPU-9250 (acelerómetro + giroscopio) y su magnetómetro
// interno AK8963, por I2C. Escrito a mano para no depender de bibliotecas
// archivadas y para poder diagnosticar módulos clon (WHO_AM_I).
//
// Entrega cuentas crudas. La conversión a unidades, la calibración y la
// alineación de ejes del magnetómetro se hacen en la app (Python).

#pragma once
#include <Arduino.h>
#include <Wire.h>

struct LecturaImu {
  int16_t acc[3];
  int16_t gir[3];
  int16_t mag[3];   // corregido con ASA, ejes del AK8963
  bool    mag_nueva;
};

class ImuMpu9250 {
 public:
  // Devuelve true si el MPU responde y el AK8963 también.
  bool iniciar(TwoWire &bus, uint8_t direccion, uint8_t rango_acc_g,
               uint16_t rango_gir_dps, uint8_t dlpf_cfg);
  bool leer(LecturaImu &l);

  uint8_t whoAmI() const { return who_am_i_; }
  bool    magOk() const { return mag_ok_; }
  bool    ok() const { return ok_; }

 private:
  bool escribir(uint8_t dir, uint8_t reg, uint8_t valor);
  bool leerBytes(uint8_t dir, uint8_t reg, uint8_t n, uint8_t *dst);
  bool iniciarMagnetometro();

  TwoWire *bus_ = nullptr;
  uint8_t  dir_ = 0x68;
  uint8_t  who_am_i_ = 0;
  bool     ok_ = false;
  bool     mag_ok_ = false;
  float    asa_[3] = {1.0f, 1.0f, 1.0f};
  int16_t  ultimo_mag_[3] = {0, 0, 0};
};
