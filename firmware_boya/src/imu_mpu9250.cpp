/*
 ******************************************************************************
 * @file    imu_mpu9250.cpp
 * @author  Juan José Giraldo Arbeláez
 * @brief   Implementación del driver del MPU-9250 / MPU-6500 (ver imu_mpu9250.h)
 ******************************************************************************
 *
 * Nombres de registros según el mapa de registros de InvenSense (MPU-9250) y la
 * hoja de datos de AKM (AK8963).
 ******************************************************************************
 */

#include "imu_mpu9250.h"

// Registros del MPU-9250 (hoja de registros de InvenSense)
static const uint8_t R_SMPLRT_DIV    = 0x19;
static const uint8_t R_CONFIG        = 0x1A;
static const uint8_t R_GYRO_CONFIG   = 0x1B;
static const uint8_t R_ACCEL_CONFIG  = 0x1C;
static const uint8_t R_ACCEL_CONFIG2 = 0x1D;
static const uint8_t R_INT_PIN_CFG   = 0x37;
static const uint8_t R_ACCEL_XOUT_H  = 0x3B;
static const uint8_t R_USER_CTRL     = 0x6A;
static const uint8_t R_PWR_MGMT_1    = 0x6B;
static const uint8_t R_PWR_MGMT_2    = 0x6C;
static const uint8_t R_WHO_AM_I      = 0x75;

// AK8963
static const uint8_t AK_DIR   = 0x0C;
static const uint8_t AK_WIA   = 0x00;  // debe valer 0x48
static const uint8_t AK_ST1   = 0x02;
static const uint8_t AK_HXL   = 0x03;  // HXL..HZH y luego ST2 (0x09)
static const uint8_t AK_CNTL1 = 0x0A;
static const uint8_t AK_ASAX  = 0x10;

// Escribe un registro. true si el dispositivo respondió.
bool ImuMpu9250::escribir(uint8_t dir, uint8_t reg, uint8_t valor) {
  bus_->beginTransmission(dir);
  bus_->write(reg);
  bus_->write(valor);
  return bus_->endTransmission() == 0;
}

// Lee n registros consecutivos a partir de reg.
bool ImuMpu9250::leerBytes(uint8_t dir, uint8_t reg, uint8_t n, uint8_t *dst) {
  bus_->beginTransmission(dir);
  bus_->write(reg);
  if (bus_->endTransmission(false) != 0) return false;
  if (bus_->requestFrom((int)dir, (int)n) != n) return false;
  for (uint8_t i = 0; i < n; i++) dst[i] = bus_->read();
  return true;
}

bool ImuMpu9250::iniciar(TwoWire &bus, uint8_t direccion, uint8_t rango_acc_g,
                         uint16_t rango_gir_dps, uint8_t dlpf_cfg) {
  bus_ = &bus;
  dir_ = direccion;
  ok_ = false;
  mag_ok_ = false;

  // Hasta 3 intentos: con el GY-273 en el bus, la primera lectura tras el arranque
  // fallaba (Error -1) aunque las siguientes salen bien (diagnóstico del 2026-12-15).
  bool leido = false;
  for (int i = 0; i < 3 && !leido; i++) {
    leido = leerBytes(dir_, R_WHO_AM_I, 1, &who_am_i_);
    if (!leido) delay(10);
  }
  if (!leido) return false;

  escribir(dir_, R_PWR_MGMT_1, 0x80);  // reinicio
  delay(100);
  escribir(dir_, R_PWR_MGMT_1, 0x01);  // reloj PLL automático
  escribir(dir_, R_PWR_MGMT_2, 0x00);  // todos los ejes activos
  delay(10);

  // Rango pedido -> código de escala del registro (0 a 3).
  uint8_t fs_acc = 0;
  switch (rango_acc_g) { case 4: fs_acc = 1; break; case 8: fs_acc = 2; break; case 16: fs_acc = 3; break; default: fs_acc = 0; }
  uint8_t fs_gir = 0;
  switch (rango_gir_dps) { case 500: fs_gir = 1; break; case 1000: fs_gir = 2; break; case 2000: fs_gir = 3; break; default: fs_gir = 0; }

  escribir(dir_, R_CONFIG, dlpf_cfg & 0x07);
  escribir(dir_, R_GYRO_CONFIG, fs_gir << 3);           // FCHOICE_B = 00 -> DLPF activo
  escribir(dir_, R_ACCEL_CONFIG, fs_acc << 3);
  escribir(dir_, R_ACCEL_CONFIG2, dlpf_cfg & 0x07);     // ACCEL_FCHOICE_B = 0 -> DLPF activo
  escribir(dir_, R_SMPLRT_DIV, 0);

  // Bypass I2C para hablar directo con el AK8963
  escribir(dir_, R_USER_CTRL, 0x00);
  escribir(dir_, R_INT_PIN_CFG, 0x02);
  delay(10);

  ok_ = true;
  mag_ok_ = iniciarMagnetometro();
  return ok_ && mag_ok_;
}

// Arranca el AK8963 y lee su ajuste de sensibilidad (ASA), propio de cada chip:
// H_corregido = H · ((ASA − 128)·0,5/128 + 1), según su hoja de datos.
bool ImuMpu9250::iniciarMagnetometro() {
  uint8_t wia = 0;
  if (!leerBytes(AK_DIR, AK_WIA, 1, &wia) || wia != 0x48) return false;

  escribir(AK_DIR, AK_CNTL1, 0x00);  // apagado
  delay(10);
  escribir(AK_DIR, AK_CNTL1, 0x0F);  // modo ROM de fábrica
  delay(10);
  uint8_t asa[3];
  if (!leerBytes(AK_DIR, AK_ASAX, 3, asa)) return false;
  for (int i = 0; i < 3; i++) asa_[i] = ((float)asa[i] - 128.0f) * 0.5f / 128.0f + 1.0f;

  escribir(AK_DIR, AK_CNTL1, 0x00);
  delay(10);
  escribir(AK_DIR, AK_CNTL1, 0x16);  // 16 bits, medición continua a 100 Hz
  delay(10);
  return true;
}

// Los datos del MPU vienen con el byte alto primero; los del AK8963, al revés.
// Si el magnetómetro no tiene dato nuevo se repite el último.
bool ImuMpu9250::leer(LecturaImu &l) {
  if (!ok_) return false;
  uint8_t b[14];
  if (!leerBytes(dir_, R_ACCEL_XOUT_H, 14, b)) return false;
  for (int i = 0; i < 3; i++) {
    l.acc[i] = (int16_t)((b[2 * i] << 8) | b[2 * i + 1]);
    l.gir[i] = (int16_t)((b[8 + 2 * i] << 8) | b[8 + 2 * i + 1]);  // b[6..7] es temperatura
  }

  l.mag_nueva = false;
  if (mag_ok_) {
    uint8_t st1 = 0;
    if (leerBytes(AK_DIR, AK_ST1, 1, &st1) && (st1 & 0x01)) {
      uint8_t m[7];  // HXL..HZH + ST2 (leer ST2 libera el siguiente dato)
      if (leerBytes(AK_DIR, AK_HXL, 7, m) && !(m[6] & 0x08)) {  // bit HOFL = saturación
        for (int i = 0; i < 3; i++) {
          int16_t crudo = (int16_t)((m[2 * i + 1] << 8) | m[2 * i]);  // little-endian
          ultimo_mag_[i] = (int16_t)lroundf(crudo * asa_[i]);
        }
        l.mag_nueva = true;
      }
    }
  }
  for (int i = 0; i < 3; i++) l.mag[i] = ultimo_mag_[i];
  return true;
}
