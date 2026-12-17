"""Ajustes de la estación de punta a punta con el simulador (sin interfaz)."""
import time

import pytest

from boya_app import config
from boya_app.sistema import Sistema


def _esperar(condicion, segundos=10):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        if condicion():
            return True
        time.sleep(0.05)
    return False


def test_guardar_angulos_y_buzzer_en_la_estacion(tmp_path):
    cfg = config.cargar()
    cfg.simulado = True
    cfg.carpeta_datos = tmp_path
    sis = Sistema(cfg)
    sis.iniciar()
    try:
        assert _esperar(lambda: sis.est.ajustes_estacion is not None), "la estación no reportó sus ajustes"
        sis.fijar_angulos([10, 60, 110, 170])
        assert _esperar(lambda: sis.est.ajustes_estacion.angulos == (10, 60, 110, 170))
        sis.fijar_buzzer([2000, 0, 3500], 3000, 400)
        assert _esperar(lambda: sis.est.ajustes_estacion.tonos == (2000, 0, 3500))
        assert (sis.est.ajustes_estacion.cada_ms, sis.est.ajustes_estacion.pitido_ms) == (3000, 400)
        with pytest.raises(ValueError):
            sis.fijar_angulos([0, 0, 0, 999])
    finally:
        sis.detener()
