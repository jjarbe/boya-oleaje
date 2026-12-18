"""Interfaz en el navegador (NiceGUI). Se abre desde el PC o desde el celular en
la misma red WiFi con http://<IP-del-PC>:<puerto>.

Toda la lógica vive en sistema.py; aquí solo se muestra el estado y se llaman
sus métodos.

Estructura de la página:
  encabezado  título, conexión, nivel de alerta, ráfaga en curso, modo claro/oscuro
  menú        secciones (En vivo, Ráfagas, Estación, Boya, Registro)
  tarjetas    último Hm0, Tp, θ y nivel, siempre visibles
  sección     contenido de la sección elegida

La página se construye una vez por cada navegador que la abre; refrescar(), cada
0,5 s, copia el estado de Sistema.est a los elementos ya creados.

Autor: Juan José Giraldo Arbeláez
"""

from __future__ import annotations

import json
import math
import time
from pathlib import Path

import numpy as np
from nicegui import ui

from .procesamiento import punto_cardinal, texto_direccion
from .protocolo import Bandera
from .sistema import Sistema

NOMBRE_NIVEL = {0: "Sin datos", 1: "Verde", 2: "Amarillo", 3: "Rojo"}
COLOR_NIVEL = {0: "grey", 1: "positive", 2: "warning", 3: "negative"}
ICONO_NIVEL = {0: "help_outline", 1: "check_circle", 2: "warning", 3: "error"}

# Modo de color: None = según el sistema, False = claro, True = oscuro
MODOS = [None, False, True]
ICONO_MODO = {None: "brightness_auto", False: "light_mode", True: "dark_mode"}
NOMBRE_MODO = {None: "Automático (según el sistema)", False: "Claro", True: "Oscuro"}

DURACIONES = {60: "1 min", 120: "2 min", 300: "5 min", 600: "10 min", 1200: "20 min", 1800: "30 min"}

CSS = """
.tarjeta { border-radius: 12px; }
.kpi-valor { font-size: 1.9rem; font-weight: 600; line-height: 1.1; font-variant-numeric: tabular-nums; }
.kpi-titulo { font-size: 0.75rem; letter-spacing: .06em; text-transform: uppercase; opacity: .7; }
.dato { font-variant-numeric: tabular-nums; }
.q-drawer .q-tab { justify-content: flex-start; border-radius: 8px; margin: 2px 8px; }
.q-drawer .q-tab__content { flex-direction: row; gap: 12px; }
.q-drawer .q-tab--active { background: rgba(11,110,153,.14); }
body.body--light { background: #f4f6f9; }
body.body--dark  { background: #0f1419; }
body.body--dark .q-card { background: #1a2129; }
"""


def _bandera(est, b: Bandera) -> bool:
    """True si hay estado de la boya y tiene esa bandera."""
    return bool(est and (est.banderas & b))


def _grafica(nombre_x: str, nombre_y: str, series: list[dict], zoom: bool = False) -> dict:
    """Opciones base de ECharts legibles en modo claro y oscuro."""
    gris = "#8a94a6"
    eje = {"nameTextStyle": {"color": gris}, "axisLabel": {"color": gris},
           "axisLine": {"lineStyle": {"color": gris}},
           "splitLine": {"lineStyle": {"color": "rgba(138,148,166,0.2)"}}}
    op = {
        "animation": False,
        "backgroundColor": "transparent",
        "textStyle": {"color": gris},
        "color": ["#1e88e5", "#ff8f00", "#43a047"],
        "tooltip": {"trigger": "axis"},
        "legend": {"top": 0, "textStyle": {"color": gris}},
        "grid": {"left": 20, "right": 20, "top": 50, "bottom": 30, "containLabel": True},
        "toolbox": {"right": 10, "feature": {"saveAsImage": {"title": "Guardar imagen",
                                                             "backgroundColor": "#ffffff"}}},
        "xAxis": {"type": "value", "name": nombre_x, "nameLocation": "middle", "nameGap": 25,
                  "scale": True, **eje},
        "yAxis": {"type": "value", "name": nombre_y, "nameTextStyle": {"color": gris, "align": "left"},
                  "scale": True, **{k: v for k, v in eje.items() if k != "nameTextStyle"}},
        "series": series,
    }
    if zoom:
        op["dataZoom"] = [{"type": "inside"}]
    return op


def _kpi(titulo: str, icono: str):
    """Tarjeta de un valor destacado. Devuelve (etiqueta del valor, etiqueta secundaria)."""
    with ui.card().classes("tarjeta w-full").props("flat bordered"):
        with ui.row().classes("items-center no-wrap w-full gap-3"):
            ui.icon(icono, size="md", color="primary")
            with ui.column().classes("gap-0"):
                ui.label(titulo).classes("kpi-titulo")
                valor = ui.label("—").classes("kpi-valor")
                detalle = ui.label("").classes("text-caption opacity-70")
    return valor, detalle


def _seccion(titulo: str, icono: str, subtitulo: str = ""):
    """Título de una tarjeta, con icono y subtítulo."""
    with ui.row().classes("items-center gap-2 q-mb-sm"):
        ui.icon(icono, size="sm", color="primary")
        ui.label(titulo).classes("text-h6")
        if subtitulo:
            ui.label(subtitulo).classes("text-caption opacity-70")


