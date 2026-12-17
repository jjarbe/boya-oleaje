"""ThingSpeak sin red: se reemplaza requests.post."""
import time

from boya_app import nube


class _Resp:
    def __init__(self, codigo, texto):
        self.status_code, self.text = codigo, texto


def _publicar(monkeypatch, respuesta):
    enviados, avisos = [], []
    monkeypatch.setattr(nube.requests, "post", lambda url, data, timeout: (enviados.append(data), respuesta)[1])
    ts = nube.ThingSpeak("CLAVE", intervalo_min_s=20, activo=True, aviso=avisos.append)
    ts.publicar({1: 0.12, 2: 3.4, 3: float("nan"), 4: 1})
    fin = time.monotonic() + 2
    while not avisos and time.monotonic() < fin:
        time.sleep(0.01)
    return ts, enviados, avisos


def test_publica_campos_sin_nan(monkeypatch):
    ts, enviados, avisos = _publicar(monkeypatch, _Resp(200, "17"))
    assert enviados[0] == {"api_key": "CLAVE", "field1": 0.12, "field2": 3.4, "field4": 1}
    assert avisos == ["ThingSpeak: publicado, entrada n.º 17"]
    ts.publicar({1: 0.2})  # antes del intervalo mínimo: no envía, pero avisa
    assert len(enviados) == 1 and "no se publica" in avisos[-1]


def test_rechazo_se_avisa(monkeypatch):
    _, _, avisos = _publicar(monkeypatch, _Resp(200, "0"))
    assert "rechazado" in avisos[0]


def test_inactivo_sin_clave():
    assert not nube.ThingSpeak("", activo=True).activo
