"""Protocolo de líneas de texto entre el PC y un ESP32 (estación o boya por USB).

Debe coincidir con comun/protocolo/protocolo.h y docs/protocolo.md.

ESP32 -> PC
  M,<seq>,<t_ms>,<ax>,<ay>,<az>,<gx>,<gy>,<gz>,<mx>,<my>,<mz>   muestra cruda
  E,<seq>,<hora_unix>,<vbat_mv>,<banderas>,<fs_hz>,<rafaga>,<ultimo_cmd>
  L,<recibidos>,<perdidos>,<ms_desde_ultimo>                     solo la estación
  I,<texto>                                                      información
PC -> ESP32
  C,<id>,<codigo>,<valor>      comando para la boya
  N,<nivel>                    nivel de alerta 0..3 (solo la estación)
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum, IntFlag

PROTOCOLO_VERSION = 1


class Codigo(IntEnum):
    INICIAR_RAFAGA = 1
    DETENER_RAFAGA = 2
    FIJAR_FS = 3
    WIFI_MANT = 4
    FIJAR_HORA = 5
    PEDIR_ESTADO = 6


class Bandera(IntFlag):
    IMU_OK = 1 << 0
    SD_OK = 1 << 1
    RELOJ_OK = 1 << 2
    GNSS_FIX = 1 << 3
    RAFAGA = 1 << 4
    WIFI_ACTIVO = 1 << 5
    CMD_RECHAZO = 1 << 6
    MAG_OK = 1 << 7


@dataclass
class Muestra:
    seq: int
    t_ms: int
    acc: tuple
    gir: tuple
    mag: tuple


@dataclass
class Estado:
    seq: int
    hora_unix: int
    vbat_mv: int
    banderas: Bandera
    fs_hz: int
    rafaga: int
    ultimo_cmd: int


@dataclass
class Enlace:
    recibidos: int
    perdidos: int
    ms_desde_ultimo: int


@dataclass
class Info:
    texto: str


def interpretar(linea: str):
    """Convierte una línea en Muestra, Estado, Enlace o Info. None si no se reconoce."""
    linea = linea.strip()
    if len(linea) < 2 or linea[1] != ",":
        return None
    tipo, resto = linea[0], linea[2:]
    try:
        if tipo == "I":
            return Info(resto)
        v = [int(x) for x in resto.split(",")]
        if tipo == "M" and len(v) == 11:
            return Muestra(v[0], v[1], tuple(v[2:5]), tuple(v[5:8]), tuple(v[8:11]))
        if tipo == "E" and len(v) == 7:
            return Estado(v[0], v[1], v[2], Bandera(v[3]), v[4], v[5], v[6])
        if tipo == "L" and len(v) == 3:
            return Enlace(*v)
    except ValueError:
        return None
    return None


def linea_comando(id_cmd: int, codigo: Codigo, valor: int = 0) -> str:
    return f"C,{id_cmd},{int(codigo)},{int(valor)}\n"


def linea_nivel(nivel: int) -> str:
    return f"N,{int(nivel)}\n"
