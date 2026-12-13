"""The palette extractor behind every surrogate in records/, used by tools/surrogate.py.

Works on pixels in memory. It never writes an image, a crop, a thumbnail, a hash, a size or a
dimension of a scan.

Algorithm:
  - drop pixels with alpha < 128 (the scans' rounded corners are transparent)
  - box-downsample in memory to 160 px tall (Image.reduce-style resize, BOX filter, in sRGB)
  - convert to OKLab; k-means, k=5, k-means++ init from numpy default_rng(seed=0), 50 iters
  - centroids back to sRGB, rounded, clamped; order by cluster population, largest first
"""

from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image

type Floats = NDArray[np.float64]

K = 5
WORK_HEIGHT = 160
SEED = 0
ITERS = 50


def srgb_to_linear(c: Floats) -> Floats:
    c = c / 255.0
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def linear_to_srgb(c: Floats) -> Floats:
    c = np.clip(c, 0.0, 1.0)
    return np.where(c <= 0.0031308, 12.92 * c, 1.055 * c ** (1 / 2.4) - 0.055) * 255.0


M1 = np.array(
    [
        [0.4122214708, 0.5363325363, 0.0514459929],
        [0.2119034982, 0.6806995451, 0.1073969566],
        [0.0883024619, 0.2817188376, 0.6299787005],
    ]
)
M2 = np.array(
    [
        [0.2104542553, 0.7936177850, -0.0040720468],
        [1.9779984951, -2.4285922050, 0.4505937099],
        [0.0259040371, 0.7827717662, -0.8086757660],
    ]
)


def srgb_to_oklab(rgb: Floats) -> Floats:
    lms = srgb_to_linear(rgb) @ M1.T
    return np.cbrt(lms) @ M2.T


def oklab_to_srgb(lab: Floats) -> Floats:
    lms = (lab @ np.linalg.inv(M2).T) ** 3
    return linear_to_srgb(lms @ np.linalg.inv(M1).T)


def pixels(path: Path) -> tuple[Floats, Image.Image]:
    im = Image.open(path).convert("RGBA")
    w = max(1, round(im.width * WORK_HEIGHT / im.height))
    im = im.resize((w, WORK_HEIGHT), Image.Resampling.BOX)
    a = np.asarray(im, dtype=float).reshape(-1, 4)
    return a[a[:, 3] >= 128][:, :3], im


def kmeans(lab: Floats, k: int, rng: np.random.Generator) -> tuple[Floats, NDArray[np.intp]]:
    seeds = [lab[rng.integers(len(lab))]]
    for _ in range(1, k):
        d = np.min([np.sum((lab - c) ** 2, axis=1) for c in seeds], axis=0)
        seeds.append(lab[rng.choice(len(lab), p=d / d.sum())])
    centres = np.array(seeds)
    label = np.argmin(((lab[:, None, :] - centres[None]) ** 2).sum(-1), axis=1)
    for _ in range(ITERS):
        label = np.argmin(((lab[:, None, :] - centres[None]) ** 2).sum(-1), axis=1)
        new = np.array(
            [lab[label == j].mean(0) if np.any(label == j) else centres[j] for j in range(k)]
        )
        if np.allclose(new, centres):
            break
        centres = new
    counts = np.bincount(label, minlength=k)
    order = np.argsort(-counts, kind="stable")
    return centres[order], counts[order]


def hexes(rgbs: Floats) -> list[str]:
    out = []
    for c in rgbs:
        r, g, b = (round(float(v)) for v in np.clip(c, 0, 255))
        out.append(f"#{r:02x}{g:02x}{b:02x}")
    return out
