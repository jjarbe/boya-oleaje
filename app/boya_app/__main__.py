"""Punto de entrada de la app.

  python -m boya_app                        usa config.toml (o config.ejemplo.toml si no existe)
  python -m boya_app --simulado             sin hardware, con una ola sintética
  python -m boya_app --puerto /dev/ttyUSB0  con la estación, o la boya directa, por USB
  python -m boya_app --config otra.toml     con otro archivo de configuración

Después se abre http://localhost:8080 en el navegador.

Autor: Juan José Giraldo Arbeláez
"""

import argparse
import logging
from pathlib import Path

from nicegui import ui

from . import config
from .sistema import Sistema
from .ui import construir


def main() -> None:
    """Lee los argumentos, arranca el sistema y sirve la interfaz."""
    ap = argparse.ArgumentParser(description="App de la boya direccional de oleaje")
    ap.add_argument("--simulado", action="store_true", help="usar el simulador en vez del puerto serie")
    ap.add_argument("--puerto", help="puerto serie, p. ej. /dev/ttyUSB0 o COM3")
    ap.add_argument("--config", type=Path, help="archivo de configuración (por defecto config.toml)")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = config.cargar(args.config)
    # Los argumentos de la línea de comandos mandan sobre el archivo
    if args.simulado:
        cfg.simulado = True
    if args.puerto:
        cfg.puerto = args.puerto

    sis = Sistema(cfg)  # lógica
    sis.iniciar()       # hilos de lectura y de nivel de alerta
    construir(sis)      # páginas web
    # host 0.0.0.0: visible desde otros equipos de la red (celular)
    ui.run(host="0.0.0.0", port=cfg.puerto_web, title="Boya de oleaje", favicon="🌊",
           language="es", reload=False, show=False)


# NiceGUI puede volver a importar el módulo en un proceso hijo con el nombre __mp_main__
if __name__ in {"__main__", "__mp_main__"}:
    main()
