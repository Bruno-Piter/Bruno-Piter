#!/usr/bin/env python3
"""Gera o cartão animado do perfil: Fran segurando o cartão de aventureira, React, C# e floco de neve.

Saída: assets/visual-dark.svg e assets/visual-light.svg
Arte de origem: assets/fran-cutout.png (sai de scripts/cutout-fran.py)

Uso:
  python scripts/generate-banner.py                      # estilo e colunas padrão
  python scripts/generate-banner.py --style led --cols 160
  python scripts/generate-banner.py --compare            # só a folha de prévias, sem gravar SVG
"""

from __future__ import annotations

import argparse
import math
import os
import re
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy.optimize import linear_sum_assignment

from lib.dots import Cells, floyd_steinberg, kmeans_colors, load_cells, thin_by_fade
from lib.palette import FONT, THEMES, hex_rgb, rgb_hex

ROOT = Path(__file__).resolve().parents[1]
ART = ROOT / "assets" / "fran-cutout.png"
ICONS = ROOT / "assets" / "icons"
OUT_DARK = ROOT / "assets" / "visual-dark.svg"
OUT_LIGHT = ROOT / "assets" / "visual-light.svg"
PREVIEW = Path(os.environ.get("TEMP", ".")) / "banner-previews"

W, H = 1040, 700
STYLE = "led"
COLS = 160
TRAVELLERS = 640
GROUPS = 64
DUR = 14.2
# Fran 3.0s, transição 1.3s, cada ícone 2.0s
MARKS = [0.0, 3.0, 4.3, 6.3, 7.6, 9.6, 10.9, 12.9, 14.2]
LOGO_SPAN = 0.74
DRIFT = 0.42
NOISE = 6.0
SEED = 7
LED_COLORS = 14
# LED: quadrados encostados (um fio de sobra tapa a costura); com folga, o navegador
# arredonda a folga para 0 ou 1px e aparece uma grade (moiré) na escala do README
LED_DOT = float(os.environ.get("LED_DOT", "1.04"))
LED_EDGES = os.environ.get("LED_EDGES", "crispEdges")
STYLES = ("glow", "duo", "led")
# recorte da arte: tira a capa da direita e de baixo, que só ocupam espaço
ART_CROP = (40, 0, 712, 600)

FRAME = {"x": 14, "y": 52, "w": 412, "h": H - 66}
CODE = {"x": 438, "y": 52, "w": W - 452, "h": H - 66}
AREA = {
    "x": FRAME["x"] + 12,
    "y": FRAME["y"] + 32,
    "w": FRAME["w"] - 24,
    "h": FRAME["h"] - 44,
}


def rows_for(cols: int) -> int:
    return max(1, round(cols * AREA["h"] / AREA["w"]))


def grid_geometry(cols: int, rows: int):
    pitch = min(AREA["w"] / cols, AREA["h"] / rows)
    grid_w = cols * pitch
    grid_h = rows * pitch
    ox = AREA["x"] + (AREA["w"] - grid_w) / 2
    oy = AREA["y"] + (AREA["h"] - grid_h) / 2
    return pitch, ox, oy


# ---------------------------------------------------------------- Fran em pontos


def is_blue(rgb: np.ndarray) -> np.ndarray:
    return (rgb[..., 2] > rgb[..., 0] + 30) & (rgb[..., 2] > rgb[..., 1] + 8)


