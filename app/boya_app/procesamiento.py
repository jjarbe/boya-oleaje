"""Procesamiento de una ráfaga: de cuentas crudas de la IMU a Hm0, Tp y θ.

Cadena (explicada con sus ecuaciones en docs/procesamiento.md):
  1. Cuentas -> unidades físicas (escalas de la hoja de datos).
  2. Ejes del magnetómetro AK8963 -> ejes del acelerómetro del MPU-9250.
  3. Calibración (sesgos, hierro duro y blando).
  4. Orientación con filtro de Madgwick (biblioteca ahrs, marco Norte-Oeste-Arriba).
  5. Aceleración al marco Este-Norte-Arriba (ENU) y resta de la gravedad.
  6. Espectros por el método de Welch y espectros cruzados.
  7. Hm0 = 4 sqrt(m0), Tp = 1/fp, dirección media con a1, b1.
  8. Elevación η(t) integrando dos veces en frecuencia y olas por cruce por cero
     ascendente: H media, H1/3, H máx, T media. Con olas regulares del canal se
     compara H (no Hm0: para una senoide Hm0 = √2·H).

Convención de dirección del proyecto: NÁUTICA, ángulo DESDE donde viene la ola,
medido desde el norte geográfico, en sentido horario.

Supuestos e incertidumbres:
  - Teoría lineal; la boya sigue la superficie (casco pequeño frente a la longitud de onda).
  - La división por (2πf)^4 amplifica el ruido de baja frecuencia: f1 debe quedar por
    encima del ruido de la IMU (se mide con la boya quieta).
  - El signo de la dirección se verificó con oleaje sintético (tests/); en el canal se
    valida con el eje conocido del canal.
  - El magnetómetro de la boya 1 es un QMC5883P (GY-273) y aquí todavía se aplican la
    escala y los ejes del AK8963. Por eso θ con la boya real aún no está validada.
    Altura y periodo se pueden calcular sin magnetómetro (con_magnetometro=False).

Autor: Juan José Giraldo Arbeláez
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
    """Factores de cuentas crudas (int16) a unidades, según el rango configurado en la IMU."""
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
    """Resultado de una ráfaga: parámetros espectrales y estadística ola por ola."""
    hm0: float            # m
    tp: float             # s
    direccion: float      # °, náutica (desde donde viene), NaN si no hay magnetómetro
    m0: float             # m²
    f: np.ndarray         # Hz
    s_eta: np.ndarray     # m²/Hz, espectro de elevación
    banda: tuple          # (f1, f2) Hz
    n_olas: int = 0                 # olas completas por cruce por cero ascendente
    h_media: float = float("nan")   # m
    h_tercio: float = float("nan")  # m, H1/3: media del tercio más alto
    h_max: float = float("nan")     # m
    t_media: float = float("nan")   # s, periodo medio por cruce por cero


# Rosa de 16 rumbos. La dirección náutica dice DESDE dónde viene la ola.
RUMBOS = (("N", "norte"), ("NNE", "norte-noreste"), ("NE", "noreste"), ("ENE", "este-noreste"),
          ("E", "este"), ("ESE", "este-sureste"), ("SE", "sureste"), ("SSE", "sur-sureste"),
          ("S", "sur"), ("SSO", "sur-suroeste"), ("SO", "suroeste"), ("OSO", "oeste-suroeste"),
          ("O", "oeste"), ("ONO", "oeste-noroeste"), ("NO", "noroeste"), ("NNO", "norte-noroeste"))


def punto_cardinal(grados: float) -> tuple[str, str]:
    """Grados náuticos -> (abreviatura, nombre) del rumbo de 16 puntos (sectores de 22,5°).

    348,75°–11,25° es N, 11,25°–33,75° es NNE, etc. NaN -> ("—", "sin dirección").
    """
    if grados is None or not np.isfinite(grados):
        return "—", "sin dirección"
    return RUMBOS[int(np.floor((grados % 360.0) / 22.5 + 0.5)) % 16]


def texto_direccion(grados: float) -> str:
    """'247° OSO' o '—'."""
    if grados is None or not np.isfinite(grados):
        return "—"
    g = round(float(grados)) % 360
    return f"{g}° {punto_cardinal(g)[0]}"


# ---------------------------------------------------------------- pasos 1 a 3: unidades, ejes y calibración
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


# ---------------------------------------------------------------- pasos 4 y 5: orientación y marco ENU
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
    # scipy ordena el cuaternión (x, y, z, w); ahrs, (w, x, y, z)
    rot = Rotation.from_quat(np.column_stack([q[:, 1], q[:, 2], q[:, 3], q[:, 0]]))
    nwu = rot.apply(acc)
    # Este = −Oeste; a la vertical se le resta la gravedad que mide el acelerómetro en reposo
    enu = np.column_stack([-nwu[:, 1], nwu[:, 0], nwu[:, 2] - G])
    if declinacion_deg:
        # Norte magnético -> geográfico: girar el plano horizontal por la declinación.
        d = np.deg2rad(declinacion_deg)
        e, n = enu[:, 0].copy(), enu[:, 1].copy()
        enu[:, 0] = e * np.cos(d) + n * np.sin(d)
        enu[:, 1] = -e * np.sin(d) + n * np.cos(d)
    return enu


# ---------------------------------------------------------------- pasos 6 y 7: espectros, Hm0, Tp y θ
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
        # Segmentos de ~n/4 (potencia de 2): unos 7 promedios con 50 % de traslape.
        # Antes n/8: con 160 s a 25 Hz daba Δf ≈ 0,1 Hz y Tp en saltos de ±0,4 s.
        nperseg = int(min(n, 2 ** int(np.floor(np.log2(max(n // 4, 16))))))
    kw = dict(fs=fs, nperseg=nperseg, window="hann", detrend="linear")

    f, s_zz = signal.welch(a[:, 2], **kw)
    banda = (f >= f1) & (f <= f2) & (f > 0)
    if not banda.any():
        raise ValueError(f"No hay frecuencias del espectro en la banda {f1}–{f2} Hz")

    # Dos integraciones en el tiempo = dividir el espectro entre (2πf)^4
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

    olas = olas_por_cruce_cero(elevacion(a[:, 2], fs, f1, f2), fs)
    return ResultadoOleaje(hm0=4.0 * np.sqrt(m0), tp=tp, direccion=direccion, m0=m0,
                           f=f, s_eta=s_eta, banda=(f1, f2), **olas)


# ---------------------------------------------------------------- paso 8: elevación y olas una por una
BORDE = 0.05  # fracción de cada extremo con ventana de Tukey; esas olas se descartan


def elevacion(az: np.ndarray, fs: float, f1: float, f2: float) -> np.ndarray:
    """η(t) en m desde la aceleración vertical: η̂(f) = −â(f)/(2πf)² en [f1, f2], 0 fuera.

    Ventana de Tukey (5 % por lado) para que los bordes no metan saltos; las olas
    de esos bordes no se cuentan (olas_por_cruce_cero).
    """
    z = np.asarray(az, float)
    z = z - z.mean()
    n = len(z)
    f = np.fft.rfftfreq(n, 1.0 / fs)
    banda = (f >= f1) & (f <= f2) & (f > 0)
    h = np.zeros_like(f)
    h[banda] = -1.0 / (2 * np.pi * f[banda]) ** 2
    return np.fft.irfft(np.fft.rfft(z * signal.windows.tukey(n, 2 * BORDE)) * h, n)


def olas_por_cruce_cero(eta: np.ndarray, fs: float) -> dict:
    """Olas por cruce por cero ascendente: H = cresta − valle entre dos cruces, T = tiempo entre cruces."""
    n = len(eta)
    # muestras justo antes de cada cruce ascendente, sin los bordes de la ventana
    zc = np.where((eta[:-1] < 0) & (eta[1:] >= 0))[0]
    zc = zc[(zc >= BORDE * n) & (zc <= (1 - BORDE) * n)]
    if len(zc) < 2:
        return {"n_olas": 0}
    alturas = np.array([eta[a:b + 1].max() - eta[a:b + 1].min() for a, b in zip(zc[:-1], zc[1:])])
    # instante del cruce interpolado, para que T no quede en múltiplos de 1/fs
    t = (zc + eta[zc] / (eta[zc] - eta[zc + 1])) / fs
    periodos = np.diff(t)
    tercio = np.sort(alturas)[::-1][:max(1, len(alturas) // 3)]
    return {"n_olas": len(alturas), "h_media": float(alturas.mean()), "h_tercio": float(tercio.mean()),
            "h_max": float(alturas.max()), "t_media": float(periodos.mean())}


# ---------------------------------------------------------------- calibración en reposo
GIRO_REPOSO_MAX_DPS = 0.5  # [PROPUESTA] desviación máxima del giro para aceptar "quieta" (reposo medido: 0,03 °/s)


def sesgo_giro_en_reposo(gir_c, esc: Escalas | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Sesgo del giróscopo (rad/s, 3) con la boya quieta: la media de cada eje.

    Devuelve (sesgo rad/s, desviación °/s). ValueError si la boya se movió
    (desviación de algún eje > GIRO_REPOSO_MAX_DPS). El sesgo cambia con la
    temperatura (2,98 -> 3,24 °/s en 40 min, 2026-12-17): medir en cada sesión.
    """
    esc = esc or Escalas()
    g = np.asarray(gir_c, float) * esc.gir
    desv = np.degrees(g.std(axis=0))
    if np.any(desv > GIRO_REPOSO_MAX_DPS):
        raise ValueError(f"la boya no estaba quieta: desviación del giro {np.round(desv, 2).tolist()} °/s "
                         f"(máximo {GIRO_REPOSO_MAX_DPS} °/s)")
    return g.mean(axis=0), desv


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
