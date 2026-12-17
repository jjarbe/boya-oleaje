"""Configuración de la app. Lee config.toml (no se sube al repositorio) o, si no
existe, config.ejemplo.toml."""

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
    puerto: str = "/dev/ttyUSB0"
    baudios: int = 115200
    simulado: bool = False
    fs_hz: int = 20
    rafaga_s: int = 600
    f1: float = 0.2
    f2: float = 2.0
    rango_acc_g: int = 2
    rango_gir_dps: int = 250
    declinacion_deg: float = 0.0
    archivo_calibracion: str = "calibracion.json"
    h1: float = math.nan
    h2: float = math.nan
    ts_activo: bool = False
    ts_clave: str = ""
    ts_intervalo_s: int = 20
    puerto_web: int = 8080
    carpeta_datos: Path = field(default_factory=lambda: RAIZ_APP / "datos")
    ruta: Path | None = None  # archivo del que se cargó

    @property
    def escalas(self) -> Escalas:
        return Escalas(self.rango_acc_g, self.rango_gir_dps)

    @property
    def ruta_calibracion(self) -> Path:
        return RAIZ_APP / self.archivo_calibracion

    def calibracion(self) -> Calibracion:
        ruta = self.ruta_calibracion
        cal = Calibracion(declinacion_deg=self.declinacion_deg)
        if ruta.exists():
            d = json.loads(ruta.read_text())
            cal.sesgo_acc = np.array(d.get("sesgo_acc", [0, 0, 0]), float)
            cal.sesgo_gir = np.array(d.get("sesgo_gir", [0, 0, 0]), float)
            cal.hierro_duro = np.array(d.get("hierro_duro", [0, 0, 0]), float)
            cal.hierro_blando = np.array(d.get("hierro_blando", np.eye(3).tolist()), float)
        return cal


def cargar(ruta: Path | None = None) -> Config:
    if ruta is None:
        ruta = RAIZ_APP / "config.toml"
        if not ruta.exists():
            ruta = RAIZ_APP / "config.ejemplo.toml"
    d = tomllib.loads(Path(ruta).read_text())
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
    c.puerto_web = web.get("puerto", c.puerto_web)
    return c


def _toml_float(x: float) -> str:
    return "nan" if math.isnan(x) else f"{x:g}"


def guardar_umbrales(ruta: Path, h1: float, h2: float) -> None:
    """Reescribe solo las líneas h1 y h2 de [alerta] en config.toml; conserva el resto
    (comentarios y claves). Si faltan, las agrega a la sección (o crea la sección)."""
    lineas = Path(ruta).read_text().splitlines()
    seccion, en_alerta, fin_alerta, hechas = None, False, None, set()
    for i, linea in enumerate(lineas):
        m = re.match(r"\s*\[([^\]]+)\]", linea)
        if m:
            seccion = m.group(1).strip()
            if seccion == "alerta":
                fin_alerta = i + 1
            continue
        if seccion == "alerta":
            fin_alerta = i + 1 if linea.strip() else fin_alerta
            m = re.match(r"(\s*)(h1|h2)(\s*=\s*)([^#]*?)(\s*#.*)?$", linea)
            if m:
                valor = _toml_float(h1 if m.group(2) == "h1" else h2)
                lineas[i] = f"{m.group(1)}{m.group(2)}{m.group(3)}{valor}{m.group(5) or ''}"
                hechas.add(m.group(2))
    faltan = [f"{k} = {_toml_float(v)}" for k, v in (("h1", h1), ("h2", h2)) if k not in hechas]
    if faltan:
        if fin_alerta is None:
            lineas += ["", "[alerta]"]
            fin_alerta = len(lineas)
        lineas[fin_alerta:fin_alerta] = faltan
    Path(ruta).write_text("\n".join(lineas) + "\n")
