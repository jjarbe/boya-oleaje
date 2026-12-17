"""Publicación en ThingSpeak (monitoreo remoto por internet).

Campos del canal (docs/protocolo.md):
  1 Hm0 (m)  2 Tp (s)  3 θ (°, náutica)  4 nivel de alerta
  5 batería de la boya (V)  6 paquetes perdidos  7 banderas  8 libre
"""

from __future__ import annotations

import logging
import threading
import time
from typing import Callable

import requests

URL = "https://api.thingspeak.com/update"
log = logging.getLogger(__name__)


class ThingSpeak:
    def __init__(self, clave: str, intervalo_min_s: int = 20, activo: bool = True,
                 aviso: Callable[[str], None] | None = None):
        self.clave = clave
        self.aviso = aviso or (lambda texto: None)  # mensajes para el registro de la app
        self.intervalo = intervalo_min_s
        self.activo = activo and bool(clave)
        self._ultimo = 0.0
        self.ultimo_resultado = "sin publicar"

    def publicar(self, campos: dict[int, float]) -> None:
        """Publica en un hilo aparte para no bloquear la interfaz."""
        if not self.activo:
            return
        if time.monotonic() - self._ultimo < self.intervalo:
            self.aviso(f"ThingSpeak: no se publica, faltan {self.intervalo - (time.monotonic() - self._ultimo):.0f} s "
                       "para el intervalo mínimo")
            return
        self._ultimo = time.monotonic()
        datos = {"api_key": self.clave}
        datos.update({f"field{k}": v for k, v in campos.items() if v == v})  # sin NaN
        threading.Thread(target=self._enviar, args=(datos,), daemon=True).start()

    def _enviar(self, datos: dict) -> None:
        try:
            r = requests.post(URL, data=datos, timeout=10)
            # ThingSpeak responde con el número de entrada, o "0" si rechazó la escritura
            texto = r.text.strip()
            if r.status_code == 200 and texto not in ("", "0"):
                self.ultimo_resultado = f"publicado, entrada n.º {texto}"
            else:
                self.ultimo_resultado = (f"rechazado (HTTP {r.status_code}, respuesta «{texto}»): "
                                         "revisar la clave de escritura y el intervalo mínimo")
        except requests.RequestException as e:
            self.ultimo_resultado = f"sin conexión: {e}"
        log.info("ThingSpeak %s", self.ultimo_resultado)
        self.aviso(f"ThingSpeak: {self.ultimo_resultado}")
