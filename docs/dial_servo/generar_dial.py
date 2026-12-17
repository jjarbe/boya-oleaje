"""Genera el dial imprimible del banderín (servo) de la estación: dial_servo.svg y su espejo.

Uso (desde la raíz del repositorio):
    python docs/dial_servo/generar_dial.py                       # umbrales de app/config.toml
    python docs/dial_servo/generar_dial.py --h1 0.08 --h2 0.15   # otros umbrales
    python docs/dial_servo/generar_dial.py --angulos 180 135 90 45
Luego, para PDF o PNG:  inkscape dial_servo.svg --export-type=pdf

Las medidas del SVG están en milímetros: imprimir al 100 % (sin "ajustar a la página")
y comprobar con la barra de 50 mm.
Los ángulos por defecto son los que la estación tiene guardados (línea K del 2026-12-17):
Sin datos 180°, Verde 135°, Amarillo 90°, Rojo 45°.
"""

from __future__ import annotations

import argparse
import math
import tomllib
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
SALIDA = Path(__file__).resolve().parent

NIVELES = [  # nombre, título, color, color claro
    ("Sin datos", "SIN DATOS", "#7d8590", "#e6e8eb"),
    ("Verde", "CALMA", "#1f9d55", "#d9f2e3"),
    ("Amarillo", "PRECAUCIÓN", "#e0a800", "#fdf1cc"),
    ("Rojo", "PELIGRO", "#d33a2c", "#fadcd8"),
]
TINTA = "#1d2733"


def coma(x: float, dec: int = 2) -> str:
    return f"{x:.{dec}f}".replace(".", ",")


def punto(cx, cy, r, ang_servo, espejo):
    """Ángulo del servo (0–180°) -> punto en el papel. 0° a la derecha, 180° a la izquierda
    (o al revés con espejo), siempre por arriba del eje."""
    a = math.radians(180 - ang_servo if espejo else ang_servo)
    return cx + r * math.cos(a), cy - r * math.sin(a)


def sector(cx, cy, r1, r2, a1, a2, espejo, **attrs):
    p1 = punto(cx, cy, r2, a1, espejo)
    p2 = punto(cx, cy, r2, a2, espejo)
    p3 = punto(cx, cy, r1, a2, espejo)
    p4 = punto(cx, cy, r1, a1, espejo)
    grande = 1 if abs(a2 - a1) > 180 else 0
    # en el papel el sentido de barrido depende del espejo
    s_ext = 0 if not espejo else 1
    s_int = 1 - s_ext
    d = (f"M{p1[0]:.2f},{p1[1]:.2f} A{r2},{r2} 0 {grande} {s_ext} {p2[0]:.2f},{p2[1]:.2f} "
         f"L{p3[0]:.2f},{p3[1]:.2f} A{r1},{r1} 0 {grande} {s_int} {p4[0]:.2f},{p4[1]:.2f} Z")
    return f'<path d="{d}" {_attrs(attrs)}/>'


def _attrs(a):
    return " ".join(f'{k.replace("_", "-")}="{v}"' for k, v in a.items())


def olas(x, y, nivel, color):
    """Icono de oleaje: más alto y con más crestas según el nivel (1–3)."""
    amp = {1: 1.0, 2: 2.2, 3: 3.6}[nivel]
    ancho = 13.0
    out = []
    for fila in range(2):
        yy = y + fila * (amp + 2.4) - amp / 2
        d = f"M{x - ancho / 2:.2f},{yy:.2f}"
        n = 3
        paso = ancho / n
        for _ in range(n):
            d += f" q{paso / 4:.2f},{-amp * 1.6:.2f} {paso / 2:.2f},0 t{paso / 2:.2f},0"
        out.append(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="{1.1 if fila == 0 else 0.8}" '
                   f'stroke-linecap="round" opacity="{1 if fila == 0 else 0.55}"/>')
    if nivel == 3:  # espuma en la cresta
        out.append(f'<circle cx="{x - 3.5:.2f}" cy="{y - amp * 1.3:.2f}" r="0.7" fill="{color}"/>')
        out.append(f'<circle cx="{x + 1.0:.2f}" cy="{y - amp * 1.5:.2f}" r="0.55" fill="{color}"/>')
    return "\n".join(out)


