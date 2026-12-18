"""El protocolo de líneas de Python debe coincidir con comun/protocolo/protocolo.h."""

import pytest
import re
from pathlib import Path

from boya_app import protocolo as p

H = (Path(__file__).resolve().parents[2] / "comun" / "protocolo" / "protocolo.h").read_text(encoding="utf-8")


def _valor_c(nombre: str) -> int:
    m = re.search(rf"{nombre}\s*=\s*(\d+)(?:\s*<<\s*(\d+))?", H)
    assert m, f"{nombre} no está en protocolo.h"
    return int(m.group(1)) << int(m.group(2) or 0)


def test_version_y_codigos_coinciden_con_el_firmware():
    assert int(re.search(r"#define PROTOCOLO_VERSION (\d+)", H).group(1)) == p.PROTOCOLO_VERSION
    for c in p.Codigo:
        assert _valor_c(f"CMD_{c.name}") == c.value
    nombres = {"IMU_OK": "EST_IMU_OK", "SD_OK": "EST_SD_OK", "RELOJ_OK": "EST_RELOJ_OK",
               "GNSS_FIX": "EST_GNSS_FIX", "RAFAGA": "EST_RAFAGA", "WIFI_ACTIVO": "EST_WIFI_ACTIVO",
               "CMD_RECHAZO": "EST_CMD_RECHAZO", "MAG_OK": "EST_MAG_OK"}
    for b in p.Bandera:
        assert _valor_c(nombres[b.name]) == b.value


def test_interpretar_lineas():
    m = p.interpretar("M,7,1500,10,-20,16384,1,2,3,100,-50,300\n")
    assert isinstance(m, p.Muestra) and m.seq == 7 and m.acc == (10, -20, 16384) and m.mag[2] == 300
    e = p.interpretar("E,8,1796965595,3900,23,20,4,12")
    assert isinstance(e, p.Estado) and e.banderas & p.Bandera.RAFAGA and e.ultimo_cmd == 12
    assert isinstance(p.interpretar("L,100,2,40"), p.Enlace)
    assert p.interpretar("I,hola").texto == "hola"
    assert p.interpretar("basura") is None
    assert p.interpretar("M,1,2,3") is None


def test_formato_de_comandos():
    assert p.linea_comando(5, p.Codigo.INICIAR_RAFAGA, 600) == "C,5,1,600\n"
    assert p.linea_nivel(2) == "N,2\n"


def test_ajustes_de_la_estacion():
    k = p.interpretar("K,0,45,90,135,1000,0,2500,5000,200")
    assert isinstance(k, p.AjustesEstacion)
    assert k.angulos == (0, 45, 90, 135) and k.tonos == (1000, 0, 2500)
    assert (k.cada_ms, k.pitido_ms) == (5000, 200)
    assert p.interpretar("K,1,2,3") is None
    assert p.linea_angulos([10, 50, 100, 170]) == "A,10,50,100,170\n"
    assert p.linea_posicion_servo(90) == "P,90\n" and p.linea_posicion_servo(-1) == "P,-1\n"
    assert p.linea_buzzer([2000, 0, 3000], 4000, 300) == "B,2000,0,3000,4000,300\n"
    assert p.linea_tono_prueba(2700, 500) == "T,2700,500\n"
    import pytest
    for malo in (lambda: p.linea_angulos([0, 45, 90, 200]), lambda: p.linea_angulos([0, 45]),
                 lambda: p.linea_buzzer([20, 0, 0], 5000, 200),        # tono bajo el mínimo
                 lambda: p.linea_buzzer([1000, 0, 0], 300, 300),       # pitido no menor que el intervalo
                 lambda: p.linea_tono_prueba(20000, 100)):
        with pytest.raises(ValueError):
            malo()


def test_limites_iguales_al_firmware():
    cfg = (Path(__file__).resolve().parents[2] / "firmware_estacion" / "include" / "config.h").read_text(encoding="utf-8")
    for nombre in ("TONO_MIN_HZ", "TONO_MAX_HZ", "PITIDO_MIN_MS", "PITIDO_MAX_MS", "CADA_MIN_MS", "CADA_MAX_MS",
                   "NIVEL_PRUEBA_MAX_S"):
        assert int(re.search(rf"#define {nombre}\s+(\d+)", cfg).group(1)) == getattr(p, nombre), nombre


def test_linea_prueba_nivel():
    assert p.linea_prueba_nivel(3, 10) == "Q,3,10\n"
    assert p.linea_prueba_nivel(-1, 1) == "Q,-1,1\n"
    for malos in [(4, 10), (2, 0), (2, 61), (-2, 5)]:
        with pytest.raises(ValueError):
            p.linea_prueba_nivel(*malos)
