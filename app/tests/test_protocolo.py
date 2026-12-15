"""El protocolo de líneas de Python debe coincidir con comun/protocolo/protocolo.h."""

import re
from pathlib import Path

from boya_app import protocolo as p

H = (Path(__file__).resolve().parents[2] / "comun" / "protocolo" / "protocolo.h").read_text()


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
