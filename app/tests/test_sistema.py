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


def test_guardar_calibracion_conserva_otras_claves(tmp_path):
    import json
    from boya_app.registro import guardar_calibracion
    ruta = tmp_path / "calibracion.json"
    ruta.write_text(json.dumps({"hierro_duro": [1, 2, 3]}))
    guardar_calibracion(ruta, {"sesgo_gir": [0.1, 0.2, 0.3]})
    d = json.loads(ruta.read_text(encoding="utf-8"))
    assert d == {"hierro_duro": [1, 2, 3], "sesgo_gir": [0.1, 0.2, 0.3]}


def test_resultados_csv_con_columnas_nuevas_aparta_el_viejo(tmp_path):
    from boya_app.registro import anotar_resultado
    anotar_resultado(tmp_path, {"a": 1, "b": 2})
    anotar_resultado(tmp_path, {"a": 1, "b": 2, "c": 3})
    assert (tmp_path / "resultados.csv").read_text(encoding="utf-8").splitlines()[0] == "a,b,c"
    assert len(list(tmp_path.glob("resultados_hasta_*.csv"))) == 1


def test_calibrar_sesgo_con_la_ultima_rafaga(tmp_path):
    import numpy as np
    from boya_app.procesamiento import Escalas
    cfg = config.cargar()
    cfg.archivo_calibracion = str(tmp_path / "calibracion.json")  # ruta absoluta: no toca el del repo
    sis = Sistema(cfg)
    with pytest.raises(ValueError, match="todavía no hay"):
        sis.calibrar_sesgo_giro()
    x = np.zeros((1500, 9))
    x[:, 3] = round(np.deg2rad(3.0) / Escalas().gir)  # 3 °/s en x, quieta
    sis._ultima_rafaga = (7, x)
    sis.calibrar_sesgo_giro()
    assert np.degrees(cfg.calibracion().sesgo_gir) == pytest.approx([3.0, 0, 0], abs=0.01)
    x[:, 4] = np.round(np.deg2rad(20) * np.sin(np.arange(1500) / 5) / Escalas().gir)  # se movió
    with pytest.raises(ValueError, match="no estaba quieta"):
        sis.calibrar_sesgo_giro()


def test_umbrales_se_guardan_y_recalculan_el_nivel(tmp_path):
    import math
    import shutil
    import tomllib
    from types import SimpleNamespace
    from boya_app.sistema import Resultado
    ruta = tmp_path / "config.toml"
    shutil.copy(config.RAIZ_APP / "config.ejemplo.toml", ruta)
    cfg = config.cargar(ruta)
    sis = Sistema(cfg)
    oleaje = SimpleNamespace(hm0=0.15)
    sis.est.resultados.insert(0, Resultado(3, "", oleaje, 0.0, True, "x.csv", 0))
    assert sis.fijar_umbrales(0.10, 0.20) == 2
    assert sis.est.nivel == 2
    d = tomllib.loads(ruta.read_text(encoding="utf-8"))
    assert d["alerta"] == {"h1": 0.1, "h2": 0.2}
    assert "[thingspeak]" in ruta.read_text(encoding="utf-8")  # el resto del archivo sigue igual
    assert sis.fijar_umbrales(0.05, 0.12) == 3
    assert sis.fijar_umbrales(math.nan, math.nan) == 0
    assert math.isnan(tomllib.loads(ruta.read_text(encoding="utf-8"))["alerta"]["h1"])
    for malos in [(0.2, 0.1), (0, 0.1), (0.1, math.nan), (0.1, 9)]:
        with pytest.raises(ValueError):
            sis.fijar_umbrales(*malos)


def test_guardar_umbrales_agrega_la_seccion_si_falta(tmp_path):
    import tomllib
    ruta = tmp_path / "config.toml"
    ruta.write_text('[conexion]\npuerto = "/dev/ttyUSB0"\n')
    config.guardar_umbrales(ruta, 0.1, 0.25)
    d = tomllib.loads(ruta.read_text(encoding="utf-8"))
    assert d["alerta"] == {"h1": 0.1, "h2": 0.25} and d["conexion"]["puerto"] == "/dev/ttyUSB0"


def test_buscar_puerto_auto(monkeypatch):
    from types import SimpleNamespace
    from serial.tools import list_ports
    from boya_app.sistema import buscar_puerto
    monkeypatch.setattr(list_ports, "comports", lambda: [SimpleNamespace(device=d) for d in
                                                         ("/dev/ttyS0", "/dev/ttyUSB1", "/dev/ttyUSB3")])
    assert buscar_puerto() == "/dev/ttyUSB1"
    monkeypatch.setattr(list_ports, "comports", lambda: [SimpleNamespace(device="/dev/ttyS0")])
    assert buscar_puerto() is None


def test_configurar_thingspeak_guarda_en_config(tmp_path):
    import shutil
    import tomllib
    ruta = tmp_path / "config.toml"
    shutil.copy(config.RAIZ_APP / "config.ejemplo.toml", ruta)
    cfg = config.cargar(ruta)
    cfg.carpeta_datos = tmp_path
    sis = Sistema(cfg)
    with pytest.raises(ValueError, match="falta la clave"):
        sis.configurar_thingspeak("", True)
    with pytest.raises(ValueError, match="número"):
        sis.configurar_thingspeak("ABC", True, "canal-1")
    with pytest.raises(ValueError, match="letras y números"):
        sis.configurar_thingspeak("ABC-123", True)
    sis.configurar_thingspeak(" ABC 1 23 ", True, "987654")
    ts = tomllib.loads(ruta.read_text(encoding="utf-8"))["thingspeak"]
    assert ts["activo"] is True and ts["clave_escritura"] == "ABC123" and ts["canal"] == "987654"
    assert sis.nube.activo and sis.nube.enlace_canal.endswith("/987654")
