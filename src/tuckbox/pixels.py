"""Decode a card image to RGBA pixels, in memory.

Nothing here writes a file. libarcana has no image decoder, so its extractor takes pixels and
this is where they come from.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray
from PIL import Image

# What Pillow decodes here. An SVG (DECK.md §6.2) or ANSI root has no pixels to extract from.
RASTER_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".avif", ".gif"}


@dataclass(frozen=True)
class RgbaPixels:
    """Row-major RGBA, 8 bits a channel, flattened and read-only."""

    data: NDArray[np.uint8]
    width: int
    height: int


def decode_to_rgba(path: Path) -> RgbaPixels:
    with Image.open(path) as image:
        converted = image.convert("RGBA")
        data = np.ascontiguousarray(np.asarray(converted, dtype=np.uint8)).reshape(-1)
    data.flags.writeable = False
    return RgbaPixels(data, converted.width, converted.height)
