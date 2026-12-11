"""Punto de entrada:  python -m boya_app [--simulado] [--puerto /dev/ttyUSB0] [--config ruta]"""

import argparse
import logging
from pathlib import Path

from nicegui import ui

from . import config
from .sistema import Sistema
from .ui import construir


def main() -> None:
    ap = argparse.ArgumentParser(description="App de la boya direccional de oleaje")
    ap.add_argument("--simulado", action="store_true", help="usar el simulador en vez del puerto serie")
    ap.add_argument("--puerto", help="puerto serie, p. ej. /dev/ttyUSB0 o COM3")
    ap.add_argument("--config", type=Path, help="archivo de configuración (por defecto config.toml)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = config.cargar(args.config)
    if args.simulado:
        cfg.simulado = True
    if args.puerto:
        cfg.puerto = args.puerto

    sis = Sistema(cfg)
    sis.iniciar()
    construir(sis)
    # host 0.0.0.0: visible desde otros equipos de la red (celular)
    ui.run(host="0.0.0.0", port=cfg.puerto_web, title="Boya de oleaje", favicon="🌊",
           language="es", reload=False, show=False)


if __name__ in {"__main__", "__mp_main__"}:
    main()
