"""Pré-gera a Fran pequena (em pontos LED) para o cartão de aventureiro.

O cartão é gerado todo dia pelo Action só com biblioteca padrão, então os pontos saem daqui
uma vez, com a mesma receita do VISUAL.MAP, e ficam em assets/data/fran-mini.json.

Uso (precisa de numpy, scipy e pillow): python scripts/bake-fran-mini.py
"""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import numpy as np
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
COLS = 84

spec = importlib.util.spec_from_file_location("banner", ROOT / "scripts" / "generate-banner.py")
banner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(banner)


def main() -> None:
    rows = banner.rows_for(COLS)
    cells = banner.load_cells(banner.ART, COLS, rows, crop=banner.ART_CROP, fade_px=(16, 18))
    # Em tamanho pequeno a franja amarela do recorte vira um contorno sujo: tira uma camada da borda.
    cells.mask = ndimage.binary_erosion(cells.mask, iterations=1)
    out = {"cols": COLS, "rows": rows, "themes": {}}
    for theme in ("dark", "light"):
        dots, index, colors = banner.fran_dots(cells, "led", theme)
        ys, xs = np.nonzero(dots)
        out["themes"][theme] = {
            "colors": colors,
            # [coluna, linha, cor] de cada ponto aceso
            "dots": [[int(x), int(y), int(index[y, x])] for y, x in zip(ys, xs)],
        }
        print(f"{theme}: {len(xs)} pontos, {len(colors)} cores")
    path = ROOT / "assets" / "data" / "fran-mini.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, separators=(",", ":")), encoding="utf-8")
    print(f"{path.relative_to(ROOT)}: {path.stat().st_size / 1024:.0f} KB")


if __name__ == "__main__":
    main()
