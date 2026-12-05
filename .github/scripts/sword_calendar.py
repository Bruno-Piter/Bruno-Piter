#!/usr/bin/env python3
"""
Calendário de contribuições cortado por uma espada: gera assets/sword-{dark,light}.svg (1040x260).

A grade é o último ano (53 semanas x 7 dias) em tons de violeta por quartil.
A espada atravessa a grade em quatro cortes diagonais; cada coluna acende quando a lâmina passa,
e os dias do quartil mais alto soltam faíscas. Rodapé: total, melhor dia e sequências.

Uso: python3 .github/scripts/sword_calendar.py gh-data.json assets
"""
import json
import math
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from lib.palette import FONT, THEMES  # noqa: E402

W, H = 1040, 260
CELL, GAP = 12, 3
STEP = CELL + GAP
GRID_X, GRID_Y = 126, 74
LOOP = 7.0  # segundos do ciclo
SLASH = 2.8  # quanto do ciclo a espada leva para atravessar
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def quartiles(counts):
    nz = sorted(c for c in counts if c > 0)
    if not nz:
        return [1, 1, 1]
    return [nz[min(len(nz) - 1, int(len(nz) * q))] for q in (0.25, 0.5, 0.75)]


def level(count, qs):
    if count <= 0:
        return 0
    if count <= qs[0]:
        return 1
    if count <= qs[1]:
        return 2
    if count <= qs[2]:
        return 3
    return 4


def sword(pal):
    """Espada de desenho próprio, apontando para +x (a animação gira pela direção do caminho)."""
    return (
        '<g filter="url(#blade-glow)">'
        f'<path d="M-6 -3.2L44 -2.2L58 0L44 2.2L-6 3.2Z" fill="url(#blade)"/>'
        f'<path d="M-4 0H50" stroke="{pal["bg"]}" stroke-opacity="0.35" stroke-width="0.8"/>'
        "</g>"
        f'<path d="M-8 -11L-4 -11L-2 -3L-2 3L-4 11L-8 11L-6 3L-6 -3Z" fill="{pal["gold"]}"/>'
        f'<rect x="-22" y="-2.6" width="14" height="5.2" rx="2" fill="{pal["violet_deep"]}"/>'
        f'<circle cx="-24" cy="0" r="3.6" fill="{pal["gold"]}"/>'
        f'<circle cx="-24" cy="0" r="1.4" fill="{pal["cyan"]}"/>'
    )


