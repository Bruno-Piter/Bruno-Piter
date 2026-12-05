#!/usr/bin/env python3
"""
Raid da guilda: visitantes abrem uma issue "raid|attack", "raid|spell" ou "raid|heal" pelo README,
este script resolve o golpe, atualiza o chefe e responde na issue.

Segurança (qualquer pessoa dispara isto):
  - Nada da issue vai para o shell. O título só é comparado com uma lista fixa de ações.
  - O corpo da issue nunca é lido. Do autor, só o login (validado por regex e escapado no SVG).
  - O dado é sorteado com semente (número da issue + login): reprocessar dá o mesmo resultado.

Regras: 1 golpe por hora por pessoa, contas com menos de 7 dias são ignoradas, bots também.
  attack: 8-16 de dano, 10% de crítico (x2).
  spell : 4-24 de dano, 15% de surto arcano (x1.5), sem crítico.
  heal  : não causa dano; abençoa o grupo, os próximos 3 golpes valem x1.5.
Chefes: Bug Slime -> NullPointer Dragon -> Race Condition Hydra, depois voltam mais fortes.

Subcomandos:
  resolve --state DIR [--outbox F]   processa as issues abertas, grava estado + SVGs + respostas
  reply   --outbox F                 comenta e fecha as issues (rodar depois de publicar o estado)
  init    --state DIR                estado novo (primeiro chefe, sem golpes)
  render  --state DIR                só redesenha os SVGs
  buttons [--out DIR]                botões do README (assets/raid), roda uma vez
"""
import argparse
import hashlib
import json
import math
import os
import re
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
from lib.palette import FONT, THEMES  # noqa: E402

API = "https://api.github.com"
LOGIN_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})$")
ACTIONS = {"attack": "attack", "atacar": "attack", "spell": "spell", "magia": "spell", "heal": "heal", "curar": "heal"}
COOLDOWN = timedelta(hours=1)
MIN_ACCOUNT_AGE = timedelta(days=7)
W, H = 1040, 380

# ------------------------------------------------------------------ chefes (desenho próprio, em pontos)

