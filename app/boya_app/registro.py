"""Archivos de la app: ráfagas en CSV, tabla de resultados y calibración.

Las ráfagas que guarda el PC tienen las mismas columnas que los archivos de la
microSD, así que los dos se leen con leer_rafaga(). Se guardan las cuentas crudas:
si mejora el procesamiento, las mediciones viejas se pueden recalcular.

Autor: Juan José Giraldo Arbeláez
"""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path

import numpy as np

COLUMNAS = ["t_ms", "ax", "ay", "az", "gx", "gy", "gz", "mx", "my", "mz"]


def guardar_rafaga(carpeta: Path, numero: int, fs: int, datos: np.ndarray, extra: str = "") -> Path:
    """Guarda las cuentas crudas (N x 10, con t_ms) y devuelve la ruta del CSV."""
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / f"PC_R{numero:05d}_{time.strftime('%Y%m%d_%H%M%S')}.csv"
    with ruta.open("w", newline="", encoding="utf-8") as f:
        f.write(f"# origen=pc,fs_hz={fs},rafaga={numero}{',' + extra if extra else ''}\n")
        w = csv.writer(f)
        w.writerow(COLUMNAS)
        w.writerows(datos.astype(int).tolist())
    return ruta


def leer_rafaga(ruta: Path) -> tuple[dict, np.ndarray]:
    """Lee un CSV de ráfaga (del PC o de la microSD). Devuelve (metadatos, datos N x 10)."""
    meta: dict = {}
    filas = []
    with Path(ruta).open(encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if not linea:
                continue
            if linea.startswith("#"):
                for par in linea[1:].split(","):
                    if "=" in par:
                        k, v = par.split("=", 1)
                        meta[k.strip()] = v.strip()
                continue
            if linea.startswith("t_ms"):
                continue
            filas.append([float(x) for x in linea.split(",")])
    return meta, np.array(filas)


def a_rejilla_uniforme(datos: np.ndarray, fs: float) -> tuple[np.ndarray, float]:
    """Interpola los canales a una rejilla uniforme de fs Hz usando t_ms.

    Devuelve (datos N x 9 sin la columna de tiempo, fracción de muestras faltantes).
    """
    t = datos[:, 0] / 1000.0  # ms -> s
    orden = np.argsort(t)
    t, x = t[orden], datos[orden, 1:]
    t_u = np.arange(t[0], t[-1], 1.0 / fs)
    esperadas = len(t_u)
    faltantes = max(0.0, 1.0 - len(t) / max(esperadas, 1))
    salida = np.column_stack([np.interp(t_u, t, x[:, i]) for i in range(x.shape[1])])
    return salida, faltantes


def anotar_resultado(carpeta: Path, fila: dict) -> None:
    """Agrega una fila a resultados.csv, una por ráfaga procesada."""
    carpeta.mkdir(parents=True, exist_ok=True)
    ruta = carpeta / "resultados.csv"
    if ruta.exists():
        with ruta.open(newline="", encoding="utf-8") as f:
            encabezado = next(csv.reader(f), [])
        if encabezado != list(fila):  # cambiaron las columnas: se aparta el archivo viejo
            ruta.rename(carpeta / f"resultados_hasta_{time.strftime('%Y%m%d_%H%M%S')}.csv")
    nuevo = not ruta.exists()
    with ruta.open("a", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(fila))
        if nuevo:
            w.writeheader()
        w.writerow(fila)


def guardar_calibracion(ruta: Path, cambios: dict) -> None:
    """Actualiza las claves dadas de calibracion.json y conserva las demás."""
    d = json.loads(ruta.read_text(encoding="utf-8")) if ruta.exists() else {}
    d.update(cambios)
    ruta.write_text(json.dumps(d, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
