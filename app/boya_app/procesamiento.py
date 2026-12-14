"""Procesamiento de una ráfaga: de cuentas crudas de la IMU a Hm0, Tp y θ.

Cadena (docs/arquitectura.md, sección Procesamiento):
  1. Cuentas -> unidades físicas (escalas de la hoja de datos).
  2. Ejes del magnetómetro AK8963 -> ejes del acelerómetro del MPU-9250.
  3. Calibración (sesgos, hierro duro y blando).
  4. Orientación con filtro de Madgwick (biblioteca ahrs, marco Norte-Oeste-Arriba).
  5. Aceleración al marco Este-Norte-Arriba (ENU) y resta de la gravedad.
  6. Espectros por el método de Welch y espectros cruzados.
  7. Hm0 = 4 sqrt(m0), Tp = 1/fp, dirección media con a1, b1.

Convención de dirección del proyecto: NÁUTICA, ángulo DESDE donde viene la ola,
medido desde el norte geográfico, en sentido horario.

Supuestos e incertidumbres (también en CLAUDE.md):
  - Teoría lineal; la boya sigue la superficie (casco pequeño frente a la longitud de onda).
  - La división por (2πf)^4 amplifica el ruido de baja frecuencia: f1 debe quedar por
    encima del ruido de la IMU (se mide con la boya quieta).
  - El signo de la dirección se verificó con oleaje sintético (tests/); en el canal se
    valida con el eje conocido del canal.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from scipy import signal
from scipy.spatial.transform import Rotation

G = 9.80665  # m/s²

# AK8963 en modo 16 bits: 0.15 µT por cuenta (hoja de datos del AK8963).
MAG_UT_POR_CUENTA = 0.15


@dataclass
class Escalas:
    rango_acc_g: int = 2
    rango_gir_dps: int = 250

    @property
    def acc(self) -> float:  # m/s² por cuenta
        return self.rango_acc_g * G / 32768.0

    @property
    def gir(self) -> float:  # rad/s por cuenta
        return np.deg2rad(self.rango_gir_dps / 32768.0)


@dataclass
class Calibracion:
    """Coeficientes de calibración. Valores neutros hasta que se midan."""

    sesgo_acc: np.ndarray = None      # m/s², 3
    sesgo_gir: np.ndarray = None      # rad/s, 3
    hierro_duro: np.ndarray = None    # µT, 3 (desfase del magnetómetro)
    hierro_blando: np.ndarray = None  # 3x3, adimensional
    declinacion_deg: float = 0.0      # declinación magnética del sitio (+ al este)

    def __post_init__(self):
        if self.sesgo_acc is None:
            self.sesgo_acc = np.zeros(3)
        if self.sesgo_gir is None:
            self.sesgo_gir = np.zeros(3)
        if self.hierro_duro is None:
            self.hierro_duro = np.zeros(3)
        if self.hierro_blando is None:
            self.hierro_blando = np.eye(3)


@dataclass
class ResultadoOleaje:
    hm0: float            # m
    tp: float             # s
    direccion: float      # °, náutica (desde donde viene), NaN si no hay magnetómetro
    m0: float             # m²
    f: np.ndarray         # Hz
    s_eta: np.ndarray     # m²/Hz, espectro de elevación
    banda: tuple          # (f1, f2) Hz


# ---------------------------------------------------------------- 1–3
def a_unidades(acc_c, gir_c, mag_c, esc: Escalas, cal: Calibracion):
    """Cuentas crudas (N x 3) -> acc m/s², gir rad/s, mag µT en ejes del acelerómetro."""
    acc = np.asarray(acc_c, float) * esc.acc - cal.sesgo_acc
    gir = np.asarray(gir_c, float) * esc.gir - cal.sesgo_gir
    mag = alinear_magnetometro(np.asarray(mag_c, float) * MAG_UT_POR_CUENTA)
    mag = (mag - cal.hierro_duro) @ cal.hierro_blando.T
    return acc, gir, mag


def alinear_magnetometro(mag_ak: np.ndarray) -> np.ndarray:
    """Ejes del AK8963 -> ejes del acelerómetro del MPU-9250.

    En el MPU-9250: x_acc = y_mag, y_acc = x_mag, z_acc = -z_mag.
    [VERIFICAR con el módulo real girándolo con el norte conocido.]
    """
    m = np.atleast_2d(mag_ak)
    return np.column_stack([m[:, 1], m[:, 0], -m[:, 2]])


# ---------------------------------------------------------------- 4–5
def orientacion(acc, gir, mag, fs: float, ganancia: float | None = None) -> np.ndarray:
    """Cuaterniones (N x 4, w x y z) del cuerpo al marco Norte-Oeste-Arriba de ahrs.

    Con magnetómetro usa MARG; sin él (mag None) solo IMU, que sirve para la
    vertical (altura y periodo) pero no para la dirección.
    """
    from ahrs.filters import Madgwick

    kw = {"frequency": fs}
    if ganancia is not None:
        kw["gain"] = ganancia
    if mag is None:
        return Madgwick(gyr=gir, acc=acc, **kw).Q
    return Madgwick(gyr=gir, acc=acc, mag=np.asarray(mag) / 1000.0, **kw).Q  # ahrs espera mT


def aceleracion_enu(acc, q, declinacion_deg: float = 0.0) -> np.ndarray:
    """Aceleración del cuerpo al marco Este-Norte-Arriba geográfico, sin gravedad.

    ahrs (Madgwick) usa Norte-Oeste-Arriba magnético y su cuaternión lleva vectores
    del cuerpo a ese marco (verificado en tests/test_procesamiento.py).
    """
    rot = Rotation.from_quat(np.column_stack([q[:, 1], q[:, 2], q[:, 3], q[:, 0]]))
    nwu = rot.apply(acc)
    enu = np.column_stack([-nwu[:, 1], nwu[:, 0], nwu[:, 2] - G])
    if declinacion_deg:
        # Norte magnético -> geográfico: girar el plano horizontal por la declinación.
        d = np.deg2rad(declinacion_deg)
        e, n = enu[:, 0].copy(), enu[:, 1].copy()
        enu[:, 0] = e * np.cos(d) + n * np.sin(d)
        enu[:, 1] = -e * np.sin(d) + n * np.cos(d)
    return enu


# ---------------------------------------------------------------- 6–7
def parametros_oleaje(a_enu: np.ndarray, fs: float, f1: float, f2: float,
                      nperseg: int | None = None, con_direccion: bool = True) -> ResultadoOleaje:
    """Hm0, Tp y dirección media a partir de la aceleración ENU (N x 3).

    S_ηη(f) = S_azaz(f) / (2πf)^4 dentro de [f1, f2]
    m0 = ∫ S_ηη df,  Hm0 = 4 sqrt(m0),  Tp = 1/fp
    a1 = Q_ze / sqrt(C_zz (C_ee + C_nn)),  b1 = Q_zn / sqrt(...)
    θ_hacia = atan2(b1, a1) en el pico (ángulo matemático, desde el este, antihorario)
    θ_náutica = (270° − θ_hacia) mod 360°
    El factor (2πf)^4 se cancela en a1 y b1, por eso se usan aceleraciones directo.
    """
    a = np.asarray(a_enu, float)
    a = a - a.mean(axis=0)
    n = len(a)
    if nperseg is None:
        nperseg = int(min(n, 2 ** int(np.floor(np.log2(max(n // 8, 16))))))
    kw = dict(fs=fs, nperseg=nperseg, window="hann", detrend="linear")

    f, s_zz = signal.welch(a[:, 2], **kw)
    banda = (f >= f1) & (f <= f2) & (f > 0)
    if not banda.any():
        raise ValueError(f"No hay frecuencias del espectro en la banda {f1}–{f2} Hz")

    s_eta = np.zeros_like(s_zz)
    s_eta[banda] = s_zz[banda] / (2 * np.pi * f[banda]) ** 4
    m0 = float(np.trapezoid(s_eta[banda], f[banda]))
    i_pico = int(np.argmax(np.where(banda, s_eta, -np.inf)))
    tp = 1.0 / f[i_pico]

    direccion = float("nan")
    if con_direccion:
        _, c_ee = signal.welch(a[:, 0], **kw)
        _, c_nn = signal.welch(a[:, 1], **kw)
        _, p_ze = signal.csd(a[:, 2], a[:, 0], **kw)
        _, p_zn = signal.csd(a[:, 2], a[:, 1], **kw)
        norma = np.sqrt(s_zz[i_pico] * (c_ee[i_pico] + c_nn[i_pico]))
        # scipy.signal.csd(z, x) = conj(Z)·X. Con esa convención, una ola que viaja
        # hacia +x da Im(P_zx) < 0, por eso el signo menos. Comprobado con oleaje
        # sintético en tests/test_procesamiento.py (sin el signo sale 180° invertida).
        a1 = -np.imag(p_ze[i_pico]) / norma
        b1 = -np.imag(p_zn[i_pico]) / norma
        theta_hacia = np.degrees(np.arctan2(b1, a1))
        direccion = float((270.0 - theta_hacia) % 360.0)

    return ResultadoOleaje(hm0=4.0 * np.sqrt(m0), tp=tp, direccion=direccion, m0=m0,
                           f=f, s_eta=s_eta, banda=(f1, f2))


def procesar_rafaga(acc_c, gir_c, mag_c, fs: float, f1: float, f2: float,
                    esc: Escalas | None = None, cal: Calibracion | None = None,
                    con_magnetometro: bool | None = None) -> ResultadoOleaje:
    """Cadena completa desde cuentas crudas.

    con_magnetometro=None lo decide con los datos: si el magnetómetro envió solo
    ceros (p. ej. GY-91 con MPU-6500, sin AK8963), se usa Madgwick IMU y la
    dirección sale NaN. Con MARG y campo cero, Madgwick da cuaterniones nulos.
    """
    if con_magnetometro is None:
        con_magnetometro = bool(np.any(np.asarray(mag_c) != 0))
    esc = esc or Escalas()
    cal = cal or Calibracion()
    acc, gir, mag = a_unidades(acc_c, gir_c, mag_c, esc, cal)
    q = orientacion(acc, gir, mag if con_magnetometro else None, fs)
    a_enu = aceleracion_enu(acc, q, cal.declinacion_deg)
    return parametros_oleaje(a_enu, fs, f1, f2, con_direccion=con_magnetometro)