BOSSES = [
    {
        "name": "BUG SLIME",
        "hp": 120,
        "colors": {"b": "#34D399", "s": "#059669", "l": "#A7F3D0", "w": "#F8FAFC", "k": "#0B1220", "y": "#FBBF24"},
        "shapes": [
            ("ellipse", 16, 15, 12.5, 7.5, "b"),
            ("ellipse", 16, 11.5, 9.5, 7, "b"),
            ("ellipse", 16, 19.5, 12, 2.6, "s"),
            ("ellipse", 10.5, 9.5, 2.6, 1.6, "l"),
            ("line", 12, 6, 9.5, 1.5, 0.9, "s"),
            ("line", 20, 6, 22.5, 1.5, 0.9, "s"),
            ("circle", 9.5, 1.5, 1.2, "y"),
            ("circle", 22.5, 1.5, 1.2, "y"),
            ("circle", 12, 13, 1.9, "w"),
            ("circle", 20, 13, 1.9, "w"),
            ("circle", 12.5, 13.4, 0.95, "k"),
            ("circle", 20.5, 13.4, 0.95, "k"),
            ("line", 14, 17, 18, 17, 0.7, "k"),
            ("line", 6, 20, 3, 23, 0.8, "s"),
            ("line", 26, 20, 29, 23, 0.8, "s"),
            ("line", 10, 21.5, 8.5, 23.5, 0.8, "s"),
            ("line", 22, 21.5, 23.5, 23.5, 0.8, "s"),
        ],
    },
    {
        "name": "NULLPOINTER DRAGON",
        "hp": 300,
        "colors": {"b": "#A78BFA", "s": "#6D28D9", "l": "#DDD6FE", "w": "#F8FAFC", "k": "#0B1220", "y": "#FBBF24", "c": "#22D3EE"},
        "shapes": [
            ("poly", [(22, 17), (29, 13), (31, 24), (20, 24)], "s"),
            ("poly", [(5, 12), (11, 8), (19, 6), (25, 7), (29, 10), (29, 15), (23, 18), (13, 18), (7, 16)], "b"),
            ("poly", [(19, 6.5), (23, 0.5), (22, 7)], "l"),
            ("poly", [(24, 7.5), (30, 2), (27.5, 8.5)], "l"),
            ("poly", [(5, 12), (14, 14), (7, 16)], "k"),
            ("poly", [(7, 12.4), (8, 13.8), (9, 12.7)], "w"),
            ("poly", [(10, 13), (11, 14.2), (12, 13.3)], "w"),
            ("line", 9, 16.6, 22, 16.6, 0.6, "s"),
            ("circle", 18, 10.2, 1.7, "y"),
            ("line", 18, 9, 18, 11.4, 0.45, "k"),
            ("circle", 8, 10.6, 0.6, "k"),
            ("ring", 2.8, 14, 2.6, 0.7, "c"),
            ("line", 1, 16, 4.6, 12, 0.5, "c"),
            ("poly", [(26, 7.8), (28, 5.5), (28.2, 8.6)], "s"),
            ("poly", [(28.6, 10), (31, 8.5), (30, 11)], "s"),
        ],
    },
    {
        "name": "RACE CONDITION HYDRA",
        "hp": 600,
        "colors": {"b": "#2DD4BF", "s": "#0F766E", "l": "#99F6E4", "k": "#0B1220", "1": "#22D3EE", "2": "#C4B5FD", "3": "#F472B6"},
        "shapes": [
            ("ellipse", 16, 20.5, 11, 3.6, "s"),
            ("ellipse", 16, 19, 9.5, 3.4, "b"),
            ("line", 10, 18, 5.5, 9.5, 2.5, "b"),
            ("line", 16, 17, 16, 6.5, 2.5, "b"),
            ("line", 22, 18, 26.5, 9.5, 2.5, "b"),
            ("ellipse", 5, 8.2, 3.4, 2.3, "1"),
            ("ellipse", 16, 5.2, 3.4, 2.3, "2"),
            ("ellipse", 27, 8.2, 3.4, 2.3, "3"),
            ("circle", 3.8, 7.6, 0.75, "k"),
            ("circle", 14.8, 4.6, 0.75, "k"),
            ("circle", 28.2, 7.6, 0.75, "k"),
            ("line", 1.6, 9.4, 0.2, 10.2, 0.5, "1"),
            ("line", 30.4, 9.4, 31.8, 10.2, 0.5, "3"),
            ("ellipse", 13, 18.4, 2, 0.9, "l"),
        ],
    },
]
GRID = (32, 25)


def _inside(shape, x, y):
    kind = shape[0]
    if kind == "ellipse":
        _, cx, cy, rx, ry, _ = shape
        return ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1
    if kind == "circle":
        _, cx, cy, r, _ = shape
        return (x - cx) ** 2 + (y - cy) ** 2 <= r * r
    if kind == "ring":
        _, cx, cy, r, t, _ = shape
        return abs(math.hypot(x - cx, y - cy) - r) <= t
    if kind == "line":
        _, x1, y1, x2, y2, wdt, _ = shape
        dx, dy = x2 - x1, y2 - y1
        t = max(0.0, min(1.0, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy or 1)))
        return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy)) <= wdt
    if kind == "poly":
        pts = shape[1]
        inside = False
        j = len(pts) - 1
        for i in range(len(pts)):
            xi, yi = pts[i]
            xj, yj = pts[j]
            if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
                inside = not inside
            j = i
        return inside
    return False


def sprite(boss):
    """Rasteriza as formas do chefe numa grade: cada célula pega a cor da última forma que a cobre."""
    cells = {}
    for gy in range(GRID[1]):
        for gx in range(GRID[0]):
            x, y = gx + 0.5, gy + 0.5
            for shape in boss["shapes"]:
                if _inside(shape, x, y):
                    cells[(gx, gy)] = shape[-1]
    return cells


# ------------------------------------------------------------------ estado