def sin_senal(x, y, color):
    """Icono de 'sin datos': antena con ondas tachadas."""
    return (f'<g stroke="{color}" fill="none" stroke-width="1" stroke-linecap="round">'
            f'<line x1="{x}" y1="{y + 4}" x2="{x}" y2="{y - 1}"/>'
            f'<path d="M{x - 3},{y - 3} a4,4 0 0 1 6,0"/><path d="M{x - 5},{y - 5} a7,7 0 0 1 10,0"/>'
            f'<line x1="{x - 6}" y1="{y + 3}" x2="{x + 6}" y2="{y - 7}" stroke-width="1.3"/></g>')


def banderin(cx, cy, r, ang, espejo, color):
    """Banderín en la punta: asta radial y paño triangular."""
    base = punto(cx, cy, r, ang, espejo)
    tope = punto(cx, cy, r + 9, ang, espejo)
    # paño perpendicular al asta, hacia el lado de ángulos crecientes en el papel
    ux, uy = (tope[0] - base[0]) / 9, (tope[1] - base[1]) / 9
    nx, ny = -uy, ux  # perpendicular
    if espejo:
        nx, ny = -nx, -ny
    p1 = tope
    p2 = (tope[0] - ux * 3.2 + nx * 5.5, tope[1] - uy * 3.2 + ny * 5.5)
    p3 = (tope[0] - ux * 6.0, tope[1] - uy * 6.0)
    return (f'<line x1="{base[0]:.2f}" y1="{base[1]:.2f}" x2="{tope[0]:.2f}" y2="{tope[1]:.2f}" '
            f'stroke="{TINTA}" stroke-width="0.7" stroke-linecap="round"/>'
            f'<path d="M{p1[0]:.2f},{p1[1]:.2f} L{p2[0]:.2f},{p2[1]:.2f} L{p3[0]:.2f},{p3[1]:.2f} Z" '
            f'fill="{color}" stroke="{TINTA}" stroke-width="0.35" stroke-linejoin="round"/>')


