#!/usr/bin/env python3
"""
Cartão de aventureiro da guilda: gera assets/guild-{dark,light}.svg (1040x440) a partir do gh-data.json.

O cartão gira sozinho: frente (rank, nível, atributos) e verso (registro de missões por linguagem).
A Fran ao lado vem pronta de assets/data/fran-mini.json (scripts/bake-fran-mini.py), para este
script rodar só com biblioteca padrão no Action.

Rank pelas contribuições dos últimos 12 meses:
  F < 60 <= E < 200 <= D < 500 <= C < 1000 <= B < 1800 <= A < 3000 <= S
Nível: 1 + raiz(contribuições / 2). Atributos (0-100), só com dados públicos:
  FRONT / BACK / DATA: participação das linguagens de cada grupo nos bytes dos repositórios públicos,
    relativa ao grupo mais forte (raiz, para não esmagar os menores), mínimo 12.
  CADENCE: dias ativos no ano, 180 dias = 100.

Uso: python3 .github/scripts/guild_card.py gh-data.json assets
"""
import json
import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from lib.palette import FONT, THEMES  # noqa: E402

W, H = 1040, 440
PANEL = {"x": 14, "y": 60, "w": 300, "h": H - 74}
CARD = {"x": 336, "y": 68, "w": 676, "h": 350}
FLIP = 16.0  # segundos do ciclo frente -> verso -> frente

RANKS = [("F", 0), ("E", 60), ("D", 200), ("C", 500), ("B", 1000), ("A", 1800), ("S", 3000)]
RANK_COLORS = {
    "F": "#94A3B8", "E": "#34D399", "D": "#2DD4BF", "C": "#38BDF8",
    "B": "#A78BFA", "A": "#F472B6", "S": "#FBBF24",
}
GROUPS = {
    "FRONT": {"TypeScript", "JavaScript", "CSS", "HTML", "SCSS", "Vue", "Svelte", "MDX", "Astro"},
    "BACK": {"C#", "Python", "Java", "Go", "Rust", "PHP", "Kotlin", "Ruby", "PowerShell", "Shell", "Dockerfile", "Batchfile"},
    "DATA": {"SQL", "PLSQL", "PLpgSQL", "TSQL", "Jupyter Notebook", "R"},
}


def esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")


def rank_of(total):
    current, nxt = RANKS[0], None
    for i, (name, floor) in enumerate(RANKS):
        if total >= floor:
            current = (name, floor)
            nxt = RANKS[i + 1] if i + 1 < len(RANKS) else None
    progress = 1.0 if nxt is None else (total - current[1]) / (nxt[1] - current[1])
    return current[0], nxt, max(0.0, min(1.0, progress))


def attributes(data):
    langs = data.get("languages", {})
    share = {g: sum(b for n, b in langs.items() if n in names) for g, names in GROUPS.items()}
    top = max(share.values()) or 1
    attrs = {g: max(12, round(100 * math.sqrt(v / top))) for g, v in share.items()}
    attrs["CADENCE"] = min(100, round(100 * data.get("active_days", 0) / 180))
    return attrs


def pentagon(cx, cy, r, rot=-90):
    pts = []
    for i in range(5):
        a = math.radians(rot + i * 72)
        pts.append(f"{cx + r * math.cos(a):.1f},{cy + r * math.sin(a):.1f}")
    return " ".join(pts)


def star(cx, cy, r, inner=0.42, rot=-90):
    pts = []
    for i in range(10):
        a = math.radians(rot + i * 36)
        rr = r if i % 2 == 0 else r * inner
        pts.append(f"{cx + rr * math.cos(a):.1f},{cy + rr * math.sin(a):.1f}")
    return " ".join(pts)


