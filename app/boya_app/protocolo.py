"""Protocolo de líneas de texto entre el PC y un ESP32 (estación o boya por USB).

Debe coincidir con comun/protocolo/protocolo.h y docs/protocolo.md. Las funciones
linea_* validan los límites antes de enviar, igual que hace la estación al recibir.

ESP32 -> PC
  M,<seq>,<t_ms>,<ax>,<ay>,<az>,<gx>,<gy>,<gz>,<mx>,<my>,<mz>   muestra cruda
  E,<seq>,<hora_unix>,<vbat_mv>,<banderas>,<fs_hz>,<rafaga>,<ultimo_cmd>
  L,<recibidos>,<perdidos>,<ms_desde_ultimo>                     solo la estación
  I,<texto>                                                      información
  K,<a0>,<a1>,<a2>,<a3>,<t1>,<t2>,<t3>,<cada_ms>,<pitido_ms>     ajustes de la estación
PC -> ESP32
  C,<id>,<codigo>,<valor>      comando para la boya
  N,<nivel>                    nivel de alerta 0..3 (solo la estación)
Solo la estación (la boya las ignora; no pasan por el NRF24):
  K                            pedir los ajustes
  A,<a0>,<a1>,<a2>,<a3>        ángulo del servo por nivel (0..180), se guarda
  P,<angulo>                   posición de prueba para calibrar; -1 la termina
  B,<t1>,<t2>,<t3>,<cada_ms>,<pitido_ms>   tonos (Hz, 0 = silencio) y ritmo, se guarda
  T,<hz>,<ms>                  pitido de prueba
  Q,<nivel>,<s>                nivel de prueba por s segundos (1–60), aunque la boya no transmita; -1 termina

Autor: Juan José Giraldo Arbeláez
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum, IntFlag

PROTOCOLO_VERSION = 1


class Codigo(IntEnum):
    """Códigos de comando para la boya (CodigoComando en protocolo.h)."""
    INICIAR_RAFAGA = 1
    DETENER_RAFAGA = 2
    FIJAR_FS = 3
    WIFI_MANT = 4
    FIJAR_HORA = 5
    PEDIR_ESTADO = 6


class Bandera(IntFlag):
    """Bits del byte de estado de la boya (BanderaEstado en protocolo.h)."""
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
    """Una muestra cruda de la IMU, en cuentas del sensor (línea M)."""
    seq: int
    t_ms: int
    acc: tuple
    gir: tuple
    mag: tuple


@dataclass
class Estado:
    """Estado de la boya (línea E). hora_unix y vbat_mv valen 0 si no hay medición."""
    seq: int
    hora_unix: int
    vbat_mv: int
    banderas: Bandera
    fs_hz: int
    rafaga: int
    ultimo_cmd: int


@dataclass
class Enlace:
    """Calidad del enlace de radio, según la estación (línea L)."""
    recibidos: int
    perdidos: int
    ms_desde_ultimo: int


@dataclass
class Info:
    """Mensaje de diagnóstico para el registro (línea I)."""
    texto: str


@dataclass
class AjustesEstacion:
    """Ajustes del servo y del buzzer guardados en la estación (línea K)."""
    angulos: tuple  # 4 ángulos (°), niveles 0..3
    tonos: tuple    # 3 tonos (Hz), niveles 1..3; 0 = silencio
    cada_ms: int
    pitido_ms: int


# Límites que acepta la estación (firmware_estacion/include/config.h)
TONO_MIN_HZ, TONO_MAX_HZ = 50, 10000
PITIDO_MIN_MS, PITIDO_MAX_MS = 20, 5000
CADA_MIN_MS, CADA_MAX_MS = 300, 600000
NIVEL_PRUEBA_MAX_S = 60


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
        if tipo == "K" and len(v) == 9:
            return AjustesEstacion(tuple(v[0:4]), tuple(v[4:7]), v[7], v[8])
    except ValueError:
        return None
    return None


def linea_comando(id_cmd: int, codigo: Codigo, valor: int = 0) -> str:
    """Comando para la boya. El id (1–255) permite saber cuándo lo confirmó."""
    return f"C,{id_cmd},{int(codigo)},{int(valor)}\n"


def linea_nivel(nivel: int) -> str:
    """Nivel de alerta vigente; se repite cada 2 s para que la estación sepa que el PC sigue vivo."""
    return f"N,{int(nivel)}\n"


def linea_pedir_ajustes() -> str:
    """Pide a la estación sus ajustes guardados."""
    return "K\n"


def linea_angulos(angulos) -> str:
    """Ángulo del servo para los niveles 0 a 3."""
    a = [int(x) for x in angulos]
    if len(a) != 4 or not all(0 <= x <= 180 for x in a):
        raise ValueError("se esperan 4 ángulos de 0 a 180")
    return "A," + ",".join(map(str, a)) + "\n"


def linea_posicion_servo(angulo: int) -> str:
    """Posición de prueba (0..180); -1 termina la calibración."""
    a = int(angulo)
    if not -1 <= a <= 180:
        raise ValueError("ángulo de 0 a 180, o -1")
    return f"P,{a}\n"


def _tono_valido(hz: int) -> bool:
    return hz == 0 or TONO_MIN_HZ <= hz <= TONO_MAX_HZ


def linea_buzzer(tonos, cada_ms: int, pitido_ms: int) -> str:
    """Tonos de los niveles 1 a 3 y ritmo de los pitidos."""
    t = [int(x) for x in tonos]
    cada_ms, pitido_ms = int(cada_ms), int(pitido_ms)
    if len(t) != 3 or not all(_tono_valido(x) for x in t):
        raise ValueError(f"3 tonos: 0 (silencio) o de {TONO_MIN_HZ} a {TONO_MAX_HZ} Hz")
    if not (CADA_MIN_MS <= cada_ms <= CADA_MAX_MS and PITIDO_MIN_MS <= pitido_ms <= PITIDO_MAX_MS
            and pitido_ms < cada_ms):
        raise ValueError("pitido de 20 a 5000 ms, intervalo de 0,3 a 600 s y pitido menor que el intervalo")
    return f"B,{t[0]},{t[1]},{t[2]},{cada_ms},{pitido_ms}\n"


def linea_tono_prueba(hz: int, ms: int) -> str:
    """Un solo pitido, para elegir el tono."""
    hz, ms = int(hz), int(ms)
    if not (TONO_MIN_HZ <= hz <= TONO_MAX_HZ and PITIDO_MIN_MS <= ms <= PITIDO_MAX_MS):
        raise ValueError("tono de prueba fuera de rango")
    return f"T,{hz},{ms}\n"


def linea_prueba_nivel(nivel: int, segundos: int) -> str:
    """Nivel de prueba en la estación; manda sobre la falla segura (sirve sin la boya)."""
    nivel, segundos = int(nivel), int(segundos)
    if not (-1 <= nivel <= 3 and 1 <= segundos <= NIVEL_PRUEBA_MAX_S):
        raise ValueError(f"prueba de nivel fuera de rango (nivel -1 a 3; 1 a {NIVEL_PRUEBA_MAX_S} s)")
    return f"Q,{nivel},{segundos}\n"