def dial(angulos, h1, h2, tonos, cada_ms, pitido_ms, espejo=False) -> str:
    W, H = 210, 297
    cx, cy = 105, 128
    R_INT, R_EXT = 24, 64
    fuente = "DejaVu Sans, Ubuntu, Arial, sans-serif"
    e = []
    e.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}mm" height="{H}mm" viewBox="0 0 {W} {H}" '
             f'font-family="{fuente}">')
    e.append(f'<rect width="{W}" height="{H}" fill="white"/>')

    # ---- título
    e.append(f'<text x="{W / 2}" y="24" text-anchor="middle" font-size="9" font-weight="700" fill="{TINTA}">'
             f'Nivel de alerta del oleaje</text>')
    e.append(f'<text x="{W / 2}" y="31" text-anchor="middle" font-size="4" fill="{TINTA}" opacity="0.7">'
             f'Boya direccional de oleaje · banderín de la estación</text>')

    # ---- línea de corte y fondo del dial
    rc = R_EXT + 22
    e.append(f'<path d="M{cx - rc},{cy + 14} L{cx - rc},{cy} A{rc},{rc} 0 0 1 {cx + rc},{cy} L{cx + rc},{cy + 14} Z" '
             f'fill="#f7f9fb" stroke="{TINTA}" stroke-width="0.3" stroke-dasharray="2,1.5"/>')
    e.append(f'<text x="{cx + rc - 1}" y="{cy + 12.5}" text-anchor="end" font-size="2.6" fill="{TINTA}" '
             f'opacity="0.6">✂ cortar por la línea</text>')

    # ---- línea base (debajo de los sectores)
    e.append(f'<line x1="{cx - R_EXT - 6}" y1="{cy}" x2="{cx + R_EXT + 6}" y2="{cy}" stroke="{TINTA}" '
             f'stroke-width="0.4"/>')
    # ---- sectores: límites a mitad de camino entre ángulos calibrados
    orden = sorted(range(4), key=lambda n: angulos[n])
    limites = []
    for i, n in enumerate(orden):
        a1 = 0 if i == 0 else (angulos[orden[i - 1]] + angulos[n]) / 2
        a2 = 180 if i == 3 else (angulos[n] + angulos[orden[i + 1]]) / 2
        limites.append((n, a1, a2))
    for n, a1, a2 in limites:
        _, _, color, claro = NIVELES[n]
        e.append(sector(cx, cy, R_INT, R_EXT, a1, a2, espejo, fill=claro, stroke="white", stroke_width=0.8))
        e.append(sector(cx, cy, R_EXT - 7, R_EXT, a1, a2, espejo, fill=color, stroke="white", stroke_width=0.8))
    # ---- marcas cada 5° y 15°
    for a in range(0, 181, 5):
        largo = 3.2 if a % 15 == 0 else 1.6
        p1 = punto(cx, cy, R_EXT + 0.8, a, espejo)
        p2 = punto(cx, cy, R_EXT + 0.8 + largo, a, espejo)
        e.append(f'<line x1="{p1[0]:.2f}" y1="{p1[1]:.2f}" x2="{p2[0]:.2f}" y2="{p2[1]:.2f}" '
                 f'stroke="{TINTA}" stroke-width="{0.45 if a % 15 == 0 else 0.25}"/>')
    for a in (0, 180):
        p = punto(cx, cy, R_EXT + 12, a, espejo)
        e.append(f'<text x="{p[0]:.2f}" y="{p[1] + 4.5:.2f}" text-anchor="middle" font-size="3" fill="{TINTA}" '
                 f'opacity="0.6">{a}°</text>')

    # ---- iconos, nombres y rangos dentro de cada sector
    rangos = {0: "sin señal", 1: f"Hm0 < {coma(h1)} m", 2: f"{coma(h1)} – {coma(h2)} m", 3: f"Hm0 ≥ {coma(h2)} m"}
    for n, a1, a2 in limites:
        _, titulo, color, _ = NIVELES[n]
        am = angulos[n]
        ix, iy = punto(cx, cy, 44, am, espejo)
        tx, ty = punto(cx, cy, 36, am, espejo)
        if min(am, 180 - am) < 20:  # sector pegado a la base: icono y texto debajo de ella
            ix, iy = punto(cx, cy, 44, (a1 + a2) / 2, espejo)
            iy = cy - 6
            tx, ty = ix, cy + 1.5
        e.append(sin_senal(ix, iy - 2, color) if n == 0 else olas(ix, iy - 3, n, color))
        fs_t = 3.4 if n else 2.9
        e.append(f'<text x="{tx:.2f}" y="{ty + 3:.2f}" text-anchor="middle" font-size="{fs_t}" font-weight="700" '
                 f'fill="{color}">{titulo}</text>')
        e.append(f'<text x="{tx:.2f}" y="{ty + 6.6:.2f}" text-anchor="middle" font-size="2.5" fill="{TINTA}">'
                 f'{rangos[n]}</text>')
        # posición calibrada: banderín, muesca y ángulo
        e.append(banderin(cx, cy, R_EXT + 4.5, am, espejo, color))
        m1 = punto(cx, cy, R_EXT - 7, am, espejo)
        m2 = punto(cx, cy, R_EXT, am, espejo)
        e.append(f'<line x1="{m1[0]:.2f}" y1="{m1[1]:.2f}" x2="{m2[0]:.2f}" y2="{m2[1]:.2f}" '
                 f'stroke="white" stroke-width="1.1"/>')
        lx, ly = punto(cx, cy, R_EXT - 3.5, am, espejo)
        e.append(f'<circle cx="{lx:.2f}" cy="{ly:.2f}" r="3.1" fill="white" stroke="{color}" stroke-width="0.5"/>')
        e.append(f'<text x="{lx:.2f}" y="{ly + 1.05:.2f}" text-anchor="middle" font-size="2.5" font-weight="700" '
                 f'fill="{TINTA}">{am}°</text>')

    # ---- eje del servo
    e.append(f'<circle cx="{cx}" cy="{cy}" r="7" fill="white" stroke="{TINTA}" stroke-width="0.6"/>')
    e.append(f'<circle cx="{cx}" cy="{cy}" r="2.6" fill="none" stroke="{TINTA}" stroke-width="0.4" '
             f'stroke-dasharray="0.8,0.6"/>')
    e.append(f'<line x1="{cx - 4}" y1="{cy}" x2="{cx + 4}" y2="{cy}" stroke="{TINTA}" stroke-width="0.3"/>')
    e.append(f'<line x1="{cx}" y1="{cy - 4}" x2="{cx}" y2="{cy + 4}" stroke="{TINTA}" stroke-width="0.3"/>')
    e.append(f'<text x="{cx}" y="{cy + 10.5}" text-anchor="middle" font-size="2.6" fill="{TINTA}" opacity="0.7">'
             f'eje del servo (perforar)</text>')

    # ---- leyenda
    y0 = 166
    e.append(f'<text x="22" y="{y0}" font-size="4.2" font-weight="700" fill="{TINTA}">Qué indica cada posición</text>')
    filas = [(3, f"Hm0 ≥ {coma(h2)} m", f"olas regulares de H ≥ {coma(h2 / math.sqrt(2))} m", tonos[2]),
             (2, f"{coma(h1)} m ≤ Hm0 < {coma(h2)} m", f"H entre {coma(h1 / math.sqrt(2))} y {coma(h2 / math.sqrt(2))} m",
              tonos[1]),
             (1, f"Hm0 < {coma(h1)} m", f"H < {coma(h1 / math.sqrt(2))} m", tonos[0]),
             (0, "sin datos de la boya o del PC", "falla segura: se queda quieto y en silencio", 0)]
    for i, (n, rango, equiv, tono) in enumerate(filas):
        y = y0 + 7 + i * 13
        _, titulo, color, claro = NIVELES[n]
        e.append(f'<rect x="20" y="{y}" width="170" height="11" rx="2.2" fill="{claro}"/>')
        e.append(f'<rect x="20" y="{y}" width="3" height="11" rx="1" fill="{color}"/>')
        # banderín pequeño de la leyenda
        e.append(f'<line x1="28" y1="{y + 9.5}" x2="28" y2="{y + 1.8}" stroke="{TINTA}" stroke-width="0.6"/>'
                 f'<path d="M28,{y + 1.8} L34,{y + 3.6} L28,{y + 5.4} Z" fill="{color}" stroke="{TINTA}" '
                 f'stroke-width="0.3"/>')
        e.append(f'<text x="38" y="{y + 4.6}" font-size="3.4" font-weight="700" fill="{color}">{titulo}</text>')
        e.append(f'<text x="38" y="{y + 8.8}" font-size="2.6" fill="{TINTA}">{NIVELES[n][0]} · '
                 f'banderín a {angulos[n]}°</text>')
        e.append(f'<text x="92" y="{y + 4.6}" font-size="3.1" font-weight="700" fill="{TINTA}">{rango}</text>')
        e.append(f'<text x="92" y="{y + 8.8}" font-size="2.5" fill="{TINTA}" opacity="0.75">{equiv}</text>')
        sonido = f"♪ {tono} Hz" if tono else "silencio"
        e.append(f'<text x="186" y="{y + 6.8}" text-anchor="end" font-size="3" fill="{TINTA}">{sonido}</text>')

    yn = y0 + 7 + 4 * 13 + 5
    notas = [f"El buzzer da un pitido de {pitido_ms} ms cada {coma(cada_ms / 1000, 0 if cada_ms % 1000 == 0 else 1)} s "
             f"con el tono del nivel.",
             "Hm0 = 4·√m0, altura significante espectral de la última ráfaga. Para olas regulares Hm0 ≈ 1,41·H.",
             "El nivel se actualiza al terminar de procesar cada ráfaga; los umbrales se cambian en la app "
             "(Estación → Umbrales de alerta).",
             "Si los umbrales o los ángulos cambian, volver a generar con docs/dial_servo/generar_dial.py."]
    for i, t in enumerate(notas):
        e.append(f'<text x="22" y="{yn + i * 4.6}" font-size="2.6" fill="{TINTA}" opacity="0.8">{t}</text>')

    # ---- barra de escala
    yb = 284
    e.append(f'<line x1="22" y1="{yb}" x2="72" y2="{yb}" stroke="{TINTA}" stroke-width="0.6"/>')
    for x in (22, 72):
        e.append(f'<line x1="{x}" y1="{yb - 1.5}" x2="{x}" y2="{yb + 1.5}" stroke="{TINTA}" stroke-width="0.6"/>')
    e.append(f'<text x="76" y="{yb + 1}" font-size="2.6" fill="{TINTA}">50 mm: imprimir al 100 % y comprobar '
             f'con una regla</text>')
    e.append(f'<text x="188" y="{yb + 1}" text-anchor="end" font-size="2.4" fill="{TINTA}" opacity="0.6">'
             f'{"vista espejo" if espejo else "0° a la derecha"}</text>')
    e.append("</svg>")
    return "\n".join(e)


