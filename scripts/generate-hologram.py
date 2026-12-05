"""Holograma do topo do README: um orbe de energia em wireframe projetado por um emissor.

Gera assets/hologram-{dark,light}.svg (1040x300). Só biblioteca padrão.
O orbe é uma icosfera (42 vértices) girando em volta do seu eixo de simetria 5: a forma se repete
a cada 72 graus, então 24 quadros fazem um giro contínuo sem pulo e o arquivo fica pequeno.

Uso: python scripts/generate-hologram.py
"""

from __future__ import annotations

import math
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib.palette import FONT, THEMES  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
W, H = 1040, 300
ORB = {"x": 572, "y": 148, "r": 78}
FRAMES = 24
SPIN = 2.4  # segundos por 72 graus
TILT = math.radians(16)
CAMERA = 4.2  # distância da câmera, em raios
BASE_Y = 262


def icosphere() -> tuple[list[tuple[float, float, float]], list[tuple[int, int]]]:
    """Icosaedro subdividido uma vez, com um vértice no eixo Y (eixo de simetria 5)."""
    phi = (1 + 5 ** 0.5) / 2
    raw = [
        (-1, phi, 0), (1, phi, 0), (-1, -phi, 0), (1, -phi, 0),
        (0, -1, phi), (0, 1, phi), (0, -1, -phi), (0, 1, -phi),
        (phi, 0, -1), (phi, 0, 1), (-phi, 0, -1), (-phi, 0, 1),
    ]
    faces = [
        (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
        (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
        (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
        (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
    ]

    def unit(v):
        n = math.sqrt(sum(c * c for c in v))
        return tuple(c / n for c in v)

    verts = [unit(v) for v in raw]
    # Leva o vértice 0 para o polo (0, 1, 0): gira em volta do eixo perpendicular aos dois.
    a = verts[0]
    axis = unit((a[2], 0.0, -a[0]))  # a x (0,1,0), normalizado
    angle = math.acos(max(-1.0, min(1.0, a[1])))

    def rotate(v, k, t):
        c, s = math.cos(t), math.sin(t)
        dot = sum(v[i] * k[i] for i in range(3))
        cross = (k[1] * v[2] - k[2] * v[1], k[2] * v[0] - k[0] * v[2], k[0] * v[1] - k[1] * v[0])
        return tuple(v[i] * c + cross[i] * s + k[i] * dot * (1 - c) for i in range(3))

    verts = [rotate(v, axis, -angle) for v in verts]
    if verts[0][1] < 0.99:  # sentido errado: gira para o outro lado
        verts = [rotate(v, axis, 2 * angle) for v in verts]

    cache: dict[tuple[int, int], int] = {}

    def midpoint(i, j):
        key = (min(i, j), max(i, j))
        if key not in cache:
            m = unit(tuple((verts[i][c] + verts[j][c]) / 2 for c in range(3)))
            verts.append(m)
            cache[key] = len(verts) - 1
        return cache[key]

    edges: set[tuple[int, int]] = set()
    for i, j, k in faces:
        a_, b_, c_ = midpoint(i, j), midpoint(j, k), midpoint(k, i)
        for tri in ((i, a_, c_), (j, b_, a_), (k, c_, b_), (a_, b_, c_)):
            for p, q in ((tri[0], tri[1]), (tri[1], tri[2]), (tri[2], tri[0])):
                edges.add((min(p, q), max(p, q)))
    return verts, sorted(edges)


def project(v, yaw):
    x, y, z = v
    # gira no eixo Y (o giro) e inclina no eixo X (para ver o topo)
    x, z = x * math.cos(yaw) + z * math.sin(yaw), -x * math.sin(yaw) + z * math.cos(yaw)
    y, z = y * math.cos(TILT) - z * math.sin(TILT), y * math.sin(TILT) + z * math.cos(TILT)
    scale = CAMERA / (CAMERA - z)
    return ORB["x"] + x * ORB["r"] * scale, ORB["y"] - y * ORB["r"] * scale, z


def num(value: float) -> str:
    text = f"{value:.1f}"
    return text[:-2] if text.endswith(".0") else text


def frames() -> tuple[list[str], list[str], list[str]]:
    verts, edges = icosphere()
    front, back, nodes = [], [], []
    for f in range(FRAMES):
        yaw = math.radians(72) * f / FRAMES
        pts = [project(v, yaw) for v in verts]
        d_front, d_back = [], []
        for i, j in edges:
            (x1, y1, z1), (x2, y2, z2) = pts[i], pts[j]
            seg = f"M{num(x1)} {num(y1)}L{num(x2)} {num(y2)}"
            (d_front if (z1 + z2) / 2 >= -0.05 else d_back).append(seg)
        front.append("".join(d_front))
        back.append("".join(d_back))
        # nós só na frente, como pontos (traço zero com ponta redonda)
        nodes.append("".join(f"M{num(x)} {num(y)}h0" for x, y, z in pts if z > 0.35))
    return front, back, nodes


def build(theme: str) -> str:
    pal = THEMES[theme]
    dark = theme == "dark"
    front, back, nodes = frames()
    ox, oy, r = ORB["x"], ORB["y"], ORB["r"]
    glow = 0.9 if dark else 0.35
    spin = f'dur="{SPIN}s" repeatCount="indefinite" calcMode="discrete"'

    def anim(values: list[str]) -> str:
        return f'<animate attributeName="d" {spin} values="{";".join(values)}"/>'

    # Faixa de glitch: a cada 6 s o holograma treme e se separa em ciano/rosa por um instante.
    glitch_times = "0;0.88;0.9;0.92;0.94;0.96;1"
    shake = (
        f'<animateTransform attributeName="transform" type="translate" dur="6s" repeatCount="indefinite" '
        f'keyTimes="{glitch_times}" values="0 0;0 0;-5 0;4 1;-2 0;0 0;0 0" calcMode="discrete"/>'
    )
    split = f'<animate attributeName="opacity" dur="6s" repeatCount="indefinite" keyTimes="{glitch_times}" values="0;0;0.75;0.4;0.7;0;0" calcMode="discrete"/>'

    meters = []
    for row, (label, values, dur) in enumerate(
        (("SIGNAL", "118;150;132;146;118", "5s"), ("SYNC", "90;140;156;120;90", "6.5s"), ("FOCUS", "140;104;150;128;140", "4.2s"))
    ):
        y = 118 + row * 34
        meters.append(
            f'<text x="808" y="{y}" font-size="10" letter-spacing="2" fill="{pal["muted"]}">{label}</text>'
            f'<rect x="868" y="{y - 7}" width="156" height="5" rx="2.5" fill="{pal["dim"]}" fill-opacity="0.25"/>'
            f'<rect x="868" y="{y - 7}" width="120" height="5" rx="2.5" fill="{pal["cyan"]}">'
            f'<animate attributeName="width" dur="{dur}" repeatCount="indefinite" values="{values}" '
            f'calcMode="spline" keySplines="0.4 0 0.2 1;0.4 0 0.2 1;0.4 0 0.2 1;0.4 0 0.2 1"/></rect>'
        )

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="{W}" height="{H}" '
        f'viewBox="0 0 {W} {H}" font-family="{FONT}" role="img" aria-label="Bruno Piter — Full Stack">',
        "<defs>",
        f'<radialGradient id="core" cx="50%" cy="50%" r="50%"><stop offset="0" stop-color="{pal["cyan"]}" stop-opacity="{0.5 if dark else 0.22}"/>'
        f'<stop offset="0.55" stop-color="{pal["violet_deep"]}" stop-opacity="{0.18 if dark else 0.08}"/><stop offset="1" stop-color="{pal["violet_deep"]}" stop-opacity="0"/></radialGradient>',
        f'<linearGradient id="beam" x1="0" y1="1" x2="0" y2="0"><stop offset="0" stop-color="{pal["cyan"]}" stop-opacity="{0.34 if dark else 0.2}"/>'
        f'<stop offset="1" stop-color="{pal["cyan"]}" stop-opacity="0"/></linearGradient>',
        f'<linearGradient id="scan" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{pal["cyan"]}" stop-opacity="0"/>'
        f'<stop offset="0.5" stop-color="{pal["cyan"]}" stop-opacity="{0.35 if dark else 0.18}"/><stop offset="1" stop-color="{pal["cyan"]}" stop-opacity="0"/></linearGradient>',
        f'<pattern id="lines" width="4" height="3" patternUnits="userSpaceOnUse"><rect width="4" height="1" fill="{pal["bg"]}" fill-opacity="{0.55 if dark else 0.4}"/></pattern>',
        f'<filter id="glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="2.2"/></filter>',
        f'<clipPath id="holo"><circle cx="{ox}" cy="{oy}" r="{r + 40}"/></clipPath>',
        '<clipPath id="type"><rect x="30" y="80" width="0" height="140">'
        '<animate attributeName="width" begin="0.2s" dur="1.6s" values="0;420" fill="freeze" calcMode="spline" keySplines="0.3 0 0.2 1"/></rect></clipPath>',
        f'<path id="orb-front" fill="none" stroke-linecap="round">{anim(front)}</path>',
        "</defs>",
        f'<rect width="{W}" height="{H}" rx="18" fill="{pal["bg"]}"/>',
        f'<rect x="1.5" y="1.5" width="{W - 3}" height="{H - 3}" rx="16.5" fill="none" stroke="{pal["stroke"]}" stroke-width="1.5"/>',
        # cabeçalho, no mesmo desenho do VISUAL.MAP
        f'<text x="22" y="31" font-size="11" letter-spacing="1.5" fill="{pal["cyan"]}">HOLO.LINK</text>',
        f'<text x="{W / 2:.0f}" y="32" text-anchor="middle" font-size="12" fill="{pal["muted"]}">bruno-piter :: projection</text>',
        f'<circle cx="{W - 58}" cy="27" r="3.5" fill="{pal["live"]}"><animate attributeName="opacity" dur="1.6s" repeatCount="indefinite" values="1;0.25;1"/></circle>',
        f'<text x="{W - 18}" y="31" text-anchor="end" font-size="11" fill="{pal["live"]}">LIVE</text>',
        f'<line x1="14" y1="46" x2="{W - 14}" y2="46" stroke="{pal["frame"]}"/>',
        # texto à esquerda, revelado como digitação
        '<g clip-path="url(#type)">',
        f'<g>{shake}',
        f'<text x="36" y="132" font-size="40" font-weight="700" letter-spacing="4" fill="{pal["text"]}">BRUNO PITER</text>',
        "</g>",
        f'<text x="38" y="164" font-size="12.5" letter-spacing="1.2" fill="{pal["cyan"]}">FULL STACK · REACT / NEXT.JS · .NET · PYTHON</text>',
        f'<text x="38" y="188" font-size="11" letter-spacing="1" fill="{pal["muted"]}">Rio de Janeiro · BR  ·  UI/UX for real use</text>',
        "</g>",
        f'<rect x="36" y="206" width="9" height="15" fill="{pal["cyan"]}"><animate attributeName="opacity" dur="1s" repeatCount="indefinite" values="1;1;0;0" keyTimes="0;0.5;0.5;1" calcMode="discrete"/></rect>',
        # emissor e cone de luz
        f'<polygon points="{ox - 54},{BASE_Y} {ox + 54},{BASE_Y} {ox + r + 18},{oy + 18} {ox - r - 18},{oy + 18}" fill="url(#beam)">'
        '<animate attributeName="opacity" dur="3.2s" repeatCount="indefinite" values="0.85;1;0.7;1;0.85"/></polygon>',
        f'<ellipse cx="{ox}" cy="{BASE_Y}" rx="64" ry="9" fill="{pal["panel"]}" stroke="{pal["cyan"]}" stroke-width="1.4"/>',
        f'<ellipse cx="{ox}" cy="{BASE_Y}" rx="40" ry="5" fill="none" stroke="{pal["cyan"]}" stroke-opacity="0.5"/>',
    ]
    for delay in (0, 1, 2):
        parts.append(
            f'<ellipse cx="{ox}" cy="{BASE_Y}" rx="40" ry="5" fill="none" stroke="{pal["cyan"]}" stroke-width="1">'
            f'<animate attributeName="rx" begin="{delay}s" dur="3s" repeatCount="indefinite" values="40;96"/>'
            f'<animate attributeName="ry" begin="{delay}s" dur="3s" repeatCount="indefinite" values="5;13"/>'
            f'<animate attributeName="stroke-opacity" begin="{delay}s" dur="3s" repeatCount="indefinite" values="0.7;0"/></ellipse>'
        )
    parts += [
        # o orbe
        f'<g clip-path="url(#holo)">',
        f'<g>{shake}',
        f'<circle cx="{ox}" cy="{oy}" r="{r * 0.9:.0f}" fill="url(#core)"><animate attributeName="r" dur="2.4s" repeatCount="indefinite" values="{r * 0.84:.0f};{r * 0.94:.0f};{r * 0.84:.0f}"/></circle>',
        f'<path fill="none" stroke="{pal["violet"]}" stroke-opacity="{0.32 if dark else 0.4}" stroke-width="0.8">{anim(back)}</path>',
        f'<use href="#orb-front" xlink:href="#orb-front" stroke="{pal["cyan"]}" stroke-width="3" stroke-opacity="{glow * 0.6:.2f}" filter="url(#glow)"/>',
        f'<use href="#orb-front" xlink:href="#orb-front" stroke="{pal["cyan"]}" stroke-width="1.25"/>',
        f'<path fill="none" stroke="{pal["text"]}" stroke-width="3.2" stroke-linecap="round">{anim(nodes)}</path>',
        # separação de cor no glitch
        f'<use href="#orb-front" xlink:href="#orb-front" stroke="{pal["pink"]}" stroke-width="1.2" opacity="0" transform="translate(-4 0)">{split}</use>',
        f'<use href="#orb-front" xlink:href="#orb-front" stroke="{pal["cyan"]}" stroke-width="1.2" opacity="0" transform="translate(4 1)">{split}</use>',
        # anéis: elipses fixas com tracejado andando, o que dá a ideia de giro
        f'<ellipse cx="{ox}" cy="{oy + 6}" rx="{r + 30}" ry="22" transform="rotate(-10 {ox} {oy})" fill="none" stroke="{pal["violet"]}" '
        f'stroke-width="1.2" stroke-dasharray="3 9" stroke-opacity="0.85"><animate attributeName="stroke-dashoffset" dur="3s" repeatCount="indefinite" values="0;-48"/></ellipse>',
        f'<ellipse cx="{ox}" cy="{oy}" rx="{r + 16}" ry="44" transform="rotate(24 {ox} {oy})" fill="none" stroke="{pal["cyan"]}" '
        f'stroke-width="1" stroke-dasharray="14 10 2 10" stroke-opacity="0.6"><animate attributeName="stroke-dashoffset" dur="4.6s" repeatCount="indefinite" values="0;72"/></ellipse>',
    ]
    for i, (dur, ry, rot) in enumerate(((4.6, 22, -10), (3.4, 44, 24), (5.8, 30, -38))):
        orbit = (
            f'M{ox - r - 30} {oy}a{r + 30} {ry} 0 1 0 {2 * (r + 30)} 0a{r + 30} {ry} 0 1 0 {-2 * (r + 30)} 0'
        )
        parts.append(
            f'<g transform="rotate({rot} {ox} {oy})"><circle r="{2.6 - i * 0.5:.1f}" fill="{pal["text"] if i == 0 else pal["cyan"]}">'
            f'<animateMotion dur="{dur}s" repeatCount="indefinite" path="{orbit}"/></circle></g>'
        )
    parts += [
        # faixa de varredura descendo pelo orbe + linhas de TV por cima
        f'<rect x="{ox - r - 40}" y="{oy - r - 40}" width="{2 * r + 80}" height="26" fill="url(#scan)">'
        f'<animate attributeName="y" dur="2.8s" repeatCount="indefinite" values="{oy - r - 40};{oy + r + 14}"/></rect>',
        f'<rect x="{ox - r - 40}" y="{oy - r - 40}" width="{2 * r + 80}" height="{2 * r + 80}" fill="url(#lines)"/>',
        "</g>",
        "</g>",
        # leituras à direita
        f'<text x="808" y="84" font-size="11" letter-spacing="1.5" fill="{pal["cyan"]}">PROJECTION</text>',
        *meters,
        f'<text x="808" y="232" font-size="10" letter-spacing="1" fill="{pal["dim"]}">ICOSPHERE-42 · 72° LOCK</text>',
        f'<text x="808" y="250" font-size="10" letter-spacing="1" fill="{pal["dim"]}">emitter: github.com/Bruno-Piter</text>',
        "</svg>",
    ]
    return "".join(parts)


def main() -> None:
    for theme in ("dark", "light"):
        out = ROOT / "assets" / f"hologram-{theme}.svg"
        svg = build(theme)
        out.write_text(svg, encoding="utf-8")
        print(f"{out.relative_to(ROOT)}: {len(svg.encode()) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
