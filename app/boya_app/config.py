"""Configuración de la app.

Lee config.toml (no se sube al repositorio porque lleva la clave de ThingSpeak) o,
si no existe, config.ejemplo.toml. Los umbrales y ThingSpeak también se cambian
desde la interfaz: guardar_valores() reescribe solo esas claves del archivo.

Autor: Juan José Giraldo Arbeláez
"""

from __future__ import annotations

import json
import math
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .procesamiento import Calibracion, Escalas

RAIZ_APP = Path(__file__).resolve().parent.parent


@dataclass
class Config:
    """Valores de la app. Los que no estén en el archivo conservan estos valores."""
    # conexión
    puerto: str = "/dev/ttyUSB0"  # o "auto": primer puerto serie USB disponible
    baudios: int = 115200
    simulado: bool = False
    # muestreo
    fs_hz: int = 20       # Hz; la app toma después la que reporta la boya
    rafaga_s: int = 600   # s
    # procesamiento
    f1: float = 0.2       # Hz, por encima del ruido de baja frecuencia de la IMU
    f2: float = 2.0       # Hz, por debajo de fs/2
    rango_acc_g: int = 2  # los dos rangos deben ser los del config.h de la boya
    rango_gir_dps: int = 250
    declinacion_deg: float = 0.0  # declinación magnética del sitio, + al este
    archivo_calibracion: str = "calibracion.json"
    # alerta: umbrales sobre Hm0 en m; NaN = sin definir (nivel 0)
    h1: float = math.nan
    h2: float = math.nan
    # ThingSpeak
    ts_activo: bool = False
    ts_clave: str = ""
    ts_intervalo_s: int = 20
    ts_canal: str = ""  # Channel ID, para el enlace de la vista pública
    # interfaz y archivos
    puerto_web: int = 8080
    carpeta_datos: Path = field(default_factory=lambda: RAIZ_APP / "datos")
    ruta: Path | None = None  # archivo del que se cargó

    @property
    def escalas(self) -> Escalas:
        """Factores de cuentas a unidades según los rangos de la IMU."""
        return Escalas(self.rango_acc_g, self.rango_gir_dps)

    @property
    def ruta_calibracion(self) -> Path:
        return RAIZ_APP / self.archivo_calibracion

    def calibracion(self) -> Calibracion:
        """Coeficientes de calibracion.json; los que falten quedan neutros.

        Se lee en cada ráfaga, así una calibración nueva se aplica sin reiniciar."""
        ruta = self.ruta_calibracion
        cal = Calibracion(declinacion_deg=self.declinacion_deg)
        if ruta.exists():
            d = json.loads(ruta.read_text(encoding="utf-8"))
            cal.sesgo_acc = np.array(d.get("sesgo_acc", [0, 0, 0]), float)
            cal.sesgo_gir = np.array(d.get("sesgo_gir", [0, 0, 0]), float)
            cal.hierro_duro = np.array(d.get("hierro_duro", [0, 0, 0]), float)
            cal.hierro_blando = np.array(d.get("hierro_blando", np.eye(3).tolist()), float)
        return cal


def cargar(ruta: Path | None = None) -> Config:
    """Lee el archivo TOML y devuelve la configuración completa."""
    if ruta is None:
        ruta = RAIZ_APP / "config.toml"
        if not ruta.exists():
            ruta = RAIZ_APP / "config.ejemplo.toml"
    d = tomllib.loads(Path(ruta).read_text(encoding="utf-8"))
    c = Config()
    c.ruta = Path(ruta)
    con, mue, pro, ale, ts, web = (d.get(k, {}) for k in
                                   ("conexion", "muestreo", "procesamiento", "alerta", "thingspeak", "web"))
    c.puerto = con.get("puerto", c.puerto)
    c.baudios = con.get("baudios", c.baudios)
    c.simulado = con.get("simulado", c.simulado)
    c.fs_hz = mue.get("fs_hz", c.fs_hz)
    c.rafaga_s = mue.get("rafaga_s", c.rafaga_s)
    c.f1 = pro.get("f1", c.f1)
    c.f2 = pro.get("f2", c.f2)
    c.rango_acc_g = pro.get("rango_acc_g", c.rango_acc_g)
    c.rango_gir_dps = pro.get("rango_gir_dps", c.rango_gir_dps)
    c.declinacion_deg = pro.get("declinacion_deg", c.declinacion_deg)
    c.archivo_calibracion = pro.get("archivo_calibracion", c.archivo_calibracion)
    c.h1 = ale.get("h1", c.h1)
    c.h2 = ale.get("h2", c.h2)
    c.ts_activo = ts.get("activo", c.ts_activo)
    c.ts_clave = ts.get("clave_escritura", c.ts_clave)
    c.ts_intervalo_s = ts.get("intervalo_min_s", c.ts_intervalo_s)
    c.ts_canal = str(ts.get("canal", c.ts_canal))
    c.puerto_web = web.get("puerto", c.puerto_web)
    return c


def _toml(x) -> str:
    """Un valor de Python escrito en formato TOML."""
    if isinstance(x, bool):
        return "true" if x else "false"
    if isinstance(x, (int, float)):
        return "nan" if isinstance(x, float) and math.isnan(x) else f"{x:g}"
    return json.dumps(str(x), ensure_ascii=False)  # cadena TOML básica (comillas y escapes como JSON)


def guardar_valores(ruta: Path, seccion: str, valores: dict) -> None:
    """Reescribe solo las claves dadas de [seccion] en config.toml y conserva el resto
    (comentarios y otras claves). Las que faltan se agregan a la sección (o se crea)."""
    lineas = Path(ruta).read_text(encoding="utf-8").splitlines()
    actual, fin, hechas = None, None, set()
    for i, linea in enumerate(lineas):
        m = re.match(r"\s*\[([^\]]+)\]", linea)
        if m:
            actual = m.group(1).strip()
            if actual == seccion:
                fin = i + 1
            continue
        if actual == seccion:
            fin = i + 1 if linea.strip() else fin
            m = re.match(r'(\s*)([A-Za-z_][A-Za-z0-9_]*)(\s*=\s*)("(?:[^"\\]|\\.)*"|[^#]*?)(\s*#.*)?$', linea)
            if m and m.group(2) in valores:
                lineas[i] = f"{m.group(1)}{m.group(2)}{m.group(3)}{_toml(valores[m.group(2)])}{m.group(5) or ''}"
                hechas.add(m.group(2))
    faltan = [f"{k} = {_toml(v)}" for k, v in valores.items() if k not in hechas]
    if faltan:
        if fin is None:
            lineas += ["", f"[{seccion}]"]
            fin = len(lineas)
        lineas[fin:fin] = faltan
    Path(ruta).write_text("\n".join(lineas) + "\n", encoding="utf-8")


def guardar_umbrales(ruta: Path, h1: float, h2: float) -> None:
    """Guarda H1 y H2 en la sección [alerta]."""
    guardar_valores(ruta, "alerta", {"h1": float(h1), "h2": float(h2)})