def _escapar_textos(svg: str) -> str:
    """Escapa < y > dentro de los <text> (rangos como 'Hm0 < 0,05 m')."""
    import re
    return re.sub(r"(<text[^>]*>)(.*?)(</text>)",
                  lambda m: m.group(1) + m.group(2).replace("&", "&amp;").replace("<", "&lt;")
                  .replace(">", "&gt;") + m.group(3), svg)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--h1", type=float)
    ap.add_argument("--h2", type=float)
    ap.add_argument("--angulos", type=int, nargs=4, default=[180, 135, 90, 45],
                    help="Sin datos, Verde, Amarillo, Rojo (°)")
    ap.add_argument("--tonos", type=int, nargs=3, default=[1000, 1500, 2500], help="Verde, Amarillo, Rojo (Hz)")
    ap.add_argument("--cada_ms", type=int, default=3000)
    ap.add_argument("--pitido_ms", type=int, default=370)
    a = ap.parse_args()
    h1, h2 = a.h1, a.h2
    if h1 is None or h2 is None:
        cfg = RAIZ / "app" / "config.toml"
        al = tomllib.loads(cfg.read_text()).get("alerta", {}) if cfg.exists() else {}
        h1 = al.get("h1", math.nan) if h1 is None else h1
        h2 = al.get("h2", math.nan) if h2 is None else h2
    if not (0 < h1 < h2):
        raise SystemExit(f"Umbrales no válidos (H1 = {h1}, H2 = {h2}): fíjelos en la app o con --h1 --h2")
    for espejo, nombre in ((False, "dial_servo.svg"), (True, "dial_servo_espejo.svg")):
        (SALIDA / nombre).write_text(_escapar_textos(dial(a.angulos, h1, h2, a.tonos, a.cada_ms, a.pitido_ms, espejo)),
                                     encoding="utf-8")
        print("Escrito", SALIDA / nombre)


if __name__ == "__main__":
    main()