def fran_dots(cells: Cells, style: str, theme: str) -> tuple[np.ndarray, np.ndarray, list[str]]:
    """Devolve (máscara de pontos, índice de cor por célula, cores em hex)."""
    pal = THEMES[theme]
    mask = cells.mask
    if style in ("glow", "duo"):
        # positivo nos dois temas: no escuro, ponto onde a arte é clara (pele e luz acesas);
        # no claro, ponto onde a arte é escura (contorno e cabelo)
        g = cells.gray if theme == "dark" else 1.0 - cells.gray
        lit = 1.0 - np.clip((g - 0.1) / 0.8, 0, 1)
        lit[~mask] = 1.0
        dots = floyd_steinberg(lit) & mask
    else:
        dots = mask.copy()
    dots = thin_by_fade(dots, cells.fade, SEED)

    index = np.zeros(mask.shape, dtype=np.int32)
    if style == "glow":
        return dots, index, [pal["violet"]]
    if style == "duo":
        # olhos e cartão em ciano; no claro, o azul também ganha ponto cheio para aparecer
        blue = is_blue(cells.rgb) & mask
        dots |= blue & (cells.fade < 0.5)
        index[blue] = 1
        return dots, index, [pal["violet"], pal["cyan"]]

    # led: cada ponto com a cor da arte, quantizada
    rgb = cells.rgb.copy()
    lum = (0.2126 * rgb[..., 0] + 0.7152 * rgb[..., 1] + 0.0722 * rgb[..., 2]) / 255.0
    if theme == "dark":
        # o escuro do cabelo some no painel: puxa para um violeta apagado
        lift = np.clip((0.42 - lum) / 0.42, 0, 1)[..., None] * 0.55
        tint = np.array(hex_rgb(pal["violet"]), dtype=np.float64) * 0.55
        rgb = rgb * (1 - lift) + tint * lift
    else:
        # o branco da pele some no painel claro: escurece um pouco os claros
        sink = np.clip((lum - 0.8) / 0.2, 0, 1)[..., None] * 0.14
        rgb = rgb * (1 - sink)
    picked = rgb[dots]
    labels, centers = kmeans_colors(picked, LED_COLORS, SEED)
    index[dots] = labels
    return dots, index, [rgb_hex(c) for c in centers]


# ---------------------------------------------------------------- ícones (React, C#, floco)


def ink_png(path: Path) -> np.ndarray:
    arr = np.asarray(Image.open(path).convert("RGBA"))
    ink = arr[:, :, 3] > 128
    if int(ink.sum()) < 200:
        raise SystemExit(f"pouca tinta em {path}")
    return ink


def csharp_mask(n: int = 720) -> np.ndarray:
    im = Image.new("L", (n, n), 0)
    draw = ImageDraw.Draw(im)
    stroke = max(10, int(n * 0.085))
    box = [n * 0.06, n * 0.10, n * 0.64, n * 0.90]
    draw.arc(box, start=45, end=315, fill=255, width=stroke)
    bar = max(8, int(n * 0.045))
    x0, x1 = n * 0.70, n * 0.94
    y0, y1 = n * 0.30, n * 0.70
    for t in (0.30, 0.70):
        x = x0 + (x1 - x0) * t
        draw.line((x, y0, x, y1), fill=255, width=bar)
    for t in (0.34, 0.66):
        y = y0 + (y1 - y0) * t
        draw.line((x0, y, x1, y), fill=255, width=bar)
    return np.asarray(im) > 128


