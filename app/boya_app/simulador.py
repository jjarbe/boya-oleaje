"""Simulador de la estación + boya, para programar y probar la app sin hardware.

Se comporta como un puerto serie: readline() y write(). Genera el mismo
protocolo de líneas que el firmware real, con una ola sintética conocida, así
que el resultado esperado se puede comprobar: Hm0 = 0,20 m, Tp = 2 s, θ = 120°.

Autor: Juan José Giraldo Arbeláez
"""

from __future__ import annotations

import threading
import time

import numpy as np
from scipy.spatial.transform import Rotation

from .procesamiento import G, MAG_UT_POR_CUENTA, Escalas
from .protocolo import Bandera, Codigo


class Simulador:
    """Remplazo de serial.Serial con una ola monocromática.

    fs_hz            frecuencia de muestreo
    altura_m         Hm0 esperado
    periodo_s        periodo de la ola
    desde_deg        dirección náutica (desde donde viene)
    rumbo_boya_deg   giro de la boya respecto al norte (no debe cambiar θ)
    perdida          fracción de muestras que se descartan, como en la radio
    velocidad        > 1 acelera el tiempo, para las pruebas"""
    def __init__(self, fs_hz: int = 20, altura_m: float = 0.2, periodo_s: float = 2.0,
                 desde_deg: float = 120.0, rumbo_boya_deg: float = 30.0, perdida: float = 0.0,
                 velocidad: float = 1.0):
        self.fs = fs_hz
        self.amp = altura_m / (2 * np.sqrt(2))  # Hm0 = 2√2·a para una ola monocromática
        self.periodo = periodo_s
        self.desde = desde_deg
        self.rumbo = rumbo_boya_deg
        self.perdida = perdida
        self.velocidad = velocidad  # >1 acelera el tiempo (para pruebas)
        self.esc = Escalas()
        self._rng = np.random.default_rng(1)
        self._salida: list[str] = []
        self._lock = threading.Lock()
        self._seq = 0
        self._rafaga = 0
        self._ultimo_cmd = 0
        self._en_rafaga = False
        self._fin_rafaga = 0.0
        self._t0 = 0.0
        self._n = 0
        self._ultimo_estado = 0.0
        self._ultimo_enlace = 0.0
        self._recibidos = 0
        self._perdidos = 0
        # Ajustes de la estación (mismos valores de fábrica que su config.h)
        self._angulos = [0, 45, 90, 135]
        self._tonos = [1000, 1500, 2500]
        self._cada_ms, self._pitido_ms = 5000, 200
        self._inicio = time.monotonic()
        self._salida.append("I,simulador de estacion y boya\n")

    # ------------------------------------------------ interfaz tipo serial.Serial
    def write(self, datos: bytes) -> int:
        """Recibe lo que la app le envía a la estación."""
        for linea in datos.decode().splitlines():
            self._procesar(linea.strip())
        return len(datos)

    def readline(self) -> bytes:
        """Una línea, o b"" si no hay nada en 0,2 s (como el puerto serie)."""
        fin = time.monotonic() + 0.2
        while time.monotonic() < fin:
            self._generar()
            with self._lock:
                if self._salida:
                    return self._salida.pop(0).encode()
            time.sleep(0.002)
        return b""

    def close(self):
        pass

    # ------------------------------------------------ lógica
    def _ahora(self) -> float:
        """Tiempo simulado en s."""
        return (time.monotonic() - self._inicio) * self.velocidad

    def _emitir_ajustes(self):
        v = [*self._angulos, *self._tonos, self._cada_ms, self._pitido_ms]
        self._emitir("K," + ",".join(map(str, v)) + "\n")

    def _procesar(self, linea: str):
        """Responde como el firmware a cada línea del PC."""
        # Ajustes de la estación: se aceptan sin validar (la app valida antes de enviar)
        if linea == "K":
            return self._emitir_ajustes()
        if linea.startswith(("A,", "B,")):
            v = [int(x) for x in linea[2:].split(",")]
            if linea[0] == "A":
                self._angulos = v
            else:
                self._tonos, self._cada_ms, self._pitido_ms = v[0:3], v[3], v[4]
            return self._emitir_ajustes()
        if not linea.startswith("C,"):
            return  # N, P y T no requieren respuesta
        try:
            _, id_cmd, codigo, valor = linea.split(",")
            id_cmd, codigo, valor = int(id_cmd), int(codigo), int(valor)
        except ValueError:
            return
        if codigo == Codigo.INICIAR_RAFAGA and not self._en_rafaga:
            self._rafaga += 1
            self._en_rafaga = True
            self._t0 = self._ahora()
            self._fin_rafaga = self._t0 + valor
            self._n = 0
        elif codigo == Codigo.DETENER_RAFAGA:
            self._en_rafaga = False
        elif codigo == Codigo.FIJAR_FS and not self._en_rafaga:
            self.fs = valor
        self._ultimo_cmd = id_cmd
        self._emitir_estado()

    def _emitir(self, linea: str):
        with self._lock:
            self._salida.append(linea)

    def _emitir_estado(self):
        b = Bandera.IMU_OK | Bandera.MAG_OK | Bandera.SD_OK | Bandera.RELOJ_OK
        if self._en_rafaga:
            b |= Bandera.RAFAGA
        self._seq += 1
        self._recibidos += 1
        self._emitir(f"E,{self._seq},{int(time.time())},3900,{int(b)},{self.fs},{self._rafaga},{self._ultimo_cmd}\n")

    def _muestra(self, t: float) -> str:
        """Línea M en el instante t: ola -> marco de la boya -> cuentas crudas."""
        w = 2 * np.pi / self.periodo
        hacia = np.deg2rad((self.desde + 180) % 360)
        zeta, xi = self.amp * np.cos(w * t), self.amp * np.sin(w * t)
        a_enu = -w ** 2 * np.array([xi * np.sin(hacia), xi * np.cos(hacia), zeta])
        a_enu += self._rng.normal(0, 0.005, 3)
        cuerpo = Rotation.from_euler("z", self.rumbo, degrees=True)
        acc = cuerpo.apply(a_enu + [0, 0, G])
        inc = np.deg2rad(30)
        mag_c = cuerpo.apply(np.array([0, np.cos(inc), -np.sin(inc)]) * 40.0)
        mag_ak = np.array([mag_c[1], mag_c[0], -mag_c[2]]) / MAG_UT_POR_CUENTA
        ac = np.round(acc / self.esc.acc).astype(int)
        gc = np.round(self._rng.normal(0, 2, 3)).astype(int)
        mc = np.round(mag_ak).astype(int)
        self._seq += 1
        return (f"M,{self._seq},{int(t * 1000)},{ac[0]},{ac[1]},{ac[2]},{gc[0]},{gc[1]},{gc[2]},"
                f"{mc[0]},{mc[1]},{mc[2]}\n")

    def _generar(self):
        """Emite todo lo que el hardware habría enviado hasta este momento."""
        ahora = self._ahora()
        if self._en_rafaga:
            if ahora >= self._fin_rafaga:
                self._en_rafaga = False
                self._emitir_estado()
            else:
                while self._t0 + self._n / self.fs <= ahora:
                    t = self._n / self.fs
                    self._n += 1
                    linea = self._muestra(t)
                    if self._rng.random() < self.perdida:
                        self._perdidos += 1
                        continue
                    self._recibidos += 1
                    self._emitir(linea)
        elif ahora - self._ultimo_estado >= 2.0:
            self._ultimo_estado = ahora
            self._emitir_estado()
        if ahora - self._ultimo_enlace >= 1.0:
            self._ultimo_enlace = ahora
            self._emitir(f"L,{self._recibidos},{self._perdidos},0\n")
