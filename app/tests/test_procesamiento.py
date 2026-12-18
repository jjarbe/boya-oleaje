"""Pruebas del procesamiento con oleaje sintético de parámetros conocidos.

Ola monocromática de amplitud a: Hm0 = 4·sqrt(a²/2) = 2·sqrt(2)·a.
Desplazamientos de una partícula en aguas profundas (teoría lineal), en x = 0:
  vertical   ζ(t) = a cos(ωt)
  horizontal ξ(t) = a sin(ωt), en la dirección de propagación.
"""

import numpy as np
import pytest
from scipy.spatial.transform import Rotation

from boya_app.procesamiento import (G, MAG_UT_POR_CUENTA, Calibracion, Escalas, aceleracion_enu,
                                    orientacion, parametros_oleaje, procesar_rafaga)

FS = 20.0
DUR = 600.0
A = 0.10        # m
T = 2.0         # s
F1, F2 = 0.2, 2.0


def ola_enu(nautica_desde_deg: float, ruido: float = 0.0, semilla: int = 0) -> np.ndarray:
    """Aceleración ENU (sin gravedad) de una ola que VIENE desde nautica_desde_deg."""
    t = np.arange(0, DUR, 1 / FS)
    w = 2 * np.pi / T
    hacia_compas = np.deg2rad((nautica_desde_deg + 180.0) % 360.0)  # azimut hacia donde va
    ue, un = np.sin(hacia_compas), np.cos(hacia_compas)
    zeta = A * np.cos(w * t)
    xi = A * np.sin(w * t)
    acc = -w ** 2 * np.column_stack([xi * ue, xi * un, zeta])
    if ruido:
        acc += np.random.default_rng(semilla).normal(0, ruido, acc.shape)
    return acc


@pytest.mark.parametrize("desde", [0, 45, 90, 135, 180, 225, 270, 315])
def test_altura_periodo_y_direccion(desde):
    r = parametros_oleaje(ola_enu(desde, ruido=0.01), FS, F1, F2)
    assert r.hm0 == pytest.approx(2 * np.sqrt(2) * A, rel=0.05)
    assert r.tp == pytest.approx(T, rel=0.05)
    error = (r.direccion - desde + 180) % 360 - 180
    assert abs(error) < 2.0


def test_marco_de_ahrs_es_norte_oeste_arriba():
    """Con la boya quieta y su eje x apuntando al este, ese eje debe salir como Este."""
    n = 2000
    inc = np.deg2rad(30)
    campo_enu = np.array([0, np.cos(inc), -np.sin(inc)]) * 40.0  # µT, norte y hacia abajo
    cuerpo_desde_enu = Rotation.identity()  # x del cuerpo = este
    acc = np.tile(cuerpo_desde_enu.apply([0, 0, G]), (n, 1))
    mag = np.tile(cuerpo_desde_enu.apply(campo_enu), (n, 1))
    q = orientacion(acc, np.zeros((n, 3)), mag, 50.0)
    # Un empuje de 1 m/s² en x del cuerpo debe aparecer en el Este
    empuje = acc + np.array([1.0, 0, 0])
    enu = aceleracion_enu(empuje[-10:], q[-10:])
    assert enu[-1] == pytest.approx([1.0, 0.0, 0.0], abs=0.02)


@pytest.mark.parametrize("rumbo_boya", [0, 70, 200])
def test_cadena_completa_desde_cuentas(rumbo_boya):
    """Boya nivelada pero girada en el plano: la dirección no debe depender de su rumbo."""
    desde = 120.0
    a_enu = ola_enu(desde)
    n = len(a_enu)
    inc = np.deg2rad(30)
    campo_enu = np.array([0, np.cos(inc), -np.sin(inc)]) * 40.0
    # rotación del marco ENU al cuerpo: la boya mira rumbo_boya grados al este del norte
    cuerpo_desde_enu = Rotation.from_euler("z", rumbo_boya, degrees=True)
    acc_cuerpo = cuerpo_desde_enu.apply(a_enu + [0, 0, G])
    mag_cuerpo = cuerpo_desde_enu.apply(np.tile(campo_enu, (n, 1)))
    # A cuentas crudas; el magnetómetro vuelve a los ejes del AK8963 (inversa de alinear)
    esc = Escalas()
    acc_c = np.round(acc_cuerpo / esc.acc)
    gir_c = np.zeros((n, 3))  # sin giro: la boya solo sube y baja y se desplaza
    mag_ak = np.column_stack([mag_cuerpo[:, 1], mag_cuerpo[:, 0], -mag_cuerpo[:, 2]])
    mag_c = np.round(mag_ak / MAG_UT_POR_CUENTA)

    r = procesar_rafaga(acc_c, gir_c, mag_c, FS, F1, F2, esc, Calibracion())
    assert r.hm0 == pytest.approx(2 * np.sqrt(2) * A, rel=0.1)
    assert r.tp == pytest.approx(T, rel=0.05)
    error = (r.direccion - desde + 180) % 360 - 180
    assert abs(error) < 5.0



