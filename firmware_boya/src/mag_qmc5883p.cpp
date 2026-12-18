/*
 ******************************************************************************
 * @file    mag_qmc5883p.cpp
 * @author  Juan José Giraldo Arbeláez
 * @brief   Implementación del driver del QMC5883P (ver mag_qmc5883p.h)
 ******************************************************************************
 *
 * Las direcciones de los registros salen de la tabla 14 de la hoja de datos.
 ******************************************************************************
 */

#include "mag_qmc5883p.h"

static const uint8_t R_CHIPID = 0x00;
static const uint8_t R_XOUT_L = 0x01;
static const uint8_t R_ESTADO = 0x09;
static const uint8_t R_CTRL1  = 0x0A;
static const uint8_t R_CTRL2  = 0x0B;
static const uint8_t R_SIGNO  = 0x29;
static const uint8_t CHIPID_QMC5883P = 0x80;

// Escribe un registro. true si el chip respondió.
bool MagQmc5883p::escribir(uint8_t reg, uint8_t valor) {
  bus_->beginTransmission(dir_);
  bus_->write(reg);
  bus_->write(valor);
  return bus_->endTransmission() == 0;
}

// Lee n registros consecutivos a partir de reg.
bool MagQmc5883p::leerBytes(uint8_t reg, uint8_t n, uint8_t *dst) {
  bus_->beginTransmission(dir_);
  bus_->write(reg);
  if (bus_->endTransmission(false) != 0) return false;
  if (bus_->requestFrom((int)dir_, (int)n) != n) return false;
  for (uint8_t i = 0; i < n; i++) dst[i] = bus_->read();
  return true;
}

// Comprueba el CHIPID antes de configurar: otros módulos GY-273 traen chips
// distintos (HMC5883L, QMC5883L) con otra dirección y otros registros.
bool MagQmc5883p::iniciar(TwoWire &bus, uint8_t direccion, uint8_t ctrl1, uint8_t ctrl2) {
  bus_ = &bus;
  dir_ = direccion;
  ok_ = false;
  if (!leerBytes(R_CHIPID, 1, &chip_id_) || chip_id_ != CHIPID_QMC5883P) return false;

  // Secuencia del ejemplo 7.1 de la hoja de datos: signo de ejes, control 2, control 1.
  // Se pasa por suspensión antes de cambiar de modo (sección 9.2.3).
  bool ok = escribir(R_CTRL1, 0x00);
  ok = ok && escribir(R_SIGNO, 0x06);
  ok = ok && escribir(R_CTRL2, ctrl2);
  ok = ok && escribir(R_CTRL1, ctrl1);
  delay(10);
  ok_ = ok;
  return ok_;
}

// Si todavía no hay dato nuevo (DRDY = 0), entrega el último leído.
bool MagQmc5883p::leer(int16_t mag[3]) {
  bool nuevo = false;
  if (ok_) {
    uint8_t st = 0;
    if (leerBytes(R_ESTADO, 1, &st) && (st & 0x01)) {  // DRDY
      saturado_ = st & 0x02;                           // OVFL: algún eje fuera de ±30000
      uint8_t b[6];
      if (leerBytes(R_XOUT_L, 6, b)) {
        for (int i = 0; i < 3; i++) ultimo_[i] = (int16_t)((b[2 * i + 1] << 8) | b[2 * i]);
        nuevo = true;
      }
    }
  }
  for (int i = 0; i < 3; i++) mag[i] = ultimo_[i];
  return nuevo;
}