def snowflake_mask(n: int = 720) -> np.ndarray:
    im = Image.new("L", (n, n), 0)
    draw = ImageDraw.Draw(im)
    cx = cy = n / 2
    arm = n * 0.40
    thick = max(8, n // 26)
    branch = max(5, n // 38)
    for i in range(6):
        ang = math.radians(-90 + i * 60)
        tip = (cx + math.cos(ang) * arm, cy + math.sin(ang) * arm)
        draw.line((cx, cy, tip[0], tip[1]), fill=255, width=thick)
        for t, length in ((0.42, 0.18), (0.68, 0.12)):
            bx = cx + math.cos(ang) * arm * t
            by = cy + math.sin(ang) * arm * t
            for side in (-1, 1):
                a2 = ang + side * math.radians(60)
                draw.line(
                    (bx, by, bx + math.cos(a2) * arm * length, by + math.sin(a2) * arm * length),
                    fill=255,
                    width=branch,
                )
    r = n * 0.045
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=255)
    return np.asarray(im) > 128


def sample_points(mask: np.ndarray, n: int, rng: np.random.Generator) -> np.ndarray:
    ys, xs = np.nonzero(mask)
    h, w = mask.shape
    cols = max(1, int(round(math.sqrt(n * (w / h)))))
    rows = max(1, int(round(n / cols)))
    pts = []
    cw, ch = w / cols, h / rows
    for r in range(rows):
        for c in range(cols):
            x0, x1 = int(c * cw), int((c + 1) * cw)
            y0, y1 = int(r * ch), int((r + 1) * ch)
            block = mask[y0:y1, x0:x1]
            by, bx = np.nonzero(block)
            if len(bx) == 0:
                continue
            k = int(rng.integers(0, len(bx)))
            pts.append((x0 + bx[k] + 0.5, y0 + by[k] + 0.5))
    pts = np.asarray(pts, dtype=np.float64) if pts else np.zeros((0, 2))
    if len(pts) > n:
        pts = pts[rng.choice(len(pts), n, replace=False)]
    elif len(pts) < n:
        need = n - len(pts)
        pick = rng.choice(len(xs), need, replace=True)
        extra = np.column_stack([xs[pick] + 0.5, ys[pick] + 0.5])
        pts = np.vstack([pts, extra]) if len(pts) else extra
    return pts


def place(pts: np.ndarray, center: np.ndarray, span: float) -> np.ndarray:
    lo = pts.min(axis=0)
    hi = pts.max(axis=0)
    size = float((hi - lo).max()) or 1.0
    mid = (lo + hi) / 2
    return (pts - mid) * (span / size) + center


def match_to(src: np.ndarray, dst: np.ndarray) -> np.ndarray:
    diff = src[:, None, :] - dst[None, :, :]
    cost = np.einsum("ijk,ijk->ij", diff, diff, optimize=True)
    _, cols = linear_sum_assignment(cost)
    return dst[cols]


# ---------------------------------------------------------------- animação


def fade_in(index: int, count: int) -> str:
    """Pontos espalhados engrossam juntos, em vez de a arte aparecer pronta."""
    start = (index / max(count - 1, 1)) * 1.7
    end = start + 0.7
    points = [(0.0, 0), (start, 0), (end, 1), (3.0, 1), (4.3, 0), (DUR, 0)]
    times: list[float] = []
    values: list[int] = []
    for second, opacity in points:
        fraction = 1.0 if second >= DUR else second / DUR
        if times and fraction <= times[-1] + 1e-4:
            values[-1] = opacity
            continue
        times.append(fraction)
        values.append(opacity)
    times[-1] = 1.0
    key = ";".join(f"{item:.4f}" for item in times)
    vals = ";".join(str(item) for item in values)
    # fill-opacity é herdado pelos pontos: o navegador pinta cada quadrado já translúcido,
    # sem compor o grupo numa camada (em renderização por software a camada saía escura)
    return (
        f'<animate attributeName="fill-opacity" values="{vals}" keyTimes="{key}" '
        f'dur="{DUR}s" repeatCount="indefinite"/>'
    )


def key_times() -> str:
    parts = [f"{t / DUR:.4f}" for t in MARKS]
    parts[-1] = "1"
    return ";".join(parts)


def splines() -> str:
    return ";".join(["0.45 0 0.18 1"] * (len(MARKS) - 1))


def esc(text: str, quotes: bool = True) -> str:
    out = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return out.replace('"', "&quot;") if quotes else out


def path_for(tops: np.ndarray, size: float) -> str:
    s = f"{size:.1f}"
    chunks = []
    for x, y in tops:
        chunks.append(f"M{x:.1f} {y:.1f}h{s}v{s}h-{s}z")
    return "".join(chunks)


# ---------------------------------------------------------------- profile.jsx

KEYWORDS = {"import", "from", "const", "export", "default", "function", "return"}


def profile_source(progress: str) -> str:
    return f"""import {{ Developer, Monster, Fran }} from "@bruno/profile";

const bruno = {{
  name: "Bruno Piter",
  role: "Full Stack Developer",
  currentlyLearning: [
    {{ name: "Software Engineering - USP/Esalq", progress: "{progress}" }},
    {{ name: "Google UX Design Professional", progress: "{progress}" }},
  ],
  stack: {{
    frontend: ["React", "Next.js", "TypeScript", "Tailwind", "Electron"],
    backend: ["C#", ".NET 8", "ASP.NET", "Python", "FastAPI"],
    data: ["Oracle", "PostgreSQL", "SQL Server", "EF Core"],
  }},
  concepts: ["DDD", "CQRS", "MediatR", "Clean Architecture", "UI/UX"],
}};

export default function Profile() {{
  return (
    <Developer {{...bruno}}>
      <Fran holds="guild-card" />
      <Monster status=" ~⚡~ " />
      {{/* Thanks for stopping by — hope you find my work interesting! */}}
    </Developer>
  );
}}"""


def live_progress() -> str:
    default = "██········ 22%"
    if not OUT_DARK.exists():
        return default
    match = re.search(r'progress: "([^"]+)"', OUT_DARK.read_text(encoding="utf-8"))
    return match.group(1) if match else default


def color_tokens(line: str, pal: dict) -> list[tuple[str, str]]:
    if not line:
        return []
    parts: list[tuple[str, str]] = []
    index = 0
    while index < len(line):
        if line.startswith(("//", "/*", "{/*"), index):
            parts.append((line[index:], pal["comment"]))
            break
        char = line[index]
        if char == '"':
            end = line.find('"', index + 1)
            end = len(line) if end < 0 else end + 1
            parts.append((line[index:end], pal["string"]))
            index = end
            continue
        if char.isspace():
            end = index + 1
            while end < len(line) and line[end].isspace():
                end += 1
            parts.append((line[index:end], pal["plain"]))
            index = end
            continue
        if char.isalpha() or char == "_":
            end = index + 1
            while end < len(line) and (line[end].isalnum() or line[end] in "_."):
                end += 1
            word = line[index:end]
            if word in KEYWORDS:
                color = pal["keyword"]
            elif word[:1].isupper():
                color = pal["tag"]
            else:
                color = pal["plain"]
            parts.append((word, color))
            index = end
            continue
        parts.append((char, pal["punct"]))
        index += 1
    return parts


def mono_font(size: int):
    for name in ("consola.ttf", "DejaVuSansMono.ttf"):
        for base in (Path(r"C:\Windows\Fonts"), Path("/usr/share/fonts/truetype/dejavu")):
            if (base / name).exists():
                return ImageFont.truetype(str(base / name), size)
    return ImageFont.load_default()


def code_svg(theme: str, progress: str) -> str:
    pal = THEMES[theme]
    lines = profile_source(progress).splitlines()
    size = 13
    leading = 22
    x = CODE["x"] + 16
    y = CODE["y"] + 48
    max_w = CODE["w"] - 32
    font = mono_font(size)
    chunks = [
        f'<text x="{CODE["x"] + 16}" y="{CODE["y"] + 22}" font-size="11" letter-spacing="1.2" fill="{pal["cyan"]}">profile.jsx</text>'
    ]
    for offset, line in enumerate(lines):
        baseline = y + offset * leading
        width = font.getlength(line) if line else 0
        squeeze = (
            f' textLength="{max_w:.0f}" lengthAdjust="spacingAndGlyphs"'
            if width > max_w * 0.82
            else ""
        )
        if "progress:" in line:
            body = f'<tspan fill="{pal["plain"]}">{esc(line, quotes=False)}</tspan>'
        else:
            body = "".join(
                f'<tspan fill="{color}">{esc(text, quotes=False)}</tspan>'
                for text, color in color_tokens(line, pal)
            )
        chunks.append(
            f'<text xml:space="preserve" x="{x}" y="{baseline}" font-size="{size}"{squeeze}>{body}</text>'
        )
    return "".join(chunks)


# ---------------------------------------------------------------- SVG


def build_svg(theme: str, groups: list, colors: list[str], logo_tracks: np.ndarray,
              pitch: float, dot: float, progress: str) -> str:
    pal = THEMES[theme]
    times = key_times()
    ease = splines()
    radius = pitch * 0.58
    edges = LED_EDGES if len(colors) > 2 else "crispEdges"
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="{FONT}" role="img" aria-label="Bruno Piter">',
        f'<rect width="{W}" height="{H}" rx="18" fill="{pal["bg"]}"/>',
        f'<rect x="1.5" y="1.5" width="{W - 3}" height="{H - 3}" rx="16.5" fill="none" stroke="{pal["stroke"]}" stroke-width="1.5"/>',
        '<circle cx="28" cy="28" r="6" fill="#FF5F57"/>',
        '<circle cx="48" cy="28" r="6" fill="#FEBC2E"/>',
        '<circle cx="68" cy="28" r="6" fill="#28C840"/>',
        f'<text x="{W / 2:.0f}" y="32" text-anchor="middle" font-size="12" fill="{pal["muted"]}">'
        f'{esc("bruno-piter ~ % ./profile.sh --live")}</text>',
        f'<circle cx="{W - 58}" cy="27" r="3.5" fill="{pal["live"]}">'
        f'<animate attributeName="opacity" values="1;0.3;1" dur="1.6s" repeatCount="indefinite"/></circle>',
        f'<text x="{W - 18}" y="31" text-anchor="end" font-size="11" fill="{pal["live"]}">LIVE</text>',
        f'<rect x="{FRAME["x"]}" y="{FRAME["y"]}" width="{FRAME["w"]}" height="{FRAME["h"]}" rx="12" '
        f'fill="{pal["panel"]}" stroke="{pal["frame"]}"/>',
        f'<text x="{FRAME["x"] + 14}" y="{FRAME["y"] + 20}" font-size="11" letter-spacing="1.5" fill="{pal["cyan"]}">VISUAL.MAP</text>',
        f'<rect x="{CODE["x"]}" y="{CODE["y"]}" width="{CODE["w"]}" height="{CODE["h"]}" rx="12" '
        f'fill="{pal["panel"]}" stroke="{pal["frame"]}"/>',
        code_svg(theme, progress),
        f'<clipPath id="map"><rect x="{AREA["x"]}" y="{AREA["y"]}" width="{AREA["w"]}" height="{AREA["h"]}"/></clipPath>',
        '<g clip-path="url(#map)">',
        "<g>",
    ]
    total = max(len(groups), 1)
    for index, (tops, idx, drift) in enumerate(groups):
        dx, dy = drift
        values = (
            f"0 0;0 0;{dx:.1f} {dy:.1f};{dx:.1f} {dy:.1f};{dx:.1f} {dy:.1f};"
            f"{dx:.1f} {dy:.1f};{dx:.1f} {dy:.1f};{dx:.1f} {dy:.1f};0 0"
        )
        parts.append('<g fill-opacity="0">')
        parts.append(fade_in(index, total))
        parts.append(
            f'<animateTransform attributeName="transform" type="translate" values="{values}" '
            f'keyTimes="{times}" dur="{DUR}s" repeatCount="indefinite" calcMode="spline" keySplines="{ease}"/>'
        )
        for c, color in enumerate(colors):
            chosen = idx == c
            if chosen.any():
                parts.append(
                    f'<path d="{path_for(tops[chosen], dot)}" fill="{color}" shape-rendering="{edges}"/>'
                )
        parts.append("</g>")
    parts.append("</g>")
    parts.append(
        f'<g><animate attributeName="opacity" values="0;0;1;1;1;1;1;1;0" keyTimes="{times}" '
        f'dur="{DUR}s" repeatCount="indefinite"/>'
    )
    for track in logo_tracks:
        xs = ";".join(f"{p[0]:.1f}" for p in track)
        ys = ";".join(f"{p[1]:.1f}" for p in track)
        parts.append(
            f'<circle r="{radius:.2f}" fill="{pal["violet"]}">'
            f'<animate attributeName="cx" values="{xs}" keyTimes="{times}" dur="{DUR}s" '
            f'repeatCount="indefinite" calcMode="spline" keySplines="{ease}"/>'
            f'<animate attributeName="cy" values="{ys}" keyTimes="{times}" dur="{DUR}s" '
            f'repeatCount="indefinite" calcMode="spline" keySplines="{ease}"/>'
            f"</circle>"
        )
    parts.append("</g></g></svg>")
    return "".join(parts)


