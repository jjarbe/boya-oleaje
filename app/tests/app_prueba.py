"""App en modo simulado y con el tiempo acelerado, para la prueba de la interfaz."""
import pathlib
import tempfile

from nicegui import ui

from boya_app import config, simulador
from boya_app.sistema import Sistema
from boya_app.ui import construir

_init = simulador.Simulador.__init__


def _rapido(self, *a, **k):
    k["velocidad"] = 20
    _init(self, *a, **k)


simulador.Simulador.__init__ = _rapido

cfg = config.cargar()
cfg.simulado = True
cfg.rafaga_s = 120
cfg.h1, cfg.h2 = 0.1, 0.3
cfg.carpeta_datos = pathlib.Path(tempfile.mkdtemp())
cfg.ts_activo, cfg.ts_clave, cfg.ts_canal = False, "", ""  # sin depender del config.toml real
cfg.ruta = None  # la prueba no debe escribir umbrales en el config.toml real
sis = Sistema(cfg)
sis.iniciar()
construir(sis)
ui.run(reload=False, show=False)
