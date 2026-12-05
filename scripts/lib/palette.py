"""Paleta única das peças do README: as mesmas cores do portfólio (ciano e violeta sobre o void)."""

from __future__ import annotations

FONT = "ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace"

THEMES: dict[str, dict] = {
    "dark": {
        "bg": "#070B16",
        "panel": "#0C1428",
        "cyan": "#22D3EE",
        "violet": "#C4B5FD",
        "violet_deep": "#9D4EDD",
        "pink": "#FF5FB0",
        "gold": "#FBBF24",
        "ok": "#34D399",
        "text": "#E2E8F0",
        "muted": "#94A3B8",
        "dim": "#64748B",
        "stroke": "rgba(34,211,238,0.55)",
        "frame": "rgba(34,211,238,0.32)",
        "live": "#FB7185",
        "rgb": (196, 181, 253),
        "bg_rgb": (7, 11, 22),
        "panel_rgb": (12, 20, 40),
        "cyan_rgb": (34, 211, 238),
        "keyword": "#FB7185",
        "string": "#34D399",
        "tag": "#7DD3FC",
        "comment": "#64748B",
        "punct": "#94A3B8",
        "plain": "#E2E8F0",
    },
    "light": {
        "bg": "#F8FAFC",
        "panel": "#FFFFFF",
        "cyan": "#0891B2",
        "violet": "#6D28D9",
        "violet_deep": "#7C3AED",
        "pink": "#DB2777",
        "gold": "#B45309",
        "ok": "#059669",
        "text": "#0F172A",
        "muted": "#475569",
        "dim": "#94A3B8",
        "stroke": "rgba(8,145,178,0.5)",
        "frame": "rgba(8,145,178,0.35)",
        "live": "#E11D48",
        "rgb": (109, 40, 217),
        "bg_rgb": (248, 250, 252),
        "panel_rgb": (255, 255, 255),
        "cyan_rgb": (8, 145, 178),
        "keyword": "#E11D48",
        "string": "#047857",
        "tag": "#0369A1",
        "comment": "#94A3B8",
        "punct": "#64748B",
        "plain": "#0F172A",
    },
}


def hex_rgb(value: str) -> tuple[int, int, int]:
    value = value.lstrip("#")
    return int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16)


def rgb_hex(rgb) -> str:
    r, g, b = (max(0, min(255, int(round(c)))) for c in rgb[:3])
    return f"#{r:02X}{g:02X}{b:02X}"