def boss_for(stage):
    base = BOSSES[stage % len(BOSSES)]
    cycle = stage // len(BOSSES)
    return {"name": base["name"], "max": int(base["hp"] * (1.5 ** cycle)), "level": stage + 1, "index": stage % len(BOSSES)}


def new_state():
    boss = boss_for(0)
    return {"stage": 0, "hp": boss["max"], "hits": [], "hall": {}, "last": {}, "blessing": 0, "defeated": [], "replies": {}}


def roll(issue, login, salt=""):
    digest = hashlib.sha256(f"{issue}:{login}:{salt}".encode()).digest()
    return int.from_bytes(digest[:8], "big") / 2 ** 64


def strike(state, issue, login, action, now):
    """Aplica um golpe. Devolve o texto da resposta (Markdown) sem nada vindo do corpo da issue."""
    boss = boss_for(state["stage"])
    r1, r2 = roll(issue, login, "a"), roll(issue, login, "b")
    note = ""
    if action == "heal":
        state["blessing"] = 3
        dmg = 0
        line = f"✚ @{login} blessed the party: the next 3 hits deal ×1.5."
        state["hits"].insert(0, {"login": login, "kind": "heal", "dmg": 0, "at": now.isoformat()})
    else:
        if action == "attack":
            dmg = 8 + int(r1 * 9)
            if r2 < 0.10:
                dmg *= 2
                note = "CRIT"
        else:
            dmg = 4 + int(r1 * 21)
            if r2 < 0.15:
                dmg = int(dmg * 1.5)
                note = "SURGE"
        if state.get("blessing", 0) > 0:
            dmg = int(math.ceil(dmg * 1.5))
            state["blessing"] -= 1
            note = (note + " BLESSED").strip()
        dmg = min(dmg, state["hp"])
        state["hp"] -= dmg
        state["hall"][login] = state["hall"].get(login, 0) + dmg
        verb = "slashed" if action == "attack" else "cast a spell on"
        line = f"{'⚔' if action == 'attack' else '✦'} @{login} {verb} **{boss['name']}** for **{dmg}**" + (f" ({note})" if note else "") + f". HP {state['hp']}/{boss['max']}."
        state["hits"].insert(0, {"login": login, "kind": action, "dmg": dmg, "note": note, "at": now.isoformat()})
    state["hits"] = state["hits"][:5]
    state["last"][login] = now.isoformat()

    if state["hp"] <= 0:
        state["defeated"].append({"boss": boss["name"], "level": boss["level"], "by": login, "at": now.isoformat()})
        state["stage"] += 1
        nxt = boss_for(state["stage"])
        state["hp"] = nxt["max"]
        line += f"\n\n🏆 **{boss['name']} was defeated!** Final blow by @{login}. Next up: **{nxt['name']}** (LV {nxt['level']}, HP {nxt['max']})."
    return line


# ------------------------------------------------------------------ desenho


def esc(text):
    return str(text).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;").replace("'", "&apos;")