def _fila_estado(nombre: str):
    """Fila con icono de sí/no. Devuelve el icono para actualizarlo."""
    with ui.row().classes("items-center gap-2 no-wrap"):
        icono = ui.icon("radio_button_unchecked", color="grey")
        ui.label(nombre)
    return icono


def _poner_estado(icono, ok: bool | None) -> None:
    """Verde si ok, rojo si no, gris si todavía no hay dato (None)."""
    if ok is None:
        icono.props("name=radio_button_unchecked color=grey")
    else:
        icono.props("name=check_circle color=positive" if ok else "name=cancel color=negative")


def _archivos_csv(carpeta: Path) -> dict[str, str]:
    """Ráfagas guardadas en la carpeta, la más reciente primero."""
    if not carpeta.exists():
        return {}
    rutas = sorted((r for r in carpeta.glob("*.csv") if r.name != "resultados.csv"),
                   key=lambda r: r.stat().st_mtime, reverse=True)
    return {str(r): r.name for r in rutas}


def construir(sis: Sistema) -> None:
    """Registra la página principal. ui.run() se llama en __main__.py."""
    cfg = sis.cfg

    @ui.page("/")
    def pagina(seccion: str = "vivo"):
        """seccion (en la URL, ?seccion=rafagas): vivo, rafagas, estacion, boya o registro."""
        ui.add_css(CSS)
        ui.colors(primary="#0b6e99", secondary="#26a69a", accent="#ff8f00",
                  positive="#2e7d32", warning="#f9a825", negative="#c62828")
        modo = ui.dark_mode(None)

        # ------------------------------------------------ encabezado
        with ui.header(elevated=True).classes("items-center px-4 py-2 gap-3 bg-primary"):
            ui.button(icon="menu", on_click=lambda: menu.toggle()).props("flat round color=white")
            ui.icon("waves", size="md")
            with ui.column().classes("gap-0"):
                ui.label("Boya direccional de oleaje").classes("text-h6 leading-tight")
                ui.label("OCEÁNICOS · UNAL Medellín").classes("text-caption opacity-80 gt-xs")
            ui.space()
            lbl_rafaga = ui.label().classes("text-body2 gt-sm")
            with ui.row().classes("items-center gap-1 no-wrap"):
                ico_conexion = ui.icon("link_off", color="white")
                lbl_conexion = ui.label().classes("text-body2 gt-xs")
            badge_nivel = ui.badge("Sin datos", color="grey").classes("text-subtitle2 q-px-sm q-py-xs")

            def cambiar_modo():
                """Alterna automático -> claro -> oscuro."""
                modo.value = MODOS[(MODOS.index(modo.value) + 1) % len(MODOS)]
                btn_modo.props(f"icon={ICONO_MODO[modo.value]}")
                tip_modo.text = f"Modo: {NOMBRE_MODO[modo.value]}"

            with ui.button(icon=ICONO_MODO[None], on_click=cambiar_modo).props("flat round color=white") as btn_modo:
                tip_modo = ui.tooltip(f"Modo: {NOMBRE_MODO[None]}")

        # ------------------------------------------------ menú lateral
        with ui.left_drawer(bordered=True).classes("q-pt-md") as menu:
            with ui.tabs().props("vertical active-color=primary indicator-color=transparent").classes("w-full") as tabs:
                t_vivo = ui.tab("En vivo", icon="show_chart")
                t_rafaga = ui.tab("Ráfagas", icon="waves")
                t_estacion = ui.tab("Estación", icon="cell_tower")
                t_boya = ui.tab("Boya", icon="sailing")
                t_registro = ui.tab("Registro", icon="article")
            ui.separator().classes("q-my-md")
            with ui.column().classes("px-4 gap-1 text-caption opacity-70"):
                ui.label("Conexión: " + ("simulador" if cfg.simulado else cfg.puerto))
                ui.label(f"Banda: {cfg.f1}–{cfg.f2} Hz")
                lbl_umbrales_menu = ui.label()

        # ------------------------------------------------ tarjetas de resumen
        with ui.column().classes("w-full max-w-screen-2xl mx-auto p-4 gap-4"):
            with ui.grid().classes("w-full grid-cols-2 lg:grid-cols-4 gap-4"):
                kpi_hm0, kpi_hm0_d = _kpi("Altura Hm0", "height")
                kpi_tp, kpi_tp_d = _kpi("Periodo Tp", "timer")
                kpi_dir, kpi_dir_d = _kpi("Dirección θ (náutica)", "explore")
                kpi_niv, kpi_niv_d = _kpi("Nivel de alerta", "flag")

            secciones = {"vivo": t_vivo, "rafagas": t_rafaga, "estacion": t_estacion,
                         "boya": t_boya, "registro": t_registro}
            with ui.tab_panels(tabs, value=secciones.get(seccion, t_vivo)).classes("w-full bg-transparent").props("animated"):
                # ------------------------------------------------ En vivo
                with ui.tab_panel(t_vivo).classes("p-0"):
                    with ui.card().classes("tarjeta w-full").props("flat bordered"):
                        with ui.row().classes("w-full items-center justify-between"):
                            _seccion("Aceleración en vivo", "show_chart", "ejes del sensor, sin procesar")
                            with ui.row().classes("items-center gap-4"):
                                sel_series = ui.select({"ambas": "az y |a|", "az": "Solo az", "mod": "Solo |a|"},
                                                       value="ambas", label="Series").classes("w-36").props("dense outlined")
                                with ui.column().classes("gap-0 w-48"):
                                    lbl_ventana = ui.label().classes("text-caption")
                                    sl_ventana = ui.slider(min=5, max=30, step=1, value=20).props("label")
                        grafica = ui.echart(_grafica("t (s)", "m/s²", [
                            {"name": "az", "type": "line", "showSymbol": False, "data": []},
                            {"name": "|a|", "type": "line", "showSymbol": False, "data": []},
                        ])).classes("w-full h-[28rem]")
                        lbl_vivo_vacio = ui.label("Sin muestras: las muestras llegan solo durante una ráfaga.") \
                            .classes("text-caption opacity-70")
                        ui.label("az es el eje z del sensor y |a| el módulo. La vertical verdadera y la "
                                 "elevación se calculan al procesar la ráfaga.").classes("text-caption opacity-70")

                # ------------------------------------------------ Ráfagas
                with ui.tab_panel(t_rafaga).classes("p-0"):
                    with ui.grid().classes("w-full grid-cols-1 xl:grid-cols-3 gap-4"):
                        with ui.card().classes("tarjeta w-full").props("flat bordered"):
                            _seccion("Nueva ráfaga", "play_circle")
                            sel_dur = ui.select(DURACIONES, label="Duración predefinida",
                                                value=cfg.rafaga_s if cfg.rafaga_s in DURACIONES else None) \
                                .classes("w-full").props("outlined dense")
                            lbl_dur = ui.label().classes("text-body2 q-mt-sm")
                            sl_dur = ui.slider(min=60, max=3600, step=10, value=cfg.rafaga_s)
                            ui.label("Mínimo 60 s: con menos datos la app no procesa la ráfaga.") \
                                .classes("text-caption opacity-70")
                            sel_dur.on_value_change(lambda e: e.value and sl_dur.set_value(e.value))
                            sl_dur.on_value_change(
                                lambda e: sel_dur.set_value(e.value if e.value in DURACIONES else None))
                            with ui.row().classes("w-full gap-2 q-mt-md"):
                                ui.button("Iniciar ráfaga", icon="play_arrow",
                                          on_click=lambda: sis.iniciar_rafaga(int(sl_dur.value))).classes("col")
                                ui.button("Detener", icon="stop", color="negative",
                                          on_click=sis.detener_rafaga).props("outline").classes("col")
                            progreso = ui.linear_progress(value=0, show_value=False).classes("q-mt-md")
                            lbl_progreso = ui.label().classes("text-caption opacity-70")

                        with ui.card().classes("tarjeta w-full xl:col-span-2").props("flat bordered"):
                            with ui.row().classes("w-full items-center justify-between"):
                                _seccion("Espectro de elevación", "ssid_chart", "S(f) en m²/Hz")
                                lbl_ultimo = ui.label("Todavía no hay resultados").classes("text-body2")
                            espectro = ui.echart(_grafica("f (Hz)", "", [
                                {"name": "S(f)", "type": "line", "showSymbol": False, "areaStyle": {"opacity": 0.15},
                                 "data": [], "markLine": {"symbol": "none", "data": []}},
                            ], zoom=True)).classes("w-full h-80")

                    with ui.card().classes("tarjeta w-full q-mt-md").props("flat bordered"):
                        _seccion("Ráfagas procesadas", "table_chart")
                        tabla = ui.table(rows=[], row_key="clave", pagination=10, columns=[
                            {"name": "rafaga", "label": "Ráfaga", "field": "rafaga", "sortable": True, "align": "left"},
                            {"name": "hora", "label": "Hora", "field": "hora", "sortable": True, "align": "left"},
                            {"name": "hm0", "label": "Hm0 (m)", "field": "hm0", "sortable": True},
                            {"name": "tp", "label": "Tp (s)", "field": "tp", "sortable": True},
                            {"name": "dir", "label": "θ (desde)", "field": "dir"},
                            {"name": "olas", "label": "Olas", "field": "olas"},
                            {"name": "hmed", "label": "H media (m)", "field": "hmed", "sortable": True},
                            {"name": "h13", "label": "H1/3 (m)", "field": "h13", "sortable": True},
                            {"name": "tmed", "label": "T media (s)", "field": "tmed", "sortable": True},
                            {"name": "falt", "label": "Perdido", "field": "falt"},
                            {"name": "nivel", "label": "Nivel", "field": "nivel"},
                            {"name": "archivo", "label": "Archivo", "field": "archivo", "align": "left"},
                        ]).classes("w-full").props('flat no-data-label="Todavía no hay ráfagas procesadas" '
                                                   'rows-per-page-label="Filas por página"')

                    ui.label("Hm0 y Tp salen del espectro; H y T, ola por ola (cruce por cero ascendente). "
                             "Con olas regulares (canal) compare H con la altura del generador: para una "
                             "senoide Hm0 ≈ 1,41·H. θ es la dirección náutica: de dónde viene la ola.") \
                        .classes("text-caption opacity-70 q-mt-sm")

                    with ui.card().classes("tarjeta w-full q-mt-md p-0").props("flat bordered"), \
                            ui.expansion("Procesar un CSV guardado", icon="upload_file",
                                         caption="Archivo descargado de la microSD o guardado por el PC") \
                            .classes("w-full"):
                        with ui.row().classes("w-full items-center gap-2 q-pa-sm"):
                            sel_csv = ui.select({}, label="Archivo (elige uno o escribe una ruta)", with_input=True,
                                                new_value_mode="add-unique").classes("col").props("outlined dense")
                            ui.button(icon="refresh", on_click=lambda: _refrescar_csv()) \
                                .props("flat round").tooltip("Actualizar la lista")
                            ui.button("Procesar", icon="calculate",
                                      on_click=lambda: sel_csv.value and sis.procesar_archivo(Path(str(sel_csv.value).strip())))
                        ui.label(f"La lista muestra los CSV de {cfg.carpeta_datos}.").classes("text-caption opacity-70 q-px-sm")

                    def _refrescar_csv():
                        """Actualiza la lista de archivos que se pueden procesar."""
                        sel_csv.set_options(_archivos_csv(cfg.carpeta_datos))

                    _refrescar_csv()

                # ------------------------------------------------ Estación
                with ui.tab_panel(t_estacion).classes("p-0"):
                    with ui.grid().classes("w-full grid-cols-2 lg:grid-cols-4 gap-4"):
                        enl_rec, _ = _kpi("Paquetes recibidos", "download")
                        enl_per, _ = _kpi("Paquetes perdidos", "report")
                        enl_pct, _ = _kpi("Pérdida", "percent")
                        enl_ult, _ = _kpi("Último paquete", "schedule")
                    with ui.card().classes("tarjeta w-full q-mt-md").props("flat bordered"):
                        _seccion("Probar banderín y buzzer", "campaign",
                                 "la estación aplica el nivel elegido durante el tiempo indicado")
                        lbl_prueba = ui.label().classes("text-body2")
                        sl_prueba = ui.slider(min=5, max=60, step=5, value=10).classes("max-w-md")
                        with ui.row().classes("gap-2 q-mt-sm"):
                            for n in range(4):
                                ui.button(NOMBRE_NIVEL[n], icon=ICONO_NIVEL[n], color=COLOR_NIVEL[n],
                                          on_click=lambda n=n: sis.probar_nivel(n, sl_prueba.value))
                        ui.label("Fuera de la prueba, el nivel lo decide Hm0 de la última ráfaga con los "
                                 "umbrales de abajo.").classes("text-caption opacity-70 q-mt-sm")

                    with ui.card().classes("tarjeta w-full q-mt-md").props("flat bordered"):
                        _seccion("Umbrales de alerta", "tune",
                                 "sobre Hm0; se guardan en config.toml y el nivel se recalcula al aplicar")
                        with ui.row().classes("w-full items-start gap-4"):
                            num_h1 = ui.number("H1: verde → amarillo", min=0, max=5, step=0.01, precision=3,
                                               suffix="m").classes("w-48")
                            num_h2 = ui.number("H2: amarillo → rojo", min=0, max=5, step=0.01, precision=3,
                                               suffix="m").classes("w-48")
                            with ui.column().classes("gap-1"):
                                ui.button("Aplicar y guardar", icon="save",
                                          on_click=lambda: _aplicar_umbrales(num_h1.value, num_h2.value))
                                ui.button("Sin umbrales", icon="block",
                                          on_click=lambda: _aplicar_umbrales(math.nan, math.nan)).props("flat dense")
                        lbl_umbrales = ui.label().classes("text-body2 q-mt-sm")
                        lbl_equiv = ui.label().classes("text-caption opacity-70")
                        ui.label("Verde si Hm0 < H1, amarillo si H1 ≤ Hm0 < H2, rojo si Hm0 ≥ H2. Con olas "
                                 "regulares Hm0 ≈ 1,41·H: ponga H1 entre el Hm0 de las olas pequeñas y el de las "
                                 "medianas, y H2 entre las medianas y las grandes.").classes("text-caption opacity-70")

                    def _aplicar_umbrales(h1, h2):
                        """Valida, guarda y avisa; un campo vacío cuenta como sin umbral."""
                        try:
                            n = sis.fijar_umbrales(math.nan if h1 is None else h1, math.nan if h2 is None else h2)
                            ui.notify(f"Umbrales aplicados: nivel {NOMBRE_NIVEL[n]}", type="positive")
                        except (ValueError, TypeError) as err:
                            ui.notify(f"No se aplicó: {err}", type="negative")
                        _mostrar_umbrales()

                    def _mostrar_umbrales():
                        """Escribe en la página los umbrales vigentes."""
                        sin = math.isnan(cfg.h1) or math.isnan(cfg.h2)
                        num_h1.value = None if sin else cfg.h1
                        num_h2.value = None if sin else cfg.h2
                        texto = "sin umbrales" if sin else f"H1 = {cfg.h1:g} m, H2 = {cfg.h2:g} m"
                        lbl_umbrales.text = f"Aplicados: {texto}"
                        lbl_umbrales_menu.text = f"Umbrales: {texto}"

                    def _equivalencia():
                        """Altura de olas regulares equivalente a cada umbral (H = Hm0/√2)."""
                        partes = [f"{nombre} = {v:g} m de Hm0 ≈ olas regulares de H = {v / 1.414:.3f} m"
                                  for nombre, v in (("H1", num_h1.value), ("H2", num_h2.value))
                                  if v is not None and not math.isnan(v)]
                        lbl_equiv.text = " · ".join(partes)

                    with ui.card().classes("tarjeta w-full q-mt-md").props("flat bordered"):
                        _seccion("Monitoreo remoto (ThingSpeak)", "cloud_upload",
                                 "publica Hm0, Tp, θ y el nivel de cada ráfaga; sin internet los guarda en cola")
                        lbl_ts = ui.label().classes("text-body2").style("white-space: pre-line")
                        enl_ts = ui.link("", "", new_tab=True).classes("text-body2")
                        with ui.row().classes("w-full items-start gap-3 q-mt-sm"):
                            inp_ts_clave = ui.input("Write API Key", password=True, password_toggle_button=True,
                                                    value=cfg.ts_clave).classes("w-64").props("outlined dense")
                            inp_ts_canal = ui.input("Channel ID", value=cfg.ts_canal).classes("w-36") \
                                .props("outlined dense")
                            sw_ts = ui.switch("Publicar", value=cfg.ts_activo)
                        with ui.row().classes("gap-2 q-mt-sm"):
                            ui.button("Guardar", icon="save", on_click=lambda: _enviar(
                                sis.configurar_thingspeak, inp_ts_clave.value, sw_ts.value, inp_ts_canal.value))
                            ui.button("Enviar prueba", icon="send",
                                      on_click=lambda: _enviar(sis.nube.probar)).props("outline")
                            ui.button("Reintentar ahora", icon="refresh",
                                      on_click=sis.nube.reintentar).props("flat")
                        ui.label("Campos del canal: 1 Hm0 (m), 2 Tp (s), 3 dirección (°), 4 nivel, 5 batería (V), "
                                 "6 paquetes perdidos, 7 banderas, 8 prueba. ThingSpeak gratuito acepta una "
                                 f"entrada cada ~15 s; la app espera {cfg.ts_intervalo_s} s entre envíos.") \
                            .classes("text-caption opacity-70")

                    num_h1.on_value_change(lambda _: _equivalencia())
                    num_h2.on_value_change(lambda _: _equivalencia())
                    _mostrar_umbrales()
                    _equivalencia()

                    def _enviar(funcion, *args):
                        """Llama a un método de Sistema y muestra el error si un valor no sirve."""
                        try:
                            funcion(*args)
                        except (ValueError, TypeError) as err:
                            ui.notify(f"No se envió: {err}", type="negative")

                    with ui.grid().classes("w-full grid-cols-1 lg:grid-cols-2 gap-4 q-mt-md"):
                        # ---- servo
                        with ui.card().classes("tarjeta w-full").props("flat bordered"):
                            _seccion("Calibrar banderín (servo)", "flag",
                                     "mover, elegir la posición de cada nivel y guardarla en la estación")
                            lbl_servo = ui.label().classes("text-weight-medium")
                            sl_servo = ui.slider(min=0, max=180, step=1, value=90,
                                                 on_change=lambda ev: sis.mover_servo(int(ev.value)))
                            ui.label("El servo sigue al deslizador durante 30 s; después vuelve a la "
                                     "posición del nivel actual.").classes("text-caption opacity-70")
                            num_ang = []
                            with ui.grid().classes("grid-cols-2 sm:grid-cols-4 gap-3 q-mt-sm"):
                                for n in range(4):
                                    with ui.column().classes("gap-1"):
                                        num = ui.number(NOMBRE_NIVEL[n], min=0, max=180, step=1, precision=0,
                                                        suffix="°").classes("w-full")
                                        ui.button("Usar posición", icon="south",
                                                  on_click=lambda num=num: num.set_value(int(sl_servo.value))) \
                                            .props("flat dense size=sm")
                                        num_ang.append(num)
                            with ui.row().classes("gap-2 q-mt-sm"):
                                ui.button("Guardar en la estación", icon="save",
                                          on_click=lambda: _enviar(sis.fijar_angulos, [x.value for x in num_ang]))
                                ui.button("Terminar prueba", icon="undo",
                                          on_click=lambda: sis.mover_servo(-1)).props("outline")
                            lbl_servo_guardado = ui.label().classes("text-caption opacity-70 q-mt-sm")

                        # ---- buzzer
                        with ui.card().classes("tarjeta w-full").props("flat bordered"):
                            _seccion("Buzzer", "volume_up", "tono por nivel y ritmo; se guardan en la estación")
                            num_tono = []
                            for n in (1, 2, 3):
                                with ui.row().classes("w-full items-center no-wrap gap-3"):
                                    num = ui.number(f"Tono {NOMBRE_NIVEL[n]}", min=0, max=10000, step=50,
                                                    precision=0, suffix="Hz").classes("col")
                                    ui.button("Probar", icon="play_arrow",
                                              on_click=lambda num=num: _enviar(
                                                  sis.probar_tono, num.value, num_pitido.value or 200)) \
                                        .props("outline")
                                    num_tono.append(num)
                            with ui.row().classes("w-full gap-3 no-wrap"):
                                num_cada = ui.number("Repetir cada", min=0.3, max=600, step=0.5, precision=1,
                                                     suffix="s").classes("col")
                                num_pitido = ui.number("Duración del pitido", min=20, max=5000, step=50,
                                                       precision=0, suffix="ms").classes("col")
                            ui.button("Guardar en la estación", icon="save", on_click=lambda: _enviar(
                                sis.fijar_buzzer, [x.value for x in num_tono],
                                round((num_cada.value or 0) * 1000), num_pitido.value)).classes("q-mt-sm")
                            ui.label("0 Hz = ese nivel no suena; «Sin datos» nunca suena. Un buzzer pasivo "
                                     "suena más fuerte cerca de su frecuencia de resonancia: use «Probar» "
                                     "para buscarla.").classes("text-caption opacity-70")
                            lbl_buzzer_guardado = ui.label().classes("text-caption opacity-70")

                # ------------------------------------------------ Boya
                with ui.tab_panel(t_boya).classes("p-0"):
                    with ui.grid().classes("w-full grid-cols-1 lg:grid-cols-2 gap-4"):
                        with ui.card().classes("tarjeta w-full").props("flat bordered"):
                            _seccion("Estado de la boya", "monitor_heart")
                            lbl_boya_vacio = ui.label("Sin estado de la boya todavía").classes("text-body2")
                            with ui.grid().classes("grid-cols-2 sm:grid-cols-3 gap-3 q-mt-sm"):
                                st_imu = _fila_estado("IMU")
                                st_mag = _fila_estado("Magnetómetro")
                                st_sd = _fila_estado("microSD")
                                st_reloj = _fila_estado("Reloj")
                                st_wifi = _fila_estado("WiFi")
                                st_gnss = _fila_estado("GNSS")
                                st_raf = _fila_estado("En ráfaga")
                            ui.separator().classes("q-my-md")
                            lbl_boya = ui.label().classes("dato text-body2").style("white-space: pre-line")

                        with ui.card().classes("tarjeta w-full").props("flat bordered"):
                            _seccion("Configuración", "tune")
                            with ui.row().classes("w-full items-center gap-4"):
                                ui.label("Hora").classes("w-28 text-weight-medium")
                                ui.button("Sincronizar con el PC", icon="sync", on_click=sis.sincronizar_hora) \
                                    .props("outline")
                            ui.separator().classes("q-my-sm")
                            lbl_fs = ui.label().classes("text-weight-medium")
                            with ui.row().classes("w-full items-center no-wrap gap-4"):
                                sl_fs = ui.slider(min=5, max=50, step=1, value=cfg.fs_hz).classes("col")
                                ui.button("Aplicar", on_click=lambda: sis.fijar_fs(int(sl_fs.value))).props("outline")
                            ui.label("Solo se acepta sin ráfaga en curso. El filtro interno de la IMU "
                                     "debe quedar por debajo de fs/2.").classes("text-caption opacity-70")
                            ui.separator().classes("q-my-sm")
                            lbl_wifi = ui.label().classes("text-weight-medium")
                            with ui.row().classes("w-full items-center no-wrap gap-4"):
                                sl_wifi = ui.slider(min=0, max=120, step=5, value=10).classes("col")
                                ui.button("Aplicar", on_click=lambda: sis.wifi_mantenimiento(int(sl_wifi.value))) \
                                    .props("outline")
                            ui.label("Con el WiFi encendido: conectarse a la red BOYA-01 y abrir "
                                     "http://192.168.4.1 para descargar los CSV o actualizar el firmware. "
                                     "0 min lo apaga.").classes("text-caption opacity-70")

                        with ui.card().classes("tarjeta w-full").props("flat bordered"):
                            _seccion("Sesgo del giróscopo", "gps_fixed",
                                     "medir al empezar cada sesión: cambia con la temperatura")
                            lbl_sesgo = ui.label().classes("text-body2 dato").style("white-space: pre-line")
                            ui.label("1. Deje la boya QUIETA y haga una ráfaga de 60–120 s. "
                                     "2. Cuando termine de procesarse, pulse el botón. Se guarda en "
                                     "calibracion.json y se aplica desde la ráfaga siguiente.") \
                                .classes("text-caption opacity-70")

                            def _calibrar_sesgo():
                                """Guarda el sesgo del giróscopo con la última ráfaga en reposo."""
                                try:
                                    sis.calibrar_sesgo_giro()
                                    ui.notify("Sesgo del giróscopo guardado", type="positive")
                                except ValueError as err:
                                    ui.notify(f"No se guardó: {err}", type="negative", multi_line=True)
                                _mostrar_sesgo()

                            ui.button("Usar la última ráfaga como reposo", icon="save",
                                      on_click=_calibrar_sesgo).classes("q-mt-sm")

                            def _mostrar_sesgo():
                                """Sesgo vigente y de qué ráfaga salió."""
                                c = cfg.calibracion()
                                dps = np.degrees(c.sesgo_gir)
                                origen = ""
                                if cfg.ruta_calibracion.exists():
                                    origen = json.loads(cfg.ruta_calibracion.read_text(encoding="utf-8")).get("sesgo_gir_origen", "")
                                lbl_sesgo.text = (f"Actual: x {dps[0]:.3f}, y {dps[1]:.3f}, z {dps[2]:.3f} °/s\n"
                                                  + (origen or "sin medir (se usa 0)"))

                            _mostrar_sesgo()

                # ------------------------------------------------ Registro
                with ui.tab_panel(t_registro).classes("p-0"):
                    with ui.card().classes("tarjeta w-full").props("flat bordered"):
                        with ui.row().classes("w-full items-center justify-between"):
                            _seccion("Registro", "article", "mensajes de la boya, la estación y la app")
                            ui.button("Limpiar", icon="delete_sweep", on_click=lambda: registro.clear()).props("flat")
                        registro = ui.log(max_lines=500).classes("w-full h-[32rem] dato")

        # ------------------------------------------------ actualización periódica
        # Último mensaje, resultado y ajustes ya mostrados, para no redibujar sin cambios
        vistos = {"msg": 0, "res": None, "aj": None}
        lbl_servo.bind_text_from(sl_servo, "value", lambda v: f"Posición de prueba: {int(v)}°")
        lbl_dur.bind_text_from(sl_dur, "value", lambda v: f"Duración: {int(v)} s ({v / 60:.1f} min)")
        lbl_ventana.bind_text_from(sl_ventana, "value", lambda v: f"Ventana: {int(v)} s")
        lbl_prueba.bind_text_from(sl_prueba, "value", lambda v: f"Duración de la prueba: {int(v)} s")
        lbl_fs.bind_text_from(sl_fs, "value", lambda v: f"Muestreo: {int(v)} Hz")
        lbl_wifi.bind_text_from(sl_wifi, "value",
                                lambda v: "WiFi de mantenimiento: apagar" if not v else f"WiFi de mantenimiento: {int(v)} min")

        def refrescar():
            """Copia el estado del sistema a la página."""
            e = sis.est

            # encabezado
            lbl_conexion.text = "Conectado" if e.conectado else f"Sin conexión: {e.error_conexion}"
            ico_conexion.props(f"name={'link' if e.conectado else 'link_off'}")
            nivel = e.nivel_prueba if e.nivel_prueba is not None else e.nivel
            badge_nivel.text = NOMBRE_NIVEL[nivel] + (" (prueba)" if e.nivel_prueba is not None else "")
            badge_nivel.props(f"color={COLOR_NIVEL[nivel]}")
            lbl_rafaga.text = (f"Ráfaga en curso: {e.muestras_rafaga} muestras" if e.en_rafaga
                               else ("Procesando…" if e.procesando else ""))

            # progreso de la ráfaga
            if e.en_rafaga:
                esperadas = max(sl_dur.value * cfg.fs_hz, 1)
                progreso.value = min(e.muestras_rafaga / esperadas, 1.0)
                lbl_progreso.text = f"Ráfaga en curso: {e.muestras_rafaga} de ~{int(esperadas)} muestras"
            elif e.procesando:
                progreso.props("indeterminate")
                lbl_progreso.text = "Procesando…"
            else:
                progreso.props(remove="indeterminate")
                progreso.value = 0
                lbl_progreso.text = ""

            # en vivo
            datos = list(e.vivo)
            if datos:
                t_fin = datos[-1][0]
                datos = [d for d in datos if d[0] >= t_fin - sl_ventana.value]
            ver = sel_series.value
            grafica.options["series"][0]["data"] = ([[round(t, 2), round(az, 3)] for t, az, _ in datos]
                                                    if ver in ("ambas", "az") else [])
            grafica.options["series"][1]["data"] = ([[round(t, 2), round(m, 3)] for t, _, m in datos]
                                                    if ver in ("ambas", "mod") else [])
            grafica.update()
            lbl_vivo_vacio.visible = not datos

            # estación
            en = e.enlace
            if en:
                total = en.recibidos + en.perdidos
                enl_rec.text = f"{en.recibidos}"
                enl_per.text = f"{en.perdidos}"
                enl_pct.text = f"{100 * en.perdidos / total:.1f} %" if total else "—"
                enl_ult.text = f"{en.ms_desde_ultimo / 1000:.1f} s"

            aj = e.ajustes_estacion
            if aj is None:
                lbl_servo_guardado.text = lbl_buzzer_guardado.text = "Esperando los ajustes de la estación…"
            elif aj is not vistos["aj"]:
                vistos["aj"] = aj  # ajustes nuevos: se cargan en los campos
                for num, a in zip(num_ang, aj.angulos):
                    num.value = a
                for num, t in zip(num_tono, aj.tonos):
                    num.value = t
                num_cada.value = aj.cada_ms / 1000
                num_pitido.value = aj.pitido_ms
                lbl_servo_guardado.text = "Guardado en la estación: " + " · ".join(
                    f"{NOMBRE_NIVEL[n]} {a}°" for n, a in enumerate(aj.angulos))
                lbl_buzzer_guardado.text = ("Guardado en la estación: " + " · ".join(
                    f"{NOMBRE_NIVEL[n]} {t} Hz" for n, t in zip((1, 2, 3), aj.tonos))
                    + f" · {aj.pitido_ms} ms cada {aj.cada_ms / 1000:g} s")

            # boya
            st = e.ultimo_estado
            lbl_boya_vacio.visible = st is None
            for icono, b in ((st_imu, Bandera.IMU_OK), (st_mag, Bandera.MAG_OK), (st_sd, Bandera.SD_OK), (st_reloj, Bandera.RELOJ_OK),
                             (st_wifi, Bandera.WIFI_ACTIVO), (st_gnss, Bandera.GNSS_FIX), (st_raf, Bandera.RAFAGA)):
                _poner_estado(icono, None if st is None else _bandera(st, b))
            if st is not None:
                hora = (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.hora_unix))
                        if st.hora_unix else "sin hora válida")
                lbl_boya.text = (f"Hora de la boya: {hora}\n"
                                 f"Batería: {'sin medición' if not st.vbat_mv else f'{st.vbat_mv / 1000:.2f} V'}\n"
                                 f"Muestreo: {st.fs_hz} Hz · Ráfaga n.º {st.rafaga}\n"
                                 f"Último comando: {st.ultimo_cmd}"
                                 + (" (RECHAZADO)" if st.banderas & Bandera.CMD_RECHAZO else ""))

            # ThingSpeak
            nb = sis.nube
            estado_ts = ("desactivado" if not nb.activo else
                         "sin probar" if nb.conectado is None else "con internet" if nb.conectado else "SIN INTERNET")
            lbl_ts.text = (f"Estado: {estado_ts} · en cola: {len(nb.pendientes)}\n"
                           f"Último envío: {nb.ultimo_resultado}")
            if enl_ts.props.get("href") != nb.enlace_canal:
                enl_ts.text = f"Ver el canal: {nb.enlace_canal}" if nb.enlace_canal else ""
                enl_ts.props["href"] = nb.enlace_canal
                enl_ts.update()

            # resultados
            kpi_niv.text = NOMBRE_NIVEL[nivel]
            kpi_niv_d.text = "prueba manual" if e.nivel_prueba is not None else (
                "umbrales sin definir" if math.isnan(cfg.h1) or math.isnan(cfg.h2) else "")
            if e.resultados and e.resultados[0] is not vistos["res"]:
                vistos["res"] = r = e.resultados[0]
                o = r.oleaje
                sin_dir = math.isnan(o.direccion)
                kpi_hm0.text = f"{o.hm0:.3f} m"
                kpi_tp.text = f"{o.tp:.2f} s"
                kpi_dir.text = texto_direccion(o.direccion)
                detalle = f"ráfaga {r.rafaga} · {r.hora[11:]}" + ("" if r.confiable else " · NO confiable")
                kpi_hm0_d.text = kpi_tp_d.text = detalle
                kpi_dir_d.text = "sin magnetómetro" if sin_dir else f"viene del {punto_cardinal(o.direccion)[1]}"
                lbl_ultimo.text = (f"Ráfaga {r.rafaga}: Hm0 = {o.hm0:.3f} m · Tp = {o.tp:.2f} s · "
                                   f"θ = {texto_direccion(o.direccion)} · H media = {o.h_media:.3f} m · "
                                   f"T media = {o.t_media:.2f} s ({o.n_olas} olas)"
                                   + ("" if r.confiable else f" · NO confiable ({r.faltantes:.0%} perdido)"))
                serie = espectro.options["series"][0]
                serie["data"] = [[round(float(f), 4), float(s)] for f, s in zip(o.f, o.s_eta)
                                 if o.banda[0] <= f <= o.banda[1]]
                serie["markLine"]["data"] = [{"xAxis": round(1 / o.tp, 4), "name": "fp",
                                              "label": {"formatter": f"fp = {1 / o.tp:.3f} Hz", "position": "end"}}]
                espectro.update()
                tabla.rows = [{"clave": i, "rafaga": x.rafaga, "hora": x.hora, "hm0": f"{x.oleaje.hm0:.3f}",
                               "tp": f"{x.oleaje.tp:.2f}",
                               "dir": texto_direccion(x.oleaje.direccion),
                               "olas": x.oleaje.n_olas, "hmed": f"{x.oleaje.h_media:.3f}",
                               "h13": f"{x.oleaje.h_tercio:.3f}", "tmed": f"{x.oleaje.t_media:.2f}",
                               "falt": f"{x.faltantes:.0%}", "nivel": NOMBRE_NIVEL[x.nivel],
                               "archivo": Path(x.archivo).name} for i, x in enumerate(e.resultados)]
                tabla.update()
                _refrescar_csv()

            # registro
            for n, linea in list(e.mensajes):
                if n > vistos["msg"]:
                    registro.push(linea)
                    vistos["msg"] = n

        refrescar()  # la página se abre ya con el estado actual
        ui.timer(0.5, refrescar)