def build(theme, data):
    pal = THEMES[theme]
    dark = theme == "dark"
    days = data["days"]
    qs = quartiles([d[1] for d in days])
    shades = [None, 0.28, 0.5, 0.74, 1.0]
    offset = days[0][2]  # dia da semana do primeiro dia (0 = domingo)

    cells_by_col = {}
    sparks = []
    for i, (day, count, weekday) in enumerate(days):
        col = (i + offset) // 7
        row = weekday
        x, y = GRID_X + col * STEP, GRID_Y + row * STEP
        lv = level(count, qs)
        if lv == 0:
            cell = f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2.5" fill="{pal["dim"]}" fill-opacity="{0.16 if dark else 0.2}"/>'
        else:
            cell = f'<rect x="{x}" y="{y}" width="{CELL}" height="{CELL}" rx="2.5" fill="{pal["violet"] if dark else pal["violet_deep"]}" fill-opacity="{shades[lv]}"/>'
        cells_by_col.setdefault(col, []).append(cell)
        if lv == 4:
            sparks.append((col, x + CELL / 2, y + CELL / 2))

    cols = max(cells_by_col) + 1
    grid_w = cols * STEP - GAP
    grid_h = 7 * STEP - GAP

    # Caminho da espada: quatro cortes diagonais da esquerda para a direita, todo dentro da grade.
    # Recuos medidos pela espada: o pomo fica 28px atrás do ponto do caminho e a ponta 58px à frente
    # (≈18px na vertical com esta inclinação), então nada passa por cima dos rótulos nem sai da grade.
    x0, x1 = GRID_X + 30, GRID_X + grid_w - 56
    top, bottom = GRID_Y + 22, GRID_Y + grid_h - 22
    xs = [x0 + (x1 - x0) * k / 4 for k in range(5)]
    ys = [top, bottom, top, bottom, top]
    path = "M" + "L".join(f"{x:.0f} {y:.0f}" for x, y in zip(xs, ys))
    seg = math.hypot(xs[1] - xs[0], ys[1] - ys[0])
    length = seg * 4
    end = SLASH / LOOP

    def when(px):
        """Fração do ciclo em que a lâmina passa pelo x dado (x cresce linearmente no tempo)."""
        return max(0.0, min(end, end * (px - x0) / (x1 - x0)))

    columns = []
    for col in range(cols):
        cx = GRID_X + col * STEP + CELL / 2
        t = when(cx)
        a, b = t, min(0.999, t + 0.05)
        columns.append(
            f'<g>{"".join(cells_by_col.get(col, []))}'
            f'<rect x="{GRID_X + col * STEP - 1}" y="{GRID_Y - 1}" width="{CELL + 2}" height="{grid_h + 2}" rx="3" fill="{pal["cyan"]}" opacity="0">'
            f'<animate attributeName="opacity" dur="{LOOP}s" repeatCount="indefinite" '
            f'values="0;0;{0.45 if dark else 0.3};0;0" keyTimes="0;{a:.4f};{min(0.998, a + 0.008):.4f};{b:.4f};1"/></rect></g>'
        )

    spark_svg = []
    for col, sx, sy in sparks:
        t = when(sx)
        a = t
        b = min(0.997, t + 0.012)
        c = min(0.998, t + 0.06)
        rays = (
            f"M{sx - 11} {sy}H{sx + 11}M{sx} {sy - 11}V{sy + 11}"
        )
        diag = f"M{sx - 6} {sy - 6}L{sx + 6} {sy + 6}M{sx + 6} {sy - 6}L{sx - 6} {sy + 6}"
        spark_svg.append(
            f'<g opacity="0">'
            f'<path d="{rays}" stroke="{pal["gold"]}" stroke-width="1.6" stroke-linecap="round"/>'
            f'<path d="{diag}" stroke="{"#FFFFFF" if dark else pal["gold"]}" stroke-width="1.1" stroke-linecap="round"/>'
            f'<circle cx="{sx}" cy="{sy}" r="2.4" fill="#FFFFFF"/>'
            f'<animate attributeName="opacity" dur="{LOOP}s" repeatCount="indefinite" values="0;0;1;0;0" keyTimes="0;{a:.4f};{b:.4f};{c:.4f};1"/>'
            f'<animateTransform attributeName="transform" type="rotate" dur="{LOOP}s" repeatCount="indefinite" '
            f'values="0 {sx} {sy};0 {sx} {sy};30 {sx} {sy};75 {sx} {sy};75 {sx} {sy}" keyTimes="0;{a:.4f};{b:.4f};{c:.4f};1"/></g>'
        )

    # rótulos de mês: na coluna onde cai o dia 1
    labels = []
    for i, (day, _, _) in enumerate(days):
        d = date.fromisoformat(day)
        if d.day == 1:
            col = (i + offset) // 7
            if col <= cols - 3:
                labels.append(
                    f'<text x="{GRID_X + col * STEP}" y="{GRID_Y - 10}" font-size="10" fill="{pal["muted"]}">{MONTHS[d.month - 1]}</text>'
                )

    weekday_labels = "".join(
        f'<text x="{GRID_X - 12}" y="{GRID_Y + r * STEP + 10}" font-size="9" text-anchor="end" fill="{pal["dim"]}">{name}</text>'
        for r, name in ((1, "Mon"), (3, "Wed"), (5, "Fri"))
    )

    trail = (
        f'<path d="{path}" fill="none" stroke="{pal["cyan"]}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" '
        f'stroke-dasharray="{length:.0f}" stroke-dashoffset="{length:.0f}" filter="url(#trail-glow)">'
        f'<animate attributeName="stroke-dashoffset" dur="{LOOP}s" repeatCount="indefinite" '
        f'values="{length:.0f};0;0;{-length:.0f}" keyTimes="0;{end:.4f};{end + 0.12:.4f};1"/>'
        f'<animate attributeName="stroke-opacity" dur="{LOOP}s" repeatCount="indefinite" values="0.9;0.9;0;0" keyTimes="0;{end:.4f};{end + 0.18:.4f};1"/></path>'
    )
    blade = (
        f'<g opacity="0">{sword(pal)}'
        f'<animateMotion dur="{LOOP}s" repeatCount="indefinite" rotate="auto" keyPoints="0;1;1" keyTimes="0;{end:.4f};1" '
        f'calcMode="linear" path="{path}"/>'
        f'<animate attributeName="opacity" dur="{LOOP}s" repeatCount="indefinite" values="1;1;0;0" keyTimes="0;{end:.4f};{end + 0.04:.4f};1"/></g>'
    )

    total = f'{data["total"]:,}'.replace(",", ".")
    footer = (
        f'<text x="{GRID_X}" y="{H - 24}" font-size="11" fill="{pal["muted"]}">'
        f'<tspan fill="{pal["text"]}" font-weight="700">{total}</tspan> contributions in the last year'
        f'<tspan dx="18">best day </tspan><tspan fill="{pal["gold"]}" font-weight="700">{data["best"]["count"]}</tspan>'
        f'<tspan dx="18">streak </tspan><tspan fill="{pal["text"]}" font-weight="700">{data["streak"]}d</tspan>'
        f'<tspan dx="18">longest </tspan><tspan fill="{pal["text"]}" font-weight="700">{data["longest"]}d</tspan></text>'
    )
    legend_x = GRID_X + grid_w
    legend = [f'<text x="{legend_x - 118}" y="{H - 24}" font-size="10" text-anchor="end" fill="{pal["dim"]}">less</text>']
    for k in range(5):
        fill = pal["dim"] if k == 0 else (pal["violet"] if dark else pal["violet_deep"])
        op = (0.16 if dark else 0.2) if k == 0 else shades[k]
        legend.append(f'<rect x="{legend_x - 110 + k * 16}" y="{H - 34}" width="{CELL}" height="{CELL}" rx="2.5" fill="{fill}" fill-opacity="{op}"/>')
    legend.append(f'<text x="{legend_x}" y="{H - 24}" font-size="10" text-anchor="end" fill="{pal["dim"]}">more</text>')

    return "".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="{FONT}" role="img" aria-label="Contribution calendar: {total} contributions in the last year">',
        "<defs>",
        f'<linearGradient id="blade" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{pal["cyan"]}"/>'
        f'<stop offset="0.7" stop-color="{"#E0FBFF" if dark else "#FFFFFF"}"/><stop offset="1" stop-color="#FFFFFF"/></linearGradient>',
        '<filter id="blade-glow" x="-50%" y="-200%" width="200%" height="500%"><feGaussianBlur stdDeviation="1.6" result="b"/>'
        '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>',
        '<filter id="trail-glow" x="-5%" y="-30%" width="110%" height="160%"><feGaussianBlur stdDeviation="2.2" result="b"/>'
        '<feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>',
        "</defs>",
        f'<rect width="{W}" height="{H}" rx="18" fill="{pal["bg"]}"/>',
        f'<rect x="1.5" y="1.5" width="{W - 3}" height="{H - 3}" rx="16.5" fill="none" stroke="{pal["stroke"]}" stroke-width="1.5"/>',
        f'<text x="22" y="31" font-size="11" letter-spacing="1.5" fill="{pal["cyan"]}">QUEST.CALENDAR</text>',
        f'<text x="{W / 2:.0f}" y="32" text-anchor="middle" font-size="12" fill="{pal["muted"]}">one slash per season · last 12 months</text>',
        f'<text x="{W - 18}" y="31" text-anchor="end" font-size="11" fill="{pal["gold"]}">{data["active_days"]} ACTIVE DAYS</text>',
        f'<line x1="14" y1="46" x2="{W - 14}" y2="46" stroke="{pal["frame"]}"/>',
        *labels,
        weekday_labels,
        *columns,
        trail,
        *spark_svg,
        blade,
        footer,
        *legend,
        "</svg>",
    ])


def main():
    data_path = Path(sys.argv[1] if len(sys.argv) > 1 else "gh-data.json")
    out_dir = Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "assets")
    data = json.loads(data_path.read_text(encoding="utf-8"))
    for theme in ("dark", "light"):
        svg = build(theme, data)
        path = out_dir / f"sword-{theme}.svg"
        path.write_text(svg, encoding="utf-8")
        print(f"{path}: {len(svg.encode()) / 1024:.0f} KB")


if __name__ == "__main__":
    main()