def render(state, theme):
    pal = THEMES[theme]
    dark = theme == "dark"
    boss = boss_for(state["stage"])
    art = BOSSES[boss["index"]]
    cells = sprite(art)
    pitch = 8
    sw, sh = GRID[0] * pitch, GRID[1] * pitch
    ox, oy = 14 + (440 - sw) / 2, 92
    by_color = {}
    for (gx, gy), key in cells.items():
        by_color.setdefault(key, []).append(f"M{ox + gx * pitch} {oy + gy * pitch}h{pitch - 1}v{pitch - 1}h-{pitch - 1}z")
    body = "".join(f'<path fill="{art["colors"][k]}" d="{"".join(v)}"/>' for k, v in by_color.items())
    flash = "".join(f'M{ox + gx * pitch} {oy + gy * pitch}h{pitch - 1}v{pitch - 1}h-{pitch - 1}z' for (gx, gy) in cells)

    pct = max(0.0, state["hp"] / boss["max"])
    bar_color = pal["ok"] if pct > 0.5 else (pal["gold"] if pct > 0.2 else pal["live"])
    last = state["hits"][0] if state["hits"] else None
    pop = ""
    if last and last["kind"] != "heal":
        label = f'-{last["dmg"]}' + (f' {last.get("note", "")}' if last.get("note") else "")
        pop = (
            f'<text x="{ox + sw - 10}" y="{oy + 30}" font-size="18" font-weight="700" text-anchor="middle" fill="{pal["gold"]}" opacity="0">{esc(label)}'
            f'<animate attributeName="opacity" dur="4s" repeatCount="indefinite" values="0;1;1;0;0" keyTimes="0;0.05;0.35;0.5;1"/>'
            f'<animateTransform attributeName="transform" type="translate" dur="4s" repeatCount="indefinite" values="0 0;0 -22;0 -22" keyTimes="0;0.5;1"/></text>'
        )

    def row(i, left, right, color, y0):
        y = y0 + i * 22
        return (
            f'<text x="476" y="{y}" font-size="12" fill="{pal["text"]}">{left}</text>'
            f'<text x="736" y="{y}" font-size="12" text-anchor="end" fill="{color}">{right}</text>'
        )

    hits = []
    for i, h in enumerate(state["hits"][:5]):
        icon = {"attack": "⚔", "spell": "✦", "heal": "✚"}[h["kind"]]
        right = "blessing" if h["kind"] == "heal" else f'{h["dmg"]}' + (f' {h.get("note", "")}' if h.get("note") else "")
        hits.append(row(i, f'{icon} @{esc(h["login"])}', esc(right), pal["gold"] if h.get("note") else pal["muted"], 120))
    if not hits:
        hits.append(f'<text x="476" y="120" font-size="12" fill="{pal["muted"]}">No hits yet. Be the first adventurer.</text>')

    hall = sorted(state["hall"].items(), key=lambda kv: (-kv[1], kv[0]))[:5]
    fame = []
    for i, (login, dmg) in enumerate(hall):
        y = 120 + i * 22
        fame.append(
            f'<text x="780" y="{y}" font-size="12" fill="{pal["gold"] if i == 0 else pal["muted"]}">{i + 1}.</text>'
            f'<text x="800" y="{y}" font-size="12" fill="{pal["text"]}">@{esc(login)}</text>'
            f'<text x="1006" y="{y}" font-size="12" text-anchor="end" fill="{pal["muted"]}">{dmg}</text>'
        )
    if not fame:
        fame.append(f'<text x="780" y="120" font-size="12" fill="{pal["muted"]}">Empty. Glory awaits.</text>')

    blessing = (
        f'<text x="476" y="262" font-size="11" fill="{pal["ok"]}">✚ Party blessed: next {state["blessing"]} hit(s) ×1.5</text>'
        if state.get("blessing") else ""
    )
    defeated = len(state["defeated"])
    last_kill = state["defeated"][-1] if state["defeated"] else None
    kill_text = f'Last kill: {esc(last_kill["boss"])} by @{esc(last_kill["by"])}' if last_kill else "No boss has fallen yet."

    return "".join([
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="{FONT}" '
        f'role="img" aria-label="Guild raid: {esc(boss["name"])}, HP {state["hp"]} of {boss["max"]}">',
        f'<rect width="{W}" height="{H}" rx="18" fill="{pal["bg"]}"/>',
        f'<rect x="1.5" y="1.5" width="{W - 3}" height="{H - 3}" rx="16.5" fill="none" stroke="{pal["stroke"]}" stroke-width="1.5"/>',
        f'<text x="22" y="31" font-size="11" letter-spacing="1.5" fill="{pal["cyan"]}">GUILD.RAID</text>',
        f'<text x="{W / 2:.0f}" y="32" text-anchor="middle" font-size="12" fill="{pal["muted"]}">boss #{boss["level"]} · {defeated} defeated</text>',
        f'<circle cx="{W - 70}" cy="27" r="3.5" fill="{pal["live"]}"><animate attributeName="opacity" dur="1.6s" repeatCount="indefinite" values="1;0.25;1"/></circle>',
        f'<text x="{W - 18}" y="31" text-anchor="end" font-size="11" fill="{pal["live"]}">OPEN</text>',
        f'<line x1="14" y1="46" x2="{W - 14}" y2="46" stroke="{pal["frame"]}"/>',
        # arena
        f'<rect x="14" y="60" width="440" height="{H - 74}" rx="12" fill="{pal["panel"]}" stroke="{pal["frame"]}"/>',
        f'<text x="28" y="82" font-size="11" letter-spacing="1.5" fill="{pal["cyan"]}">ARENA</text>',
        f'<ellipse cx="{ox + sw / 2}" cy="{oy + sh + 4}" rx="{sw * 0.42:.0f}" ry="9" fill="#000000" fill-opacity="{0.45 if dark else 0.12}"/>',
        f'<g><animateTransform attributeName="transform" type="translate" dur="2.6s" repeatCount="indefinite" values="0 0;0 -5;0 0" '
        f'calcMode="spline" keySplines="0.45 0 0.55 1;0.45 0 0.55 1"/>',
        body,
        # clarão de golpe, de tempos em tempos
        f'<path fill="#FFFFFF" opacity="0" d="{flash}"><animate attributeName="opacity" dur="4s" repeatCount="indefinite" '
        f'values="0;0.75;0;0" keyTimes="0;0.03;0.12;1"/></path>',
        "</g>",
        pop,
        f'<text x="28" y="{H - 54}" font-size="15" font-weight="700" letter-spacing="1.5" fill="{pal["text"]}">{esc(boss["name"])}</text>',
        f'<text x="440" y="{H - 54}" font-size="11" text-anchor="end" fill="{pal["gold"]}">LV {boss["level"]}</text>',
        f'<rect x="28" y="{H - 44}" width="412" height="10" rx="5" fill="{pal["dim"]}" fill-opacity="0.25"/>',
        f'<rect x="28" y="{H - 44}" width="{412 * pct:.1f}" height="10" rx="5" fill="{bar_color}"/>',
        f'<text x="440" y="{H - 22}" font-size="10" text-anchor="end" fill="{pal["muted"]}">HP {state["hp"]} / {boss["max"]}</text>',
        # registros
        f'<rect x="466" y="60" width="290" height="{H - 74}" rx="12" fill="{pal["panel"]}" stroke="{pal["frame"]}"/>',
        f'<text x="476" y="86" font-size="11" letter-spacing="1.5" fill="{pal["cyan"]}">LAST HITS</text>',
        *hits,
        blessing,
        f'<text x="476" y="{H - 40}" font-size="10" fill="{pal["dim"]}">1 hit per hour per adventurer</text>',
        f'<text x="476" y="{H - 24}" font-size="10" fill="{pal["dim"]}">accounts older than 7 days</text>',
        f'<rect x="768" y="60" width="258" height="{H - 74}" rx="12" fill="{pal["panel"]}" stroke="{pal["frame"]}"/>',
        f'<text x="780" y="86" font-size="11" letter-spacing="1.5" fill="{pal["gold"]}">HALL OF FAME</text>',
        *fame,
        f'<text x="780" y="{H - 24}" font-size="10" fill="{pal["dim"]}">{kill_text}</text>',
        "</svg>",
    ])


