"""App de la boya direccional de oleaje.

Módulos, en el orden en que pasan los datos:

  protocolo      líneas de texto que llegan por USB <-> objetos de Python
  sistema        núcleo: conexión, ráfagas, nivel de alerta y comandos
  registro       CSV de las ráfagas, tabla de resultados y calibración
  procesamiento  de cuentas crudas a Hm0, Tp, θ y olas una por una
  nube           publicación en ThingSpeak con cola en disco
  ui             interfaz en el navegador (NiceGUI)

  config         lee y guarda config.toml
  simulador      remplaza a la estación y a la boya para trabajar sin hardware

Autor: Juan José Giraldo Arbeláez
"""