def test_sin_magnetometro_da_altura_y_periodo():
    """GY-91 con MPU-6500: el magnetómetro envía ceros. Hm0 y Tp salen; θ es NaN."""
    a_enu = ola_enu(120.0)
    n = len(a_enu)
    esc = Escalas()
    acc_c = np.round((a_enu + [0, 0, G]) / esc.acc)
    r = procesar_rafaga(acc_c, np.zeros((n, 3)), np.zeros((n, 3)), FS, F1, F2, esc, Calibracion())
    assert r.hm0 == pytest.approx(2 * np.sqrt(2) * A, rel=0.1)
    assert r.tp == pytest.approx(T, rel=0.05)
    assert np.isnan(r.direccion)

def test_declinacion_suma_al_rumbo():
    """Con declinación +10° (norte magnético al este del geográfico) la dirección sube 10°."""
    desde_magnetico = 100.0
    a_mag = ola_enu(desde_magnetico)
    q = np.tile([1.0, 0, 0, 0], (len(a_mag), 1))  # identidad: cuerpo = Norte-Oeste-Arriba
    # pasar de ENU a cuerpo NWU para que aceleracion_enu lo devuelva a ENU
    acc_nwu = np.column_stack([a_mag[:, 1], -a_mag[:, 0], a_mag[:, 2] + G])
    enu = aceleracion_enu(acc_nwu, q, declinacion_deg=10.0)
    r = parametros_oleaje(enu, FS, F1, F2)
    assert r.direccion == pytest.approx(desde_magnetico + 10.0, abs=1.0)


# ---------------------------------------------------------------- cruce por cero, rumbos, sesgo
from boya_app.procesamiento import (elevacion, olas_por_cruce_cero, punto_cardinal,  # noqa: E402
                                    sesgo_giro_en_reposo, texto_direccion)


def test_cruce_por_cero_ola_regular():
    """Senoide de amplitud A: H = 2A en cada ola y T exacto; Hm0 = √2·H."""
    r = parametros_oleaje(ola_enu(0, ruido=0.01), FS, F1, F2)
    assert r.h_media == pytest.approx(2 * A, rel=0.03)
    assert r.h_tercio == pytest.approx(2 * A, rel=0.03)
    assert r.t_media == pytest.approx(T, rel=0.01)
    assert r.n_olas == pytest.approx(0.9 * DUR / T, abs=3)  # sin el 5 % de cada borde
    assert r.hm0 == pytest.approx(np.sqrt(2) * r.h_media, rel=0.05)


def test_elevacion_recupera_el_desplazamiento():
    t = np.arange(0, DUR, 1 / FS)
    w = 2 * np.pi / T
    eta = elevacion(-w ** 2 * A * np.cos(w * t), FS, F1, F2)
    medio = slice(int(0.1 * len(t)), int(0.9 * len(t)))
    assert np.max(np.abs(eta[medio] - A * np.cos(w * t[medio]))) < 0.005


def test_cruce_por_cero_sin_olas():
    assert olas_por_cruce_cero(np.zeros(1000), FS) == {"n_olas": 0}


@pytest.mark.parametrize("grados, abrev", [(0, "N"), (11.2, "N"), (11.3, "NNE"), (45, "NE"), (90, "E"),
                                           (180, "S"), (202.5, "SSO"), (247, "OSO"), (270, "O"),
                                           (315, "NO"), (348.7, "NNO"), (348.8, "N"), (359.9, "N"), (-90, "O")])
def test_punto_cardinal(grados, abrev):
    assert punto_cardinal(grados)[0] == abrev


def test_texto_direccion():
    assert texto_direccion(247.4) == "247° OSO"
    assert texto_direccion(359.7) == "0° N"
    assert texto_direccion(float("nan")) == "—"
    assert punto_cardinal(float("nan")) == ("—", "sin dirección")


def test_sesgo_giro_en_reposo():
    esc = Escalas()
    rng = np.random.default_rng(1)
    sesgo_dps = np.array([3.0, 0.3, -0.1])
    gir_c = np.round((np.deg2rad(sesgo_dps) + rng.normal(0, np.deg2rad(0.03), (3000, 3))) / esc.gir)
    sesgo, desv = sesgo_giro_en_reposo(gir_c, esc)
    assert np.degrees(sesgo) == pytest.approx(sesgo_dps, abs=0.01)
    assert np.all(desv < 0.1)
    movida = gir_c + np.round(np.deg2rad(10) * np.sin(np.arange(3000) / 10)[:, None] / esc.gir)
    with pytest.raises(ValueError, match="no estaba quieta"):
        sesgo_giro_en_reposo(movida, esc)
