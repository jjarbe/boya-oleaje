"""Núcleo de la app: enlace serie, ráfagas, procesamiento, alerta y nube.

Independiente de la interfaz: la UI (ui.py) solo lee su estado (Sistema.est) y
llama métodos. Así la lógica se prueba sin navegador y sin hardware.

Hilos:
  _bucle_lectura   lee el puerto serie línea a línea y se reconecta si se desconecta
  _bucle_nivel     envía el nivel de alerta a la estación cada 2 s
  _procesar        uno por ráfaga, para no detener la lectura mientras calcula

Camino de una ráfaga:
  iniciar_rafaga() -> muestras al buffer -> _cerrar_rafaga() guarda el CSV
  -> _procesar() calcula, fija el nivel, anota el resultado y lo publica

Autor: Juan José Giraldo Arbeláez
"""

from __future__ import annotations

import collections
import logging
import math
import threading
import time
from dataclasses import dataclass, field

import numpy as np

from . import protocolo as p
from .config import Config, guardar_umbrales, guardar_valores
from .nube import ThingSpeak
from .procesamiento import ResultadoOleaje, procesar_rafaga, sesgo_giro_en_reposo, texto_direccion
from .registro import a_rejilla_uniforme, anotar_resultado, guardar_calibracion, guardar_rafaga, leer_rafaga

log = logging.getLogger(__name__)

UMBRAL_MAX_M = 5.0    # límite de cordura para H1 y H2
MAX_FALTANTES = 0.10  # más de 10 % de muestras perdidas: resultado no confiable


def buscar_puerto() -> str | None:
    """Primer puerto serie USB disponible (puerto = "auto"). Linux renombra la estación
    (ttyUSB0 -> ttyUSB1) al desconectarla y volverla a conectar; con auto la app la sigue."""
    from serial.tools import list_ports
    candidatos = sorted(p.device for p in list_ports.comports()
                        if p.device.startswith(("/dev/ttyUSB", "/dev/ttyACM", "COM")))
    return candidatos[0] if candidatos else None


def nivel_alerta(hm0: float, h1: float, h2: float) -> int:
    """0 sin datos o sin umbrales, 1 verde, 2 amarillo, 3 rojo."""
    if hm0 is None or math.isnan(hm0) or math.isnan(h1) or math.isnan(h2):
        return 0
    if hm0 < h1:
        return 1
    if hm0 < h2:
        return 2
    return 3


@dataclass
class Resultado:
    """Una ráfaga procesada. No es confiable si se perdió más de MAX_FALTANTES."""
    rafaga: int
    hora: str
    oleaje: ResultadoOleaje
    faltantes: float
    confiable: bool
    archivo: str
    nivel: int


@dataclass
class EstadoSistema:
    """Todo lo que la interfaz necesita mostrar."""
    conectado: bool = False
    error_conexion: str = ""
    ultimo_estado: p.Estado | None = None
    enlace: p.Enlace | None = None
    mensajes: collections.deque = field(default_factory=lambda: collections.deque(maxlen=200))  # (n, texto)
    total_mensajes: int = 0
    vivo: collections.deque = field(default_factory=lambda: collections.deque(maxlen=600))  # (t, az, |a|)
    en_rafaga: bool = False
    muestras_rafaga: int = 0
    resultados: list = field(default_factory=list)
    procesando: bool = False
    nivel: int = 0
    nivel_prueba: int | None = None
    prueba_hasta: float = 0.0
    ajustes_estacion: p.AjustesEstacion | None = None  # lo que reporta la estación (K)