def fran(pal_theme, fran_data):
    """Fran em pontos LED, centralizada no painel da esquerda."""
    theme = fran_data["themes"][pal_theme]
    # Escala pela caixa dos pontos acesos (não pela grade inteira), para a Fran ocupar o painel.
    xs = [d[0] for d in theme["dots"]]
    ys = [d[1] for d in theme["dots"]]
    x0, y0 = min(xs), min(ys)
    cols, rows = max(xs) - x0 + 1, max(ys) - y0 + 1
    pitch = min((PANEL["w"] - 28) / cols, (PANEL["h"] - 56) / rows)
    ox = PANEL["x"] + (PANEL["w"] - cols * pitch) / 2 - x0 * pitch
    oy = PANEL["y"] + 34 + (PANEL["h"] - 40 - rows * pitch) / 2 - y0 * pitch
    by_color = {}
    size = pitch * 1.04
    for x, y, ci in theme["dots"]:
        by_color.setdefault(ci, []).append(f"M{ox + x * pitch:.1f} {oy + y * pitch:.1f}h{size:.2f}v{size:.2f}h-{size:.2f}z")
    return "".join(
        f'<path fill="{theme["colors"][ci]}" d="{"".join(segs)}"/>' for ci, segs in sorted(by_color.items())
    )


def flip_anim(front):
    """Escala horizontal no centro do cartão: some de um lado e aparece do outro."""
    if front:
        values, times = "1 1;1 1;0.001 1;0.001 1;1 1;1 1", "0;0.4625;0.475;0.8625;0.875;1"
        shown, shown_times = "1;0;1", "0;0.475;0.8625"
    else:
        values, times = "0.001 1;0.001 1;1 1;1 1;0.001 1;0.001 1", "0;0.475;0.4875;0.85;0.8625;1"
        shown, shown_times = "0;1;0", "0;0.475;0.8625"
    # Com escala quase zero a borda ainda vira um traço: o lado de costas some de vez.
    return (
        f'<animateTransform attributeName="transform" type="scale" dur="{FLIP}s" repeatCount="indefinite" '
        f'values="{values}" keyTimes="{times}"/>'
        f'<animate attributeName="opacity" dur="{FLIP}s" repeatCount="indefinite" calcMode="discrete" '
        f'values="{shown}" keyTimes="{shown_times}"/>'
    )


def card_shell(pal, gold, side_id):
    x, y, w, h = 0, 0, CARD["w"], CARD["h"]
    corners = "".join(
        f'<polygon points="{pentagon(cx, cy, 7)}" fill="{gold}" fill-opacity="0.85"/>'
        for cx, cy in ((x + 20, y + 20), (w - 20, y + 20), (x + 20, h - 20), (w - 20, h - 20))
    )
    return (
        f'<rect width="{w}" height="{h}" rx="16" fill="url(#cardbg)" stroke="{gold}" stroke-width="2"/>'
        f'<rect x="9" y="9" width="{w - 18}" height="{h - 18}" rx="11" fill="none" stroke="{gold}" stroke-opacity="0.4"/>'
        f"{corners}"
        f'<g clip-path="url(#cardclip)"><rect x="-260" y="-40" width="160" height="{h + 80}" fill="url(#foil)" transform="skewX(-18)">'
        f'<animate attributeName="x" dur="5.5s" begin="{0 if side_id == "front" else 1.2}s" repeatCount="indefinite" '
        f'values="-260;{w + 200}" keyTimes="0;1"/></rect></g>'
    )


