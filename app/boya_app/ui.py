"""Interfaz en el navegador (NiceGUI). Se abre desde el PC o desde el celular en
la misma red WiFi con http://<IP-del-PC>:<puerto>.

Toda la lógica vive en sistema.py; aquí solo se muestra el estado y se llaman
sus métodos.
"""

from __future__ import annotations

import math
from pathlib import Path

from nicegui import ui

from .protocolo import Bandera
from .sistema import Sistema

NOMBRE_NIVEL = {0: "Sin datos", 1: "Verde", 2: "Amarillo", 3: "Rojo"}
COLOR_NIVEL = {0: "grey", 1: "positive", 2: "warning", 3: "negative"}


def _bandera(est, b: Bandera) -> str:
    return "sí" if est and (est.banderas & b) else "no"


def construir(sis: Sistema) -> None:
    cfg = sis.cfg

    @ui.page("/")
    def pagina():
        ui.label("Boya direccional de oleaje").classes("text-h5")

        with ui.row().classes("items-center gap-4"):
            lbl_conexion = ui.label()
            badge_nivel = ui.badge("Sin datos", color="grey").classes("text-subtitle1")
            lbl_rafaga = ui.label()

        with ui.tabs() as tabs:
            t_vivo = ui.tab("En vivo")
            t_rafaga = ui.tab("Ráfagas")
            t_estacion = ui.tab("Estación")
            t_boya = ui.tab("Boya")
            t_registro = ui.tab("Registro")

        with ui.tab_panels(tabs, value=t_vivo).classes("w-full"):
            # ------------------------------------------------ En vivo
            with ui.tab_panel(t_vivo):
                grafica = ui.echart({
                    "animation": False,
                    "tooltip": {"trigger": "axis"},
                    "legend": {"data": ["az (m/s²)", "|a| (m/s²)"]},
                    "xAxis": {"type": "value", "name": "t (s)", "scale": True},
                    "yAxis": {"type": "value", "scale": True},
                    "series": [
                        {"name": "az (m/s²)", "type": "line", "showSymbol": False, "data": []},
                        {"name": "|a| (m/s²)", "type": "line", "showSymbol": False, "data": []},
                    ],
                }).classes("w-full h-80")
                ui.label("Aceleración cruda del eje z del sensor y su módulo; la vertical "
                         "verdadera se calcula al procesar la ráfaga.").classes("text-caption")

            # ------------------------------------------------ Ráfagas
            with ui.tab_panel(t_rafaga):
                with ui.row().classes("items-end gap-4"):
                    dur = ui.number("Duración (s)", value=cfg.rafaga_s, min=10, max=3600, step=10)
                    ui.button("Iniciar ráfaga", on_click=lambda: sis.iniciar_rafaga(int(dur.value)))
                    ui.button("Detener", color="negative", on_click=sis.detener_rafaga)
                with ui.row().classes("items-end gap-4"):
                    ruta_csv = ui.input("Procesar un CSV de la microSD (ruta en el PC)").classes("w-96")
                    ui.button("Procesar archivo",
                              on_click=lambda: sis.procesar_archivo(Path(ruta_csv.value.strip())))
                lbl_ultimo = ui.label().classes("text-h6")
                espectro = ui.echart({
                    "animation": False,
                    "tooltip": {"trigger": "axis"},
                    "xAxis": {"type": "value", "name": "f (Hz)"},
                    "yAxis": {"type": "value", "name": "S(f) (m²/Hz)"},
                    "series": [{"name": "S(f)", "type": "line", "showSymbol": False, "data": []}],
                }).classes("w-full h-72")
                tabla = ui.table(rows=[], row_key="rafaga", columns=[
                    {"name": "rafaga", "label": "Ráfaga", "field": "rafaga"},
                    {"name": "hora", "label": "Hora", "field": "hora"},
                    {"name": "hm0", "label": "Hm0 (m)", "field": "hm0"},
                    {"name": "tp", "label": "Tp (s)", "field": "tp"},
                    {"name": "dir", "label": "θ (°)", "field": "dir"},
                    {"name": "falt", "label": "Perdido", "field": "falt"},
                    {"name": "nivel", "label": "Nivel", "field": "nivel"},
                ]).classes("w-full")

            # ------------------------------------------------ Estación
            with ui.tab_panel(t_estacion):
                lbl_enlace = ui.label()
                ui.label(f"Umbrales: H1 = {cfg.h1} m, H2 = {cfg.h2} m "
                         "(se cambian en config.toml; nan = sin definir)").classes("text-caption")
                ui.label("Probar banderín y buzzer durante 10 s:")
                with ui.row():
                    for n in range(4):
                        ui.button(NOMBRE_NIVEL[n], color=COLOR_NIVEL[n],
                                  on_click=lambda n=n: sis.probar_nivel(n))

            # ------------------------------------------------ Boya
            with ui.tab_panel(t_boya):
                lbl_boya = ui.label().style("white-space: pre-line")
                with ui.row().classes("items-end gap-4"):
                    ui.button("Sincronizar hora con el PC", on_click=sis.sincronizar_hora)
                    fs = ui.number("Muestreo (Hz)", value=cfg.fs_hz, min=5, max=50, step=1)
                    ui.button("Fijar muestreo", on_click=lambda: sis.fijar_fs(int(fs.value)))
                with ui.row().classes("items-end gap-4"):
                    minutos = ui.number("WiFi de mantenimiento (min)", value=10, min=0, max=120)
                    ui.button("Encender WiFi de la boya", on_click=lambda: sis.wifi_mantenimiento(int(minutos.value)))
                ui.label("Con el WiFi encendido: conectarse a la red BOYA-01 y abrir http://192.168.4.1 "
                         "para descargar los CSV o actualizar el firmware.").classes("text-caption")

            # ------------------------------------------------ Registro
            with ui.tab_panel(t_registro):
                registro = ui.log(max_lines=50).classes("w-full h-96")

        vistos = {"msg": 0, "res": None}

        def refrescar():
            e = sis.est
            lbl_conexion.text = ("Conectado" if e.conectado else f"Sin conexión: {e.error_conexion}")
            nivel = e.nivel_prueba if e.nivel_prueba is not None else e.nivel
            badge_nivel.text = NOMBRE_NIVEL[nivel] + (" (prueba)" if e.nivel_prueba is not None else "")
            badge_nivel.props(f"color={COLOR_NIVEL[nivel]}")
            lbl_rafaga.text = (f"Ráfaga en curso: {e.muestras_rafaga} muestras" if e.en_rafaga
                               else ("Procesando…" if e.procesando else ""))

            datos = list(e.vivo)
            grafica.options["series"][0]["data"] = [[round(t, 2), round(az, 3)] for t, az, _ in datos]
            grafica.options["series"][1]["data"] = [[round(t, 2), round(m, 3)] for t, _, m in datos]
            grafica.update()

            en = e.enlace
            lbl_enlace.text = (f"Enlace NRF24: {en.recibidos} recibidos, {en.perdidos} perdidos, "
                               f"último hace {en.ms_desde_ultimo} ms" if en else "Sin datos del enlace")
            st = e.ultimo_estado
            lbl_boya.text = ("Sin estado de la boya todavía" if st is None else
                             f"Hora de la boya (Unix): {st.hora_unix}\n"
                             f"Batería: {st.vbat_mv / 1000:.2f} V (0 = sin medición)\n"
                             f"IMU: {_bandera(st, Bandera.IMU_OK)}   microSD: {_bandera(st, Bandera.SD_OK)}   "
                             f"Reloj: {_bandera(st, Bandera.RELOJ_OK)}   WiFi: {_bandera(st, Bandera.WIFI_ACTIVO)}\n"
                             f"Muestreo: {st.fs_hz} Hz   Ráfaga: {st.rafaga}   Último comando: {st.ultimo_cmd}"
                             + ("   (RECHAZADO)" if st.banderas & Bandera.CMD_RECHAZO else ""))

            if e.resultados and e.resultados[0] is not vistos["res"]:
                vistos["res"] = r = e.resultados[0]
                o = r.oleaje
                lbl_ultimo.text = (f"Ráfaga {r.rafaga}: Hm0 = {o.hm0:.3f} m · Tp = {o.tp:.2f} s · "
                                   f"θ = {'—' if math.isnan(o.direccion) else f'{o.direccion:.0f}°'}"
                                   + ("" if r.confiable else " · NO confiable"))
                espectro.options["series"][0]["data"] = [
                    [round(float(f), 4), float(s)] for f, s in zip(o.f, o.s_eta) if o.banda[0] <= f <= o.banda[1]]
                espectro.update()
                tabla.rows = [{"rafaga": x.rafaga, "hora": x.hora, "hm0": f"{x.oleaje.hm0:.3f}",
                               "tp": f"{x.oleaje.tp:.2f}", "dir": f"{x.oleaje.direccion:.0f}",
                               "falt": f"{x.faltantes:.0%}", "nivel": NOMBRE_NIVEL[x.nivel]} for x in e.resultados]
                tabla.update()

            for n, linea in list(e.mensajes):
                if n > vistos["msg"]:
                    registro.push(linea)
                    vistos["msg"] = n

        ui.timer(0.5, refrescar)