# ------------------------------------------------------------------ botões do README (gerados uma vez)

ICONS = {
    "attack": [".......##", "......###", ".....###.", ".#..###..", "..####...", "...##....", "..#.##...", ".#.......", "#........"],
    "spell": ["....#....", "....#....", "...###...", "..#####..", "#########", "..#####..", "...###...", "....#....", "....#...."],
    "heal": ["...###...", "...###...", "...###...", "#########", "#########", "#########", "...###...", "...###...", "...###..."],
}
BUTTONS = [
    ("attack", "ATTACK", "8-16 dmg · 10% crit", "live", 0.0),
    ("spell", "CAST SPELL", "4-24 dmg · 15% surge", "violet", 1.2),
    ("heal", "HEAL", "blesses next 3 hits ×1.5", "ok", 2.4),
]


def button(kind, label, hint, tone, delay, theme):
    pal = THEMES[theme]
    color = pal[tone]
    bw, bh, px = 248, 56, 3
    icon = "".join(
        f"M{16 + x * px} {14 + y * px}h{px}v{px}h-{px}z"
        for y, line in enumerate(ICONS[kind]) for x, ch in enumerate(line) if ch == "#"
    )
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{bw}" height="{bh}" viewBox="0 0 {bw} {bh}" font-family="{FONT}" '
        f'role="img" aria-label="{label}">'
        f'<defs><clipPath id="b"><rect x="1" y="1" width="{bw - 2}" height="{bh - 2}" rx="11"/></clipPath>'
        f'<linearGradient id="s" x1="0" x2="1"><stop offset="0" stop-color="{color}" stop-opacity="0"/>'
        f'<stop offset="0.5" stop-color="{color}" stop-opacity="0.28"/><stop offset="1" stop-color="{color}" stop-opacity="0"/></linearGradient></defs>'
        f'<rect x="1" y="1" width="{bw - 2}" height="{bh - 2}" rx="11" fill="{pal["panel"]}" stroke="{color}" stroke-opacity="0.7" stroke-width="1.5"/>'
        f'<g clip-path="url(#b)"><rect x="-90" y="0" width="80" height="{bh}" fill="url(#s)" transform="skewX(-20)">'
        f'<animate attributeName="x" dur="3.6s" begin="{delay}s" repeatCount="indefinite" values="-90;{bw + 40};{bw + 40}" keyTimes="0;0.4;1"/></rect></g>'
        f'<path fill="{color}" d="{icon}"><animate attributeName="opacity" dur="2.4s" begin="{delay}s" repeatCount="indefinite" values="1;0.55;1"/></path>'
        f'<text x="56" y="27" font-size="15" font-weight="700" letter-spacing="2" fill="{pal["text"]}">{label}</text>'
        f'<text x="56" y="43" font-size="10" fill="{pal["muted"]}">{hint}</text>'
        f'<path d="M{bw - 26} 22l6 6-6 6" fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>'
        "</svg>"
    )


