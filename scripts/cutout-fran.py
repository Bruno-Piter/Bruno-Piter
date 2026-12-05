#!/usr/bin/env python3
"""Recorta a Fran do fundo amarelo: assets/fran.png -> assets/fran-cutout.png (RGBA).

Roda uma vez, local. O fundo é amarelo-laranja e encosta nas bordas de cima e da esquerda;
o contorno escuro do anime segura o preenchimento. O cartão tem borda dourada colada no fundo,
sem contorno, então o polígono dele fica protegido.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "assets" / "fran.png"
OUT = ROOT / "assets" / "fran-cutout.png"
CARD = [(52, 348), (206, 339), (213, 446), (58, 456)]


def main() -> None:
    im = Image.open(SRC).convert("RGB")
    rgb = np.asarray(im).astype(np.int32)
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    h, w = r.shape

    bgish = (r > 170) & (g > 100) & ((r - b) > 45)
    card = Image.new("L", (w, h), 0)
    ImageDraw.Draw(card).polygon(CARD, fill=255)
    bgish &= ~(np.asarray(card) > 0)

    labels, _ = ndimage.label(bgish)
    border = np.zeros_like(bgish)
    border[0, :] = True
    border[:, 0] = True
    touching = np.unique(labels[border & bgish])
    background = np.isin(labels, touching[touching > 0])

    subject = ndimage.binary_opening(~background, iterations=1)
    lab, _ = ndimage.label(subject)
    sizes = np.bincount(lab.ravel())
    sizes[0] = 0
    subject = np.isin(lab, np.nonzero(sizes > 1500)[0])

    holes = ndimage.binary_fill_holes(subject) & ~subject
    hl, _ = ndimage.label(holes)
    hs = np.bincount(hl.ravel())
    hs[0] = 0
    subject |= np.isin(hl, np.nonzero((hs > 0) & (hs < 400))[0])

    yl, _ = ndimage.label(bgish & subject)
    ys = np.bincount(yl.ravel())
    ys[0] = 0
    subject &= ~np.isin(yl, np.nonzero(ys > 250)[0])
    subject = ndimage.binary_opening(subject, iterations=1)

    alpha = Image.fromarray((subject * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6))
    out = im.copy()
    out.putalpha(alpha)
    out.save(OUT, optimize=True)
    print(f"{OUT.name}: sujeito {subject.mean():.1%} da imagem")


if __name__ == "__main__":
    main()
