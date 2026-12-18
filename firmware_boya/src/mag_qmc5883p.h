/*
 ******************************************************************************
 * @file    mag_qmc5883p.h
 * @author  Juan José Giraldo Arbeláez
 * @brief   Driver mínimo del magnetómetro QMC5883P (módulo GY-273), por I2C
 ******************************************************************************
 *
 * El GY-91 de la boya 1 no trae magnetómetro y sin él no hay referencia del
 * norte, que hace falta para la dirección del oleaje. Por eso se agregó el
 * GY-273 en el mismo bus I2C.
 *
 * Registros según la hoja de datos de QST, "QMC5883P Datasheet" Rev. C
 * (documento 13-52-19), tabla 14 y ejemplo 7.1 [DATO]:
 *   00H CHIPID = 0x80; 01H..06H X, Y, Z en 16 bits, complemento a 2, LSB primero;
 *   09H estado (bit0 DRDY, bit1 OVFL); 0AH control 1; 0BH control 2;
 *   29H = 0x06 define el signo de los ejes (solo aparece en los ejemplos).
 *
 * Entrega cuentas crudas en los ejes del chip. La escala, la alineación con el
 * acelerómetro y la calibración se hacen en la app (Python).
 ******************************************************************************
 */

#pragma once
#include <Arduino.h>
#include <Wire.h>

class MagQmc5883p {
 public:
  // ctrl1 y ctrl2 son los valores de los registros 0AH y 0BH (ver config.h).
  bool iniciar(TwoWire &bus, uint8_t direccion, uint8_t ctrl1, uint8_t ctrl2);
  // Actualiza mag con el último dato. Devuelve true si había un dato nuevo.
  bool leer(int16_t mag[3]);

  bool    ok() const { return ok_; }
  uint8_t chipId() const { return chip_id_; }
  // true si en la última lectura algún eje se salió del rango (imán o metal cerca).
  bool    saturado() const { return saturado_; }

 private:
  // Acceso a registros por I2C.
  bool escribir(uint8_t reg, uint8_t valor);
  bool leerBytes(uint8_t reg, uint8_t n, uint8_t *dst);

  TwoWire *bus_ = nullptr;
  uint8_t  dir_ = 0x2C;
  uint8_t  chip_id_ = 0;
  bool     ok_ = false;
  bool     saturado_ = false;
  int16_t  ultimo_[3] = {0, 0, 0};
};