def write_buttons(out_dir):
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    for kind, label, hint, tone, delay in BUTTONS:
        for theme in ("dark", "light"):
            (out / f"btn-{kind}-{theme}.svg").write_text(button(kind, label, hint, tone, delay, theme), encoding="utf-8")


def write_svgs(state, state_dir):
    out = Path(state_dir) / "assets"
    out.mkdir(parents=True, exist_ok=True)
    for theme in ("dark", "light"):
        (out / f"raid-{theme}.svg").write_text(render(state, theme), encoding="utf-8")


# ------------------------------------------------------------------ GitHub


def api(method, path, body=None):
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN", "")
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"{API}{path}", data=data, method=method, headers={
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "User-Agent": "guild-raid",
        **({"Content-Type": "application/json"} if data else {}),
    })
    with urllib.request.urlopen(req, timeout=20) as r:
        raw = r.read()
    return json.loads(raw) if raw else None


def account_age_ok(login, now):
    try:
        created = api("GET", f"/users/{login}")["created_at"]
    except Exception as exc:  # API fora do ar: não bloqueia o golpe
        print(f"warn: não deu para checar a idade de {login}: {exc}", file=sys.stderr)
        return True
    return now - datetime.fromisoformat(created.replace("Z", "+00:00")) >= MIN_ACCOUNT_AGE


HELP = (
    "This issue looks like a raid command, but the title must be exactly `raid|attack`, `raid|spell` or `raid|heal`.\n\n"
    "Use the buttons on the profile README and submit the issue without editing the title. Closing this one."
)


