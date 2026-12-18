"""Publicación en ThingSpeak (monitoreo remoto por internet).

Campos del canal (docs/protocolo.md):
  1 Hm0 (m)  2 Tp (s)  3 θ (°, náutica)  4 nivel de alerta
  5 batería (V, 0 = sin medición)  6 paquetes perdidos  7 banderas  8 prueba

Cola de envíos: cada resultado entra a una cola guardada en disco con su hora
(created_at). Un hilo la vacía respetando el intervalo mínimo; si no hay internet
(canal de oleaje), reintenta y los sube después con la hora original.
API (mathworks.com/help/thingspeak/writedata.html, leída el 2026-12-17):
  POST /update con api_key, fieldN y created_at opcional (ISO 8601, único por canal);
  responde el número de entrada, o 0 si falla.

Autor: Juan José Giraldo Arbeláez
"""

from __future__ import annotations

import json
import logging
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Callable

import requests

URL = "https://api.thingspeak.com/update"
log = logging.getLogger(__name__)

REINTENTO_S = 60        # espera tras un fallo de conexión o un rechazo
MAX_RECHAZOS = 3        # una entrada rechazada tantas veces se descarta (p. ej. hora repetida)
MAX_PENDIENTES = 1000   # si se llena, se descartan los más viejos


def ahora_iso() -> str:
    """Hora local con zona, formato del ejemplo de ThingSpeak: 2026-12-17 12:52:08 -0500."""
    return datetime.now().astimezone().strftime("%Y-%m-%d %H:%M:%S %z")


class ThingSpeak:
    """Cola persistente de resultados y el hilo que la envía."""
    def __init__(self, clave: str, intervalo_min_s: int = 20, activo: bool = True,
                 aviso: Callable[[str], None] | None = None, ruta_pendientes: Path | None = None,
                 canal: str = ""):
        self.aviso = aviso or (lambda texto: None)  # mensajes para el registro de la app
        self.intervalo = intervalo_min_s
        self.canal = str(canal or "")
        self.ruta = ruta_pendientes
        self._lock = threading.Lock()
        self._hay_trabajo = threading.Event()
        self._ultimo_envio = 0.0
        self._rechazos = 0
        self.ultimo_resultado = "sin publicar"
        self.conectado: bool | None = None  # None = todavía no se intentó
        self.pendientes: list[dict] = self._cargar()
        self.clave, self.activo = "", False
        self.configurar(clave, activo)
        threading.Thread(target=self._bucle, daemon=True).start()

    # ------------------------------------------------ configuración
    def configurar(self, clave: str, activo: bool, canal: str | None = None) -> None:
        """Cambia la clave o el canal sin reiniciar la app; sin clave queda inactivo."""
        self.clave = "".join((clave or "").split())  # sin espacios (copiados por error)
        self.activo = bool(activo) and bool(self.clave)
        if canal is not None:
            self.canal = str(canal).strip()
        if self.activo:
            self._hay_trabajo.set()

    @property
    def enlace_canal(self) -> str:
        """Dirección de la vista pública del canal."""
        return f"https://thingspeak.com/channels/{self.canal}" if self.canal else ""

    # ------------------------------------------------ cola
    def _cargar(self) -> list[dict]:
        """Recupera la cola que quedó de la sesión anterior."""
        if self.ruta and self.ruta.exists():
            try:
                return json.loads(self.ruta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                log.exception("No se pudo leer la cola de ThingSpeak")
        return []

    def _guardar(self) -> None:
        if self.ruta:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            self.ruta.write_text(json.dumps(self.pendientes), encoding="utf-8")

    def publicar(self, campos: dict[int, float]) -> None:
        """Encola un resultado con su hora; el hilo lo envía cuando pueda."""
        if not self.activo:
            return
        entrada = {"created_at": ahora_iso()}
        entrada.update({f"field{k}": v for k, v in campos.items() if v == v})  # sin NaN
        with self._lock:
            self.pendientes.append(entrada)
            del self.pendientes[:-MAX_PENDIENTES]
            self._guardar()
        self._hay_trabajo.set()

    def reintentar(self) -> None:
        """Intenta enviar de inmediato, sin esperar el intervalo."""
        self._ultimo_envio = 0.0
        self._hay_trabajo.set()

    def probar(self) -> None:
        """Encola una entrada de prueba (campo 8) para comprobar clave y conexión."""
        if not self.clave:
            raise ValueError("falta la clave de escritura (Write API Key)")
        if not self.activo:
            raise ValueError("ThingSpeak está desactivado")
        self.publicar({8: 1})

    # ------------------------------------------------ envío
    def _bucle(self) -> None:
        """Envía la cola en orden; ante un fallo espera REINTENTO_S y vuelve a probar."""
        while True:
            self._hay_trabajo.wait(timeout=REINTENTO_S)
            self._hay_trabajo.clear()
            while self.activo and self.pendientes:
                espera = self.intervalo - (time.monotonic() - self._ultimo_envio)
                if espera > 0:
                    time.sleep(min(espera, 1.0))
                    continue
                with self._lock:
                    entrada = dict(self.pendientes[0])
                self._ultimo_envio = time.monotonic()
                resultado = self._enviar(entrada)
                if resultado == "rechazado":
                    self._rechazos += 1
                    if self._rechazos < MAX_RECHAZOS:
                        break  # reintenta en REINTENTO_S o con reintentar()
                    self.aviso(f"ThingSpeak: se descarta el resultado de las {entrada['created_at'][:19]} "
                               f"tras {MAX_RECHAZOS} rechazos")
                elif resultado == "sin internet":
                    break
                self._rechazos = 0
                with self._lock:
                    if self.pendientes and self.pendientes[0].get("created_at") == entrada["created_at"]:
                        self.pendientes.pop(0)
                    self._guardar()

    def _enviar(self, entrada: dict) -> str:
        """Devuelve "publicado", "rechazado" o "sin internet"."""
        datos = {"api_key": self.clave, **entrada}
        resto = len(self.pendientes) - 1
        try:
            r = requests.post(URL, data=datos, timeout=10)
            texto = r.text.strip()
            if r.status_code == 200 and texto not in ("", "0"):
                self.ultimo_resultado = f"publicado, entrada n.º {texto} ({entrada['created_at'][11:19]})"
                self.conectado = True
                ok = True
            else:
                self.ultimo_resultado = (f"rechazado (HTTP {r.status_code}, respuesta «{texto}»): revisar la "
                                         "clave de escritura; se reintenta")
                ok = False
        except requests.RequestException as e:
            if self.conectado is not False:  # avisa una vez por corte, no en cada reintento
                self.aviso(f"ThingSpeak: sin internet; {len(self.pendientes)} resultado(s) en cola, "
                           f"se suben al volver la conexión ({type(e).__name__})")
            self.conectado = False
            self.ultimo_resultado = "sin internet: en cola"
            return "sin internet"
        log.info("ThingSpeak %s", self.ultimo_resultado)
        self.aviso(f"ThingSpeak: {self.ultimo_resultado}" + (f"; quedan {resto} en cola" if ok and resto else ""))
        return "publicado" if ok else "rechazado"
