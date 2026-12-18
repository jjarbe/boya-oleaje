"""ThingSpeak sin red: se reemplaza requests.post."""
import time

import pytest

from boya_app import nube


class _Resp:
    def __init__(self, codigo, texto):
        self.status_code, self.text = codigo, texto


def _esperar(condicion, segundos=3):
    fin = time.monotonic() + segundos
    while time.monotonic() < fin:
        if condicion():
            return True
        time.sleep(0.01)
    return False


def _servidor(monkeypatch, respuestas):
    """respuestas: lista de _Resp o excepciones, se usan en orden (la última se repite)."""
    enviados = []

    def post(url, data, timeout):
        enviados.append(dict(data))
        r = respuestas[min(len(enviados), len(respuestas)) - 1]
        if isinstance(r, Exception):
            raise r
        return r

    monkeypatch.setattr(nube.requests, "post", post)
    return enviados


def test_publica_campos_sin_nan_y_con_hora(monkeypatch, tmp_path):
    enviados = _servidor(monkeypatch, [_Resp(200, "17")])
    avisos = []
    ts = nube.ThingSpeak("CLAVE", intervalo_min_s=0, aviso=avisos.append, ruta_pendientes=tmp_path / "cola.json")
    ts.publicar({1: 0.12, 2: 3.4, 3: float("nan"), 4: 1})
    assert _esperar(lambda: avisos)
    e = enviados[0]
    assert {k: e[k] for k in ("api_key", "field1", "field2", "field4")} == {
        "api_key": "CLAVE", "field1": 0.12, "field2": 3.4, "field4": 1}
    assert "field3" not in e
    assert len(e["created_at"]) == len("2026-12-17 12:52:08 -0500")
    assert avisos[0].startswith("ThingSpeak: publicado, entrada n.º 17")
    assert ts.pendientes == [] and ts.conectado is True


def test_sin_internet_queda_en_cola_y_se_sube_despues(monkeypatch, tmp_path):
    import requests
    enviados = _servidor(monkeypatch, [requests.ConnectionError("sin red")])
    avisos = []
    ruta = tmp_path / "cola.json"
    ts = nube.ThingSpeak("CLAVE", intervalo_min_s=0, aviso=avisos.append, ruta_pendientes=ruta)
    ts.publicar({1: 0.1})
    ts.publicar({1: 0.2})
    assert _esperar(lambda: ts.conectado is False)
    assert len(ts.pendientes) == 2 and ruta.exists()
    assert sum("sin internet" in a for a in avisos) == 1  # un aviso por corte
    # la cola sobrevive a reiniciar la app
    assert len(nube.ThingSpeak("CLAVE", activo=False, ruta_pendientes=ruta).pendientes) == 2
    # vuelve internet
    _servidor(monkeypatch, [_Resp(200, "5"), _Resp(200, "6")])
    ts.reintentar()
    assert _esperar(lambda: not ts.pendientes)
    assert ts.conectado is True
    assert len(enviados) >= 2


def test_rechazo_se_reintenta_y_luego_se_descarta(monkeypatch, tmp_path):
    enviados = _servidor(monkeypatch, [_Resp(200, "0")])
    avisos = []
    ts = nube.ThingSpeak("CLAVE", intervalo_min_s=0, aviso=avisos.append, ruta_pendientes=tmp_path / "c.json")
    ts.publicar({1: 0.1})
    assert _esperar(lambda: any("rechazado" in a for a in avisos))
    for _ in range(nube.MAX_RECHAZOS - 1):
        ts.reintentar()
        time.sleep(0.1)
    assert _esperar(lambda: not ts.pendientes)
    assert len(enviados) == nube.MAX_RECHAZOS
    assert any("se descarta" in a for a in avisos)


def test_inactivo_sin_clave():
    assert not nube.ThingSpeak("", activo=True).activo


def test_probar_exige_clave_y_activo(tmp_path):
    with pytest.raises(ValueError, match="falta la clave"):
        nube.ThingSpeak("", ruta_pendientes=tmp_path / "c.json").probar()
    with pytest.raises(ValueError, match="desactivado"):
        nube.ThingSpeak("CLAVE", activo=False, ruta_pendientes=tmp_path / "c.json").probar()