def decide(state, number, login, user, title, now):
    """Resposta para uma issue de raid; aplica o golpe no estado quando ele vale."""
    if not LOGIN_RE.match(login) or user.get("type") != "User":
        return "Only user accounts can join the raid. Closing."
    action = ACTIONS.get(title.split("|", 1)[1].strip())
    if action is None:
        return HELP
    last = state["last"].get(login)
    if last and now - datetime.fromisoformat(last) < COOLDOWN:
        wait = COOLDOWN - (now - datetime.fromisoformat(last))
        minutes = max(1, int(wait.total_seconds() // 60))
        return f"@{login}, you're still catching your breath. Next hit in about {minutes} min."
    if not account_age_ok(login, now):
        return f"@{login}, the guild only accepts accounts older than 7 days. See you soon!"
    text = strike(state, number, login, action, now)
    return text + "\n\n<sub>Rolled by the guild bot · this issue closes itself.</sub>"


def resolve(args):
    repo = os.environ["GITHUB_REPOSITORY"]
    state_path = Path(args.state) / "raid.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else new_state()
    now = datetime.now(timezone.utc)

    issues = api("GET", f"/repos/{repo}/issues?state=open&per_page=100&sort=created&direction=asc") or []
    outbox = []
    for issue in issues:
        if "pull_request" in issue:
            continue
        title = (issue.get("title") or "").strip().lower()
        if not title.startswith("raid|"):
            continue
        number = int(issue["number"])
        user = issue.get("user") or {}
        login = str(user.get("login", ""))
        replies = state.setdefault("replies", {})
        if str(number) in replies:
            # Estado já publicado numa execução anterior, mas a resposta não saiu: repete a mesma.
            outbox.append({"number": number, "body": replies[str(number)]})
            continue
        outbox.append({"number": number, "body": decide(state, number, login, user, title, now)})
        replies[str(number)] = outbox[-1]["body"]
        while len(replies) > 60:
            replies.pop(next(iter(replies)))

    state_path.parent.mkdir(parents=True, exist_ok=True)
    state_path.write_text(json.dumps(state, indent=1), encoding="utf-8")
    write_svgs(state, args.state)
    Path(args.outbox).write_text(json.dumps(outbox), encoding="utf-8")
    print(f"{len(outbox)} issue(s) resolvida(s); chefe {boss_for(state['stage'])['name']} HP {state['hp']}")


def reply(args):
    repo = os.environ["GITHUB_REPOSITORY"]
    outbox = json.loads(Path(args.outbox).read_text(encoding="utf-8"))
    for item in outbox:
        number = int(item["number"])
        try:
            api("POST", f"/repos/{repo}/issues/{number}/comments", {"body": item["body"]})
            api("PATCH", f"/repos/{repo}/issues/{number}", {"state": "closed", "state_reason": "completed"})
            print(f"#{number} respondida e fechada")
        except Exception as exc:
            # Uma issue travada ou apagada não impede as outras. Se ficou aberta, a próxima
            # execução repete a mesma resposta (guardada no estado), sem golpe em dobro.
            print(f"::warning::#{number} não respondida: {exc}")


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("resolve", "init", "render"):
        p = sub.add_parser(name)
        p.add_argument("--state", required=True)
        if name == "resolve":
            p.add_argument("--outbox", default="outbox.json")
    p = sub.add_parser("reply")
    p.add_argument("--outbox", default="outbox.json")
    p = sub.add_parser("buttons")
    p.add_argument("--out", default=str(ROOT / "assets" / "raid"))
    args = parser.parse_args()

    if args.cmd == "resolve":
        resolve(args)
    elif args.cmd == "reply":
        reply(args)
    elif args.cmd == "buttons":
        write_buttons(args.out)
    else:
        state_path = Path(args.state) / "raid.json"
        if args.cmd == "init" or not state_path.exists():
            state_path.parent.mkdir(parents=True, exist_ok=True)
            state_path.write_text(json.dumps(new_state(), indent=1), encoding="utf-8")
        state = json.loads(state_path.read_text(encoding="utf-8"))
        write_svgs(state, args.state)
        print(f"estado em {state_path}")


if __name__ == "__main__":
    main()