# ---------------------------------------------------------------- prévias


def render_panel(theme: str, tops: np.ndarray, idx: np.ndarray, colors: list[str], dot: float,
                 scale: float = 1.0) -> Image.Image:
    """Só o painel VISUAL.MAP, como aparece no README (scale 0.8 ~ largura de 830px)."""
    pal = THEMES[theme]
    big = 3
    w, h = FRAME["w"], FRAME["h"]
    im = Image.new("RGB", (w * big, h * big), pal["panel_rgb"])
    draw = ImageDraw.Draw(im)
    for (x, y), c in zip(tops, idx):
        x0 = (x - FRAME["x"]) * big
        y0 = (y - FRAME["y"]) * big
        draw.rectangle((x0, y0, x0 + dot * big - 1, y0 + dot * big - 1), fill=hex_rgb(colors[int(c)]))
    out_w = round(w * scale)
    return im.resize((out_w, round(h * scale)), Image.Resampling.LANCZOS)


def compare_sheet(variants: list[tuple[str, Image.Image]], path: Path) -> None:
    pad, label_h = 12, 26
    cw, ch = variants[0][1].size
    per_row = 6 if len(variants) >= 6 else len(variants)
    rows = math.ceil(len(variants) / per_row)
    sheet = Image.new("RGB", (per_row * (cw + pad) + pad, rows * (ch + label_h + pad) + pad), (3, 5, 12))
    draw = ImageDraw.Draw(sheet)
    label_font = mono_font(15)
    for i, (name, im) in enumerate(variants):
        x = pad + (i % per_row) * (cw + pad)
        y = pad + (i // per_row) * (ch + label_h + pad)
        draw.text((x, y + 4), name, fill=(34, 211, 238), font=label_font)
        sheet.paste(im, (x, y + label_h))
    sheet.save(path)


# ---------------------------------------------------------------- montagem


def build_frame(style: str, cols: int, theme: str):
    rows = rows_for(cols)
    cells = load_cells(ART, cols, rows, crop=ART_CROP, fade_px=(60, 70))
    dots, index, colors = fran_dots(cells, style, theme)
    pitch, ox, oy = grid_geometry(cols, rows)
    ys, xs = np.nonzero(dots)
    tops = np.column_stack([ox + xs * pitch, oy + ys * pitch])
    dot = pitch * (LED_DOT if style == "led" else 0.72)
    return tops, index[ys, xs], colors, pitch, dot


def compare() -> None:
    PREVIEW.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        variants = []
        for style in STYLES:
            for cols in (136, 160):
                tops, idx, colors, _, dot = build_frame(style, cols, theme)
                variants.append((f"{style} · {cols} col · {len(tops)} pts", render_panel(theme, tops, idx, colors, dot, 0.8)))
        path = PREVIEW / f"fran-{theme}.png"
        compare_sheet(variants, path)
        print(f"prévia {path}")
    # zoom 1:1 do rosto, para julgar nitidez
    zooms = []
    for style in STYLES:
        for cols in (136, 160):
            tops, idx, colors, _, dot = build_frame(style, cols, "dark")
            panel = render_panel("dark", tops, idx, colors, dot, 0.8)
            zooms.append((f"{style} · {cols}", panel.crop((110, 150, 300, 330))))
    compare_sheet(zooms, PREVIEW / "fran-zoom.png")
    print(f"prévia {PREVIEW / 'fran-zoom.png'}")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--style", choices=STYLES, default=STYLE)
    parser.add_argument("--cols", type=int, default=COLS)
    parser.add_argument("--compare", action="store_true")
    args = parser.parse_args()
    if args.compare:
        compare()
        return

    rng = np.random.default_rng(SEED)
    center = np.array([AREA["x"] + AREA["w"] / 2, AREA["y"] + AREA["h"] / 2])
    span = LOGO_SPAN * min(AREA["w"], AREA["h"])
    react = place(sample_points(ink_png(ICONS / "react.png"), TRAVELLERS, rng), center, span)
    csharp = place(sample_points(csharp_mask(), TRAVELLERS, rng), center, span)
    snow = place(sample_points(snowflake_mask(), TRAVELLERS, rng), center, span)
    csharp = match_to(react, csharp)
    snow = match_to(react, snow)
    # 9 keyframes: escondido no react, segura, vai ao C#, segura, vai ao floco, segura, some
    tracks = np.stack([react, react, react, react, csharp, csharp, snow, snow, snow], axis=1)
    logo_centroid = react.mean(axis=0)

    progress = live_progress()
    for theme, out in (("dark", OUT_DARK), ("light", OUT_LIGHT)):
        tops, idx, colors, pitch, dot = build_frame(args.style, args.cols, theme)
        centers = tops + dot / 2
        grng = np.random.default_rng(SEED)
        drift = DRIFT * (logo_centroid - centers)
        drift += grng.normal(0, NOISE, size=drift.shape)
        labels = np.empty(len(tops), dtype=np.int32)
        labels[grng.permutation(len(tops))] = np.arange(len(tops)) % GROUPS
        groups = []
        for j in range(GROUPS):
            chosen = labels == j
            if chosen.any():
                groups.append((tops[chosen], idx[chosen], drift[chosen].mean(axis=0)))
        svg = build_svg(theme, groups, colors, tracks, pitch, dot, progress)
        out.write_text(svg, encoding="utf-8")
        print(f"{out.name}: {args.style}, {args.cols} col, {len(tops)} pontos, {len(colors)} cores, {len(svg) // 1024}KB")


if __name__ == "__main__":
    main()
