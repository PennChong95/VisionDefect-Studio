from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image, UnidentifiedImageError


@dataclass(frozen=True)
class ImageMetadata:
    width: int
    height: int


def read_image_metadata(path: Path) -> ImageMetadata | None:
    try:
        with Image.open(path) as image:
            image.verify()
        with Image.open(path) as image:
            width, height = image.size
    except (OSError, UnidentifiedImageError):
        return None
    return ImageMetadata(width=width, height=height)


def create_thumbnail(source_path: Path, destination_path: Path, max_size: int = 160) -> None:
    destination_path.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(source_path) as image:
        image.thumbnail((max_size, max_size))
        image.convert("RGB").save(destination_path, format="JPEG", quality=85)