class Sistema:
    """Une la conexión serie, el procesamiento, la alerta y la nube."""
    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.est = EstadoSistema()
        self.nube = ThingSpeak(cfg.ts_clave, cfg.ts_intervalo_s, cfg.ts_activo, aviso=self._msg,
                               ruta_pendientes=cfg.carpeta_datos / "thingspeak_pendientes.json", canal=cfg.ts_canal)
        self._puerto = None
        self._lock = threading.Lock()
        self._id_cmd = 0
        self._buffer: list[list[int]] = []  # muestras crudas de la ráfaga en curso
        self._numero_rafaga = 0
        self._ultima_muestra = 0.0
        self._parar = threading.Event()
        self._ultima_rafaga: tuple[int, np.ndarray] | None = None  # (número, datos en rejilla) para calibrar

    # ------------------------------------------------ conexión
    def iniciar(self) -> None:
        """Arranca los hilos de lectura y de nivel de alerta."""
        threading.Thread(target=self._bucle_lectura, daemon=True).start()
        threading.Thread(target=self._bucle_nivel, daemon=True).start()

    def detener(self) -> None:
        """Pide a los hilos que terminen."""
        self._parar.set()

    def _abrir(self):
        """Abre el puerto serie, o el simulador, que tiene la misma interfaz."""
        if self.cfg.simulado:
            from .simulador import Simulador
            return Simulador(fs_hz=self.cfg.fs_hz)
        import serial
        nombre = self.cfg.puerto
        if nombre == "auto":
            nombre = buscar_puerto()
            if nombre is None:
                raise OSError("no hay ninguna estación conectada (puerto auto: /dev/ttyUSB*, /dev/ttyACM*, COM*)")
        # DTR y RTS van al reinicio (EN) y al arranque (GPIO0) del ESP32. Se dejan
        # en reposo para que la placa quede corriendo su programa. Al abrir, Linux
        # igual da un pulso y el ESP32 se reinicia (~1 s): es normal y no afecta,
        # porque las ráfagas se piden después de conectar (HW-395 con CP2102, 2026-12-14).
        puerto = serial.Serial()
        puerto.port = nombre
        puerto.baudrate = self.cfg.baudios
        puerto.timeout = 0.2
        puerto.dtr = False
        puerto.rts = False
        puerto.open()
        return puerto

    def _nombre_puerto(self) -> str:
        return getattr(self._puerto, "port", None) or self.cfg.puerto

    def _bucle_lectura(self) -> None:
        """Lee mientras haya conexión; si se cae, reintenta cada 2 s."""
        while not self._parar.is_set():
            try:
                self._puerto = self._abrir()
                self.est.conectado, self.est.error_conexion = True, ""
                self._msg(f"Conectado a {'simulador' if self.cfg.simulado else self._nombre_puerto()}")
                while not self._parar.is_set():
                    linea = self._puerto.readline()
                    if linea:
                        self._atender(p.interpretar(linea.decode(errors="replace")))
                    self._revisar_fin_rafaga()
            except Exception as e:  # puerto ausente, desconectado, permisos
                self.est.conectado, self.est.error_conexion = False, str(e)
                log.warning("Conexión: %s", e)
                time.sleep(2)

    def _escribir(self, texto: str) -> bool:
        """Envía una línea por el puerto serie. False si no hay conexión."""
        try:
            if self._puerto is None:
                return False
            self._puerto.write(texto.encode())
            return True
        except Exception as e:
            self.est.error_conexion = str(e)
            return False

    def _msg(self, texto: str) -> None:
        """Agrega un mensaje con hora al registro de la interfaz."""
        self.est.total_mensajes += 1
        self.est.mensajes.append((self.est.total_mensajes, f"{time.strftime('%H:%M:%S')} {texto}"))
        log.info(texto)

    # ------------------------------------------------ mensajes entrantes
    def _atender(self, m) -> None:
        """Actualiza el estado con un mensaje ya interpretado."""
        if isinstance(m, p.Muestra):
            ax, ay, az = m.acc
            esc = self.cfg.escalas.acc
            self.est.vivo.append((m.t_ms / 1000.0, az * esc, math.sqrt(ax * ax + ay * ay + az * az) * esc))
            if self.est.en_rafaga:
                with self._lock:
                    self._buffer.append([m.t_ms, *m.acc, *m.gir, *m.mag])
                self.est.muestras_rafaga = len(self._buffer)
                self._ultima_muestra = time.monotonic()
        elif isinstance(m, p.Estado):
            self.est.ultimo_estado = m
            self._numero_rafaga = m.rafaga
            if m.fs_hz > 0:
                # La boya manda: guarda fs en su memoria y la reporta en cada estado.
                self.cfg.fs_hz = m.fs_hz
            if self.est.en_rafaga and not (m.banderas & p.Bandera.RAFAGA) and self._buffer:
                self._cerrar_rafaga()
        elif isinstance(m, p.Enlace):
            self.est.enlace = m
        elif isinstance(m, p.AjustesEstacion):
            self.est.ajustes_estacion = m
        elif isinstance(m, p.Info):
            self._msg(m.texto)

    def _revisar_fin_rafaga(self) -> None:
        # Respaldo por si el paquete de estado final se pierde
        if not self.est.en_rafaga:
            return
        quieto = time.monotonic() - self._ultima_muestra
        if self._buffer and quieto > 10:
            self._cerrar_rafaga()
        elif not self._buffer and quieto > 30:
            self.est.en_rafaga = False
            self._msg("La ráfaga no empezó: no llegaron muestras en 30 s (¿la boya recibió el comando?)")

    # ------------------------------------------------ comandos
    def comando(self, codigo: p.Codigo, valor: int = 0) -> int:
        """Envía un comando a la boya y devuelve su id (1–255, cíclico)."""
        self._id_cmd = self._id_cmd % 255 + 1
        self._escribir(p.linea_comando(self._id_cmd, codigo, valor))
        self._msg(f"Comando {self._id_cmd}: {codigo.name} {valor}")
        return self._id_cmd

    def iniciar_rafaga(self, segundos: int) -> None:
        """Vacía el buffer y pide a la boya una ráfaga de esa duración."""
        with self._lock:
            self._buffer = []
        self.est.muestras_rafaga = 0
        self.est.en_rafaga = True
        self._ultima_muestra = time.monotonic()
        self.comando(p.Codigo.INICIAR_RAFAGA, segundos)

    def detener_rafaga(self) -> None:
        self.comando(p.Codigo.DETENER_RAFAGA)

    def sincronizar_hora(self) -> None:
        """Envía la hora del PC al reloj de la boya (requiere el DS1302)."""
        self.comando(p.Codigo.FIJAR_HORA, int(time.time()))

    def fijar_fs(self, fs: int) -> None:
        """Cambia la frecuencia de muestreo de la boya (5–50 Hz, sin ráfaga en curso)."""
        self.cfg.fs_hz = fs
        self.comando(p.Codigo.FIJAR_FS, fs)

    def wifi_mantenimiento(self, minutos: int) -> None:
        """Enciende el WiFi de la boya por esos minutos; 0 lo apaga."""
        self.comando(p.Codigo.WIFI_MANT, minutos)

    def fijar_umbrales(self, h1: float, h2: float) -> int:
        """Cambia H1 y H2 (m, sobre Hm0), los guarda en config.toml y recalcula el nivel
        con la última ráfaga confiable, así el banderín cambia de una vez.
        Ambos NaN = sin umbrales (nivel 0). ValueError si no cumplen 0 < H1 < H2 ≤ 5 m."""
        h1, h2 = float(h1), float(h2)
        if not (math.isnan(h1) and math.isnan(h2)):
            if not (0 < h1 < h2 <= UMBRAL_MAX_M):
                raise ValueError(f"debe cumplirse 0 < H1 < H2 ≤ {UMBRAL_MAX_M:g} m (H1 = {h1:g}, H2 = {h2:g})")
        self.cfg.h1, self.cfg.h2 = h1, h2
        guardado = ""
        if self.cfg.ruta is not None and self.cfg.ruta.name == "config.toml":
            guardar_umbrales(self.cfg.ruta, h1, h2)
            guardado = " y guardados en config.toml"
        ultimo = next((x for x in self.est.resultados if x.confiable), None)
        nivel = nivel_alerta(ultimo.oleaje.hm0, h1, h2) if ultimo else 0
        if ultimo:
            ultimo.nivel = nivel
        self.est.nivel = nivel
        self._msg(f"Umbrales H1 = {h1:g} m, H2 = {h2:g} m aplicados{guardado}; nivel {nivel}"
                  + (f" con la ráfaga {ultimo.rafaga} (Hm0 = {ultimo.oleaje.hm0:.3f} m)" if ultimo else ""))
        return nivel

    def configurar_thingspeak(self, clave: str, activo: bool, canal: str = "") -> None:
        """Clave de escritura, activo y Channel ID; se guardan en config.toml ([thingspeak])."""
        # Al copiar la clave suelen colarse espacios (2026-12-17: dio HTTP 400). Se quitan todos.
        clave, canal = "".join((clave or "").split()), "".join(str(canal or "").split())
        if clave and not clave.isalnum():
            raise ValueError("la Write API Key solo lleva letras y números")
        if activo and not clave:
            raise ValueError("para activar ThingSpeak falta la clave de escritura (Write API Key)")
        if canal and not canal.isdigit():
            raise ValueError("el Channel ID es un número")
        self.cfg.ts_clave, self.cfg.ts_activo, self.cfg.ts_canal = clave, bool(activo), canal
        self.nube.configurar(clave, activo, canal)
        guardado = ""
        if self.cfg.ruta is not None and self.cfg.ruta.name == "config.toml":
            guardar_valores(self.cfg.ruta, "thingspeak", {"activo": bool(activo), "clave_escritura": clave,
                                                          "canal": canal})
            guardado = " (guardado en config.toml)"
        self._msg(f"ThingSpeak {'activado' if self.nube.activo else 'desactivado'}{guardado}")

    def probar_nivel(self, nivel: int, segundos: float = 10) -> None:
        """Nivel de prueba: la estación lo aplica aunque la boya no transmita (línea Q).
        Con la boya conectada directo (sin estación) se usa la línea N como antes."""
        segundos = int(min(max(segundos, 1), p.NIVEL_PRUEBA_MAX_S))
        self.est.nivel_prueba = nivel
        self.est.prueba_hasta = time.monotonic() + segundos
        self._escribir(p.linea_prueba_nivel(nivel, segundos))

    # ------------------------------------------------ ajustes de la estación (servo y buzzer)
    # Se guardan en la estación (NVS); la app muestra lo que ella reporta en la línea K.
    def mover_servo(self, angulo: int) -> None:
        """Posición de prueba para calibrar; vuelve al nivel a los 30 s o con -1."""
        self._escribir(p.linea_posicion_servo(angulo))

    def fijar_angulos(self, angulos) -> None:
        """Guarda en la estación el ángulo del servo para cada nivel (4 valores)."""
        self._escribir(p.linea_angulos(angulos))
        self._msg(f"Ángulos del servo enviados: {', '.join(str(int(a)) for a in angulos)}°")

    def fijar_buzzer(self, tonos, cada_ms: int, pitido_ms: int) -> None:
        """Guarda en la estación los tonos de los niveles 1 a 3 y el ritmo."""
        self._escribir(p.linea_buzzer(tonos, cada_ms, pitido_ms))
        self._msg(f"Buzzer enviado: tonos {', '.join(str(int(t)) for t in tonos)} Hz, "
                  f"pitido {int(pitido_ms)} ms cada {int(cada_ms) / 1000:g} s")

    def probar_tono(self, hz: int, ms: int = 500) -> None:
        """Hace sonar el buzzer una vez."""
        self._escribir(p.linea_tono_prueba(hz, ms))

    # ------------------------------------------------ nivel de alerta hacia la estación
    def _bucle_nivel(self) -> None:
        """Repite el nivel cada 2 s: si deja de llegar, la estación pasa a "sin datos"."""
        while not self._parar.is_set():
            if self.est.conectado and self.est.ajustes_estacion is None:
                # La estación los reporta al arrancar; si no llegaron, se piden.
                # La boya conectada directo ignora la línea.
                self._escribir(p.linea_pedir_ajustes())
            n = self.est.nivel
            if self.est.nivel_prueba is not None:
                if time.monotonic() < self.est.prueba_hasta:
                    n = self.est.nivel_prueba
                else:
                    self.est.nivel_prueba = None
            self._escribir(p.linea_nivel(n))
            time.sleep(2)

    # ------------------------------------------------ procesamiento
    def _cerrar_rafaga(self) -> None:
        """Guarda la ráfaga en CSV y la procesa en otro hilo."""
        self.est.en_rafaga = False
        with self._lock:
            datos = np.array(self._buffer, dtype=float)
            self._buffer = []
        numero = self._numero_rafaga
        ruta = guardar_rafaga(self.cfg.carpeta_datos, numero, self.cfg.fs_hz, datos)
        self._msg(f"Ráfaga {numero}: {len(datos)} muestras guardadas en {ruta.name}")
        threading.Thread(target=self._procesar, args=(datos, numero, ruta.name), daemon=True).start()

    def calibrar_sesgo_giro(self) -> np.ndarray:
        """Toma la última ráfaga procesada (boya QUIETA) como reposo y guarda el sesgo
        del giróscopo en calibracion.json. Se aplica desde la ráfaga siguiente.
        ValueError si no hay ráfaga o si la boya se movió."""
        if self._ultima_rafaga is None:
            raise ValueError("todavía no hay una ráfaga procesada en esta sesión")
        numero, x = self._ultima_rafaga
        sesgo, desv = sesgo_giro_en_reposo(x[:, 3:6], self.cfg.escalas)
        guardar_calibracion(self.cfg.ruta_calibracion, {
            "sesgo_gir": [round(float(v), 7) for v in sesgo],
            "sesgo_gir_origen": f"ráfaga {numero} en reposo, {time.strftime('%Y-%m-%d %H:%M')}, "
                                f"desviación {np.round(desv, 3).tolist()} °/s"})
        dps = np.degrees(sesgo)
        self._msg(f"Sesgo del giro guardado (ráfaga {numero}): {dps[0]:.3f}, {dps[1]:.3f}, {dps[2]:.3f} °/s")
        return sesgo

    def procesar_archivo(self, ruta) -> None:
        """Procesa un CSV descargado de la microSD (o guardado por el PC)."""
        meta, datos = leer_rafaga(ruta)
        numero = int(meta.get("rafaga", 0))
        threading.Thread(target=self._procesar, args=(datos, numero, str(ruta)), daemon=True).start()

    def _procesar(self, datos: np.ndarray, numero: int, archivo: str) -> None:
        """Calcula los parámetros de una ráfaga y reparte el resultado (nivel, CSV, nube)."""
        self.est.procesando = True
        try:
            fs = float(self.cfg.fs_hz)
            if len(datos) < fs * 60:
                self._msg(f"Ráfaga {numero}: menos de 60 s de datos, no se procesa")
                return
            x, faltantes = a_rejilla_uniforme(datos, fs)
            self._ultima_rafaga = (numero, x)
            r = procesar_rafaga(x[:, 0:3], x[:, 3:6], x[:, 6:9], fs, self.cfg.f1, self.cfg.f2,
                                self.cfg.escalas, self.cfg.calibracion())
            confiable = faltantes <= MAX_FALTANTES
            nivel = nivel_alerta(r.hm0, self.cfg.h1, self.cfg.h2) if confiable else 0
            res = Resultado(numero, time.strftime("%Y-%m-%d %H:%M:%S"), r, faltantes, confiable, archivo, nivel)
            self.est.resultados.insert(0, res)
            self.est.nivel = nivel
            anotar_resultado(self.cfg.carpeta_datos, {
                "hora": res.hora, "rafaga": numero, "hm0_m": round(r.hm0, 4), "tp_s": round(r.tp, 3),
                "direccion_deg": round(r.direccion, 1), "rumbo": texto_direccion(r.direccion).split(" ")[-1],
                "n_olas": r.n_olas, "h_media_m": round(r.h_media, 4), "h_tercio_m": round(r.h_tercio, 4),
                "h_max_m": round(r.h_max, 4), "t_media_s": round(r.t_media, 3), "faltantes": round(faltantes, 4),
                "confiable": confiable, "nivel": nivel, "archivo": archivo})
            e = self.est.ultimo_estado
            self.nube.publicar({1: r.hm0, 2: r.tp, 3: r.direccion, 4: nivel,
                                5: (e.vbat_mv / 1000.0) if e else math.nan,
                                6: self.est.enlace.perdidos if self.est.enlace else math.nan,
                                7: int(e.banderas) if e else math.nan})
            self._msg(f"Ráfaga {numero}: Hm0={r.hm0:.3f} m, Tp={r.tp:.2f} s, θ={texto_direccion(r.direccion)}; "
                      f"{r.n_olas} olas, H media={r.h_media:.3f} m, H1/3={r.h_tercio:.3f} m, T media={r.t_media:.2f} s"
                      + ("" if confiable else f" (NO confiable: {faltantes:.0%} perdido)"))
        except Exception as e:
            log.exception("Procesamiento")
            self._msg(f"Ráfaga {numero}: error al procesar: {e}")
        finally:
            self.est.procesando = False
