"""Diagnostic de qualité des captures, sans décision biométrique."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from io import BytesIO
from typing import Literal

import numpy as np
from PIL import Image, ImageOps, UnidentifiedImageError


@dataclass(frozen=True)
class ImageQuality:
    modality: str
    width: int
    height: int
    mean_brightness: float
    median_brightness: float
    brightness_p10: float
    brightness_p90: float
    contrast_p90_p10: float
    dark_fraction: float
    bright_fraction: float
    focus_variance: float
    diagnostic_only: bool = True

    def as_dict(self) -> dict:
        return asdict(self)


def inspect_image_quality(
    image_bytes: bytes,
    modality: Literal["face", "fingerprint"],
    *,
    max_bytes: int = 10 * 1024 * 1024,
) -> ImageQuality:
    """Décrit une image plein cadre sans l'accepter ou la refuser métier."""
    if modality not in ("face", "fingerprint"):
        raise ValueError("INVALID_MODALITY")
    if not isinstance(image_bytes, bytes) or not image_bytes or len(image_bytes) > max_bytes:
        raise ValueError("INVALID_IMAGE")
    try:
        with Image.open(BytesIO(image_bytes)) as source:
            source.verify()
        with Image.open(BytesIO(image_bytes)) as source:
            oriented = ImageOps.exif_transpose(source)
            if oriented.width < 2 or oriented.height < 2:
                raise ValueError("INVALID_IMAGE_DIMENSIONS")
            if oriented.width * oriented.height > 20_000_000:
                raise ValueError("INVALID_IMAGE_DIMENSIONS")
            grayscale = np.asarray(oriented.convert("L"), dtype=np.float32)
    except (UnidentifiedImageError, OSError, SyntaxError) as error:
        raise ValueError("INVALID_IMAGE") from error

    if not np.isfinite(grayscale).all():
        raise ValueError("INVALID_IMAGE")
    ten, ninety = np.percentile(grayscale, (10, 90))
    if min(grayscale.shape) >= 3:
        center = grayscale[1:-1, 1:-1]
        laplacian = (
            -4.0 * center
            + grayscale[:-2, 1:-1]
            + grayscale[2:, 1:-1]
            + grayscale[1:-1, :-2]
            + grayscale[1:-1, 2:]
        )
        focus = float(np.var(laplacian, dtype=np.float64))
    else:
        focus = 0.0
    return ImageQuality(
        modality=modality,
        width=int(grayscale.shape[1]),
        height=int(grayscale.shape[0]),
        mean_brightness=float(np.mean(grayscale)),
        median_brightness=float(np.median(grayscale)),
        brightness_p10=float(ten),
        brightness_p90=float(ninety),
        contrast_p90_p10=float(ninety - ten),
        dark_fraction=float(np.mean(grayscale <= 20)),
        bright_fraction=float(np.mean(grayscale >= 235)),
        focus_variance=focus,
    )