def front(pal, data, gold):
    rank, nxt, progress = rank_of(data["total"])
    level = 1 + int(math.sqrt(data["total"] / 2))
    color = RANK_COLORS[rank]
    attrs = attributes(data)
    w, h = CARD["w"], CARD["h"]
    rx, ry = w - 112, 150
    nxt_label = f'{data["total"]} / {nxt[1]} → {nxt[0]}' if nxt else f'{data["total"]} · MAX'

    rows = []
    for i, (name, value) in enumerate(attrs.items()):
        cx = 30 + (i % 2) * 236
        cy = 232 + (i // 2) * 36
        rows.append(
            f'<text x="{cx}" y="{cy}" font-size="10.5" letter-spacing="2" fill="{pal["muted"]}">{name}</text>'
            f'<text x="{cx + 206}" y="{cy}" font-size="11" text-anchor="end" fill="{pal["text"]}" font-weight="700">{value}</text>'
            f'<rect x="{cx}" y="{cy + 7}" width="206" height="5" rx="2.5" fill="{pal["dim"]}" fill-opacity="0.25"/>'
            f'<rect x="{cx}" y="{cy + 7}" width="{2.06 * value:.1f}" height="5" rx="2.5" fill="{pal["cyan"] if i % 2 == 0 else pal["violet"]}"/>'
        )

    stats = [
        ("CONTRIB · 1Y", f'{data["total"]:,}'.replace(",", ".")),
        ("STREAK", f'{data["streak"]}d'),
        ("ACTIVE DAYS", str(data["active_days"])),
        ("LONGEST", f'{data["longest"]}d'),
    ]
    chips = "".join(
        f'<text x="{30 + i * 158}" y="{h - 44}" font-size="9.5" letter-spacing="1.5" fill="{pal["muted"]}">{label}</text>'
        f'<text x="{30 + i * 158}" y="{h - 24}" font-size="17" font-weight="700" fill="{pal["text"]}">{esc(value)}</text>'
        for i, (label, value) in enumerate(stats)
    )

    return (
        card_shell(pal, gold, "front")
        + f'<text x="30" y="44" font-size="13" letter-spacing="4" font-weight="700" fill="{gold}">ADVENTURER&apos;S GUILD</text>'
        f'<text x="{w - 30}" y="44" font-size="10" letter-spacing="1.5" text-anchor="end" fill="{pal["muted"]}">LICENSE No. BP-{data["id"]}</text>'
        f'<line x1="30" y1="58" x2="{w - 30}" y2="58" stroke="{gold}" stroke-opacity="0.35"/>'
        f'<text x="30" y="100" font-size="30" font-weight="700" letter-spacing="2" fill="{pal["text"]}">BRUNO PITER</text>'
        f'<text x="31" y="124" font-size="12" letter-spacing="1.5" fill="{pal["cyan"]}">CLASS · FULL STACK</text>'
        f'<text x="31" y="143" font-size="11" letter-spacing="1" fill="{pal["muted"]}">HOME · RIO DE JANEIRO · GUILD SINCE {data["since"]}</text>'
        f'<text x="30" y="186" font-size="18" font-weight="700" fill="{gold}">LV {level}</text>'
        f'<rect x="96" y="175" width="330" height="8" rx="4" fill="{pal["dim"]}" fill-opacity="0.25"/>'
        f'<rect x="96" y="175" width="{330 * progress:.1f}" height="8" rx="4" fill="url(#xp)"/>'
        f'<text x="96" y="201" font-size="10" letter-spacing="1" fill="{pal["muted"]}">XP {esc(nxt_label)}</text>'
        + "".join(rows)
        + f'<polygon points="{pentagon(rx, ry, 70)}" fill="{color}" fill-opacity="0.14" stroke="{gold}" stroke-width="2"/>'
        f'<polygon points="{pentagon(rx, ry, 58)}" fill="none" stroke="{color}" stroke-opacity="0.8"/>'
        f'<text x="{rx}" y="{ry + 22}" font-size="62" font-weight="700" text-anchor="middle" fill="{color}">{rank}</text>'
        f'<text x="{rx}" y="{ry + 92}" font-size="10" letter-spacing="4" text-anchor="middle" fill="{pal["muted"]}">RANK</text>'
        + chips
        + f'<text x="{rx}" y="{ry + 110}" font-size="9" text-anchor="middle" fill="{pal["dim"]}">public GitHub data · {data["generated"]}</text>'
    )


def back(pal, data, gold):
    w, h = CARD["w"], CARD["h"]
    langs = data.get("languages", {})
    total = sum(langs.values()) or 1
    colors = data.get("language_colors", {})
    rows = []
    for i, (name, size) in enumerate(list(langs.items())[:6]):
        pct = 100 * size / total
        y = 104 + i * 34
        rows.append(
            f'<circle cx="36" cy="{y - 4}" r="5" fill="{colors.get(name) or pal["cyan"]}"/>'
            f'<text x="50" y="{y}" font-size="12.5" fill="{pal["text"]}">{esc(name)}</text>'
            f'<text x="400" y="{y}" font-size="11" text-anchor="end" fill="{pal["muted"]}">{pct:.1f}%</text>'
            f'<rect x="50" y="{y + 8}" width="350" height="4" rx="2" fill="{pal["dim"]}" fill-opacity="0.22"/>'
            f'<rect x="50" y="{y + 8}" width="{3.5 * pct:.1f}" height="4" rx="2" fill="{colors.get(name) or pal["cyan"]}"/>'
        )
    sx, sy = w - 136, 170
    return (
        card_shell(pal, gold, "back")
        + f'<text x="30" y="44" font-size="13" letter-spacing="4" font-weight="700" fill="{gold}">QUEST LOG</text>'
        f'<text x="{w - 30}" y="44" font-size="10" letter-spacing="1.5" text-anchor="end" fill="{pal["muted"]}">SKILLS BY PUBLIC CODE</text>'
        f'<line x1="30" y1="58" x2="{w - 30}" y2="58" stroke="{gold}" stroke-opacity="0.35"/>'
        + "".join(rows)
        + f'<g><animateTransform attributeName="transform" type="rotate" dur="24s" repeatCount="indefinite" values="0 {sx} {sy};360 {sx} {sy}"/>'
        f'<polygon points="{pentagon(sx, sy, 84)}" fill="none" stroke="{gold}" stroke-width="1.5"/>'
        f'<polygon points="{star(sx, sy, 76)}" fill="{gold}" fill-opacity="0.12" stroke="{gold}" stroke-opacity="0.7"/></g>'
        f'<circle cx="{sx}" cy="{sy}" r="34" fill="{pal["panel"]}" stroke="{gold}"/>'
        f'<text x="{sx}" y="{sy + 7}" font-size="20" font-weight="700" text-anchor="middle" fill="{gold}">BP</text>'
        f'<text x="{sx}" y="{sy + 118}" font-size="10" letter-spacing="2" text-anchor="middle" fill="{pal["muted"]}">BEST DAY · {data["best"]["count"]} ON {esc(data["best"]["date"])}</text>'
        f'<text x="30" y="{h - 24}" font-size="9" fill="{pal["dim"]}">bytes of public, non-fork repositories</text>'
    )


def build(theme, data, fran_data):
    pal = THEMES[theme]
    dark = theme == "dark"
    gold = pal["gold"]
    rank = rank_of(data["total"])[0]
    cx = CARD["x"] + CARD["w"] / 2

    floaters = []
    for i, (fx, fy, r, dur) in enumerate(
        ((326, 92, 7, 5.2), (330, 380, 5, 6.4), (1022, 100, 6, 4.6), (1018, 392, 8, 7.1), (640, 58, 5, 5.8), (860, 428, 6, 6.6))
    ):
        floaters.append(
            f'<g><animateTransform attributeName="transform" type="translate" dur="{dur}s" repeatCount="indefinite" '
            f'values="0 0;0 -9;0 0" calcMode="spline" keySplines="0.45 0 0.55 1;0.45 0 0.55 1"/>'
            f'<polygon points="{pentagon(fx, fy, r, -90 + i * 17)}" fill="{gold}" fill-opacity="{0.85 if dark else 0.7}">'
            f'<animate attributeName="fill-opacity" dur="{dur * 0.7:.1f}s" repeatCount="indefinite" values="0.9;0.35;0.9"/></polygon></g>'
        )

    return "".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
        f'font-family="{FONT}" role="img" aria-label="Adventurer guild card: rank {rank}">',
        "<defs>",
        f'<linearGradient id="cardbg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="{"#13213F" if dark else "#FFFFFF"}"/>'
        f'<stop offset="1" stop-color="{pal["panel"] if dark else "#EEF2FF"}"/></linearGradient>',
        f'<linearGradient id="foil" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="#FFFFFF" stop-opacity="0"/>'
        f'<stop offset="0.35" stop-color="{pal["cyan"]}" stop-opacity="{0.16 if dark else 0.12}"/>'
        f'<stop offset="0.5" stop-color="#FFFFFF" stop-opacity="{0.22 if dark else 0.5}"/>'
        f'<stop offset="0.65" stop-color="{pal["pink"]}" stop-opacity="{0.14 if dark else 0.1}"/>'
        f'<stop offset="1" stop-color="#FFFFFF" stop-opacity="0"/></linearGradient>',
        f'<linearGradient id="xp" x1="0" y1="0" x2="1" y2="0"><stop offset="0" stop-color="{pal["violet_deep"]}"/><stop offset="1" stop-color="{gold}"/></linearGradient>',
        f'<clipPath id="cardclip"><rect width="{CARD["w"]}" height="{CARD["h"]}" rx="16"/></clipPath>',
        "</defs>",
        f'<rect width="{W}" height="{H}" rx="18" fill="{pal["bg"]}"/>',
        f'<rect x="1.5" y="1.5" width="{W - 3}" height="{H - 3}" rx="16.5" fill="none" stroke="{pal["stroke"]}" stroke-width="1.5"/>',
        f'<text x="22" y="31" font-size="11" letter-spacing="1.5" fill="{pal["cyan"]}">GUILD.CARD</text>',
        f'<text x="{W / 2:.0f}" y="32" text-anchor="middle" font-size="12" fill="{pal["muted"]}">adventurer registry · renewed daily</text>',
        f'<text x="{W - 18}" y="31" text-anchor="end" font-size="11" fill="{RANK_COLORS[rank]}">RANK {rank}</text>',
        f'<line x1="14" y1="46" x2="{W - 14}" y2="46" stroke="{pal["frame"]}"/>',
        f'<rect x="{PANEL["x"]}" y="{PANEL["y"]}" width="{PANEL["w"]}" height="{PANEL["h"]}" rx="12" fill="{pal["panel"]}" stroke="{pal["frame"]}"/>',
        f'<text x="{PANEL["x"] + 14}" y="{PANEL["y"] + 22}" font-size="11" letter-spacing="1.5" fill="{pal["cyan"]}">COMPANION · FRAN</text>',
        fran(theme, fran_data),
        # cartão: centro fixo, a escala horizontal faz o giro
        f'<g transform="translate({cx} 0)"><g>{flip_anim(True)}<g transform="translate({-CARD["w"] / 2} {CARD["y"]})">',
        front(pal, data, gold),
        "</g></g></g>",
        f'<g transform="translate({cx} 0)"><g transform="scale(0.001 1)" opacity="0">{flip_anim(False)}<g transform="translate({-CARD["w"] / 2} {CARD["y"]})">',
        back(pal, data, gold),
        "</g></g></g>",
        *floaters,
        "</svg>",
    ])


def main():
    data_path = Path(sys.argv[1] if len(sys.argv) > 1 else "gh-data.json")
    out_dir = Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / "assets")
    data = json.loads(data_path.read_text(encoding="utf-8"))
    fran_data = json.loads((ROOT / "assets" / "data" / "fran-mini.json").read_text(encoding="utf-8"))
    for theme in ("dark", "light"):
        svg = build(theme, data, fran_data)
        path = out_dir / f"guild-{theme}.svg"
        path.write_text(svg, encoding="utf-8")
        print(f"{path}: {len(svg.encode()) / 1024:.0f} KB, rank {rank_of(data['total'])[0]}")


if __name__ == "__main__":
    main()
