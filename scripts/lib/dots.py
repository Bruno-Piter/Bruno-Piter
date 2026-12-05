"""Arte em pontos: recorte com alpha -> grade de células, dither e mosaico de cor."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter


def floyd_steinberg(gray: np.ndarray) -> np.ndarray:
    """gray em 0..1 (1 = branco). Devolve True onde há tinta."""
    img = gray.astype(np.float64).copy()
    h, w = img.shape
    out = np.zeros((h, w), dtype=bool)
    for y in range(h):
        forward = y % 2 == 0
        xs = range(w) if forward else range(w - 1, -1, -1)
        step = 1 if forward else -1
        for x in xs:
            old = img[y, x]
            new = 1.0 if old >= 0.5 else 0.0
            out[y, x] = new < 0.5
            err = old - new
            xn = x + step
            if 0 <= xn < w:
                img[y, xn] += err * 7 / 16
            if y + 1 < h:
                img[y + 1, x] += err * 5 / 16
                xb = x - step
                if 0 <= xb < w:
                    img[y + 1, xb] += err * 3 / 16
                if 0 <= xn < w:
                    img[y + 1, xn] += err * 1 / 16
    return out


def take_crop(arr: np.ndarray, box, fill):
    y0, x0, y1, x1 = box
    h, w = arr.shape[:2]
    oh = max(1, int(round(y1 - y0)))
    ow = max(1, int(round(x1 - x0)))
    shape = (oh, ow) if arr.ndim == 2 else (oh, ow, arr.shape[2])
    out = np.full(shape, fill, dtype=arr.dtype)
    sy0 = max(0, int(math.floor(y0)))
    sx0 = max(0, int(math.floor(x0)))
    sy1 = min(h, int(math.ceil(y1)))
    sx1 = min(w, int(math.ceil(x1)))
    dy0 = sy0 - int(math.floor(y0))
    dx0 = sx0 - int(math.floor(x0))
    patch = arr[sy0:sy1, sx0:sx1]
    y_end = min(oh, dy0 + patch.shape[0])
    x_end = min(ow, dx0 + patch.shape[1])
    out[dy0:y_end, dx0:x_end] = patch[: y_end - dy0, : x_end - dx0]
    return out


def fit_box(mask: np.ndarray, aspect: float, pad: float = 0.03) -> tuple[float, float, float, float]:
    """Caixa em volta do sujeito com a proporção da grade, sem cortar nada (cresce o lado curto)."""
    ys, xs = np.nonzero(mask)
    y0, y1 = float(ys.min()), float(ys.max() + 1)
    x0, x1 = float(xs.min()), float(xs.max() + 1)
    py = (y1 - y0) * pad
    px = (x1 - x0) * pad
    y0, y1, x0, x1 = y0 - py, y1 + py, x0 - px, x1 + px
    h, w = y1 - y0, x1 - x0
    if w / h > aspect:
        grow = (w / aspect - h) / 2
        y0, y1 = y0 - grow, y1 + grow
    else:
        grow = (h * aspect - w) / 2
        x0, x1 = x0 - grow, x1 + grow
    return y0, x0, y1, x1


@dataclass
class Cells:
    """Imagem reduzida à grade: cor, alpha, cinza e quanto cada célula some na borda cortada."""

    rgb: np.ndarray  # (rows, cols, 3) 0..255
    mask: np.ndarray  # (rows, cols) bool
    gray: np.ndarray  # (rows, cols) 0..1
    fade: np.ndarray  # (rows, cols) 0..1


def load_cells(
    path: Path,
    cols: int,
    rows: int,
    fade_px: tuple[int, int] = (70, 90),
    crop: tuple[int, int, int, int] | None = None,
    pad: float = 0.01,
) -> Cells:
    """Lê um PNG com alpha e devolve as células. `crop` (x0, y0, x1, y1) limita a arte; `fade_px`
    (direita, baixo): faixa junto à borda cortada onde os pontos rareiam, para não acabar numa reta."""
    im = Image.open(path).convert("RGBA")
    arr = np.asarray(im).copy()
    src_h, src_w = arr.shape[:2]
    edge_x, edge_y = src_w, src_h
    if crop:
        x0c, y0c, x1c, y1c = crop
        keep = np.zeros((src_h, src_w), dtype=bool)
        keep[y0c:y1c, x0c:x1c] = True
        arr[~keep, 3] = 0
        edge_x, edge_y = min(src_w, x1c), min(src_h, y1c)
    alpha = arr[..., 3] > 127
    box = fit_box(alpha, cols / rows, pad)
    y0, x0, _, _ = box

    pic = Image.fromarray(take_crop(arr[..., :3], box, 0), "RGB")
    pic = ImageEnhance.Contrast(pic).enhance(1.12)
    pic = pic.filter(ImageFilter.UnsharpMask(radius=1.6, percent=120, threshold=2))
    small = np.asarray(pic.resize((cols, rows), Image.Resampling.LANCZOS)).astype(np.float64)

    a = Image.fromarray(take_crop(arr[..., 3], box, 0), "L").resize((cols, rows), Image.Resampling.BOX)
    mask = np.asarray(a) > 140

    crop_h, crop_w = take_crop(alpha, box, False).shape
    gy, gx = np.mgrid[0:rows, 0:cols]
    sx = x0 + (gx + 0.5) * crop_w / cols
    sy = y0 + (gy + 0.5) * crop_h / rows
    fx = np.clip((sx - (edge_x - fade_px[0])) / fade_px[0], 0, 1)
    fy = np.clip((sy - (edge_y - fade_px[1])) / fade_px[1], 0, 1)
    fade = np.maximum(fx, fy) ** 1.4

    gray = (0.2126 * small[..., 0] + 0.7152 * small[..., 1] + 0.0722 * small[..., 2]) / 255.0
    return Cells(rgb=small, mask=mask, gray=gray, fade=fade)


def anime_tone(gray: np.ndarray) -> np.ndarray:
    """Para arte de anime: contorno e cabelo viram tinta cheia, pele quase some, meio-tom em grão."""
    out = np.clip((gray - 0.08) / 0.84, 0, 1)
    out = out ** 0.9
    out[gray >= 0.9] = 1.0
    out[gray <= 0.16] *= 0.6
    return np.clip(out, 0, 1)


def thin_by_fade(keep: np.ndarray, fade: np.ndarray, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return keep & (rng.random(fade.shape) >= fade)


def kmeans_colors(colors: np.ndarray, k: int, seed: int, iters: int = 20) -> tuple[np.ndarray, np.ndarray]:
    rng = np.random.default_rng(seed)
    k = min(k, len(colors))
    centers = colors[rng.choice(len(colors), k, replace=False)].astype(np.float64)
    labels = np.zeros(len(colors), dtype=np.int32)
    for _ in range(iters):
        dist = ((colors[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        labels = dist.argmin(axis=1)
        for j in range(k):
            chosen = labels == j
            if chosen.any():
                centers[j] = colors[chosen].mean(axis=0)
    return labels, centers
