from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


@dataclass
class AugmentationConfig:
    vertical_flip: bool = True
    horizontal_flip: bool = True
    vertical_rotate: bool = False
    center_symmetric_rotate: bool = True
    light_rotate: bool = False
    rotate_angle_min: float = -10.0
    rotate_angle_max: float = 10.0
    rotate_interval: int = 1
    translate: bool = False
    translate_y: float = 0.010
    translate_x: float = 0.010
    scale: bool = False
    scale_min: float = 0.90
    scale_max: float = 1.10
    brightness: bool = False
    brightness_min: float = 0.90
    brightness_max: float = 1.10
    contrast: bool = False
    contrast_min: float = 0.90
    contrast_max: float = 1.10

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AugmentationConfig:
        return cls(**{key: data.get(key, getattr(cls(), key)) for key in asdict(cls()).keys()})


@dataclass
class TrainConfig:
    model_arch: str = "complex"
    image_size: int = 512
    epochs: int = 800
    batch_size: int = 4
    device: str = "auto"
    workers: int = 0
    learning_rate: float = 0.01
    pretrained: bool = True
    early_stop_patience: int = 30
    split_train: int = 80
    split_val: int = 20
    split_test: int = 0
    split_seed: int = 42
    augmentation: AugmentationConfig | None = None

    @classmethod
    def default(cls) -> TrainConfig:
        return cls(augmentation=AugmentationConfig())

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["augmentation"] = asdict(self.augmentation or AugmentationConfig())
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TrainConfig:
        augmentation = AugmentationConfig.from_dict(data.get("augmentation", {}))
        return cls(
            model_arch=str(data.get("model_arch", "complex")),
            image_size=int(data.get("image_size", 512)),
            epochs=int(data.get("epochs", 800)),
            batch_size=int(data.get("batch_size", 4)),
            device=str(data.get("device", "auto")),
            workers=int(data.get("workers", 0)),
            learning_rate=float(data.get("learning_rate", 0.01)),
            pretrained=bool(data.get("pretrained", True)),
            early_stop_patience=int(data.get("early_stop_patience", 30)),
            split_train=int(data.get("split_train", 80)),
            split_val=int(data.get("split_val", 20)),
            split_test=int(data.get("split_test", 0)),
            split_seed=int(data.get("split_seed", 42)),
            augmentation=augmentation,
        )


@dataclass(frozen=True)
class TrainRun:
    run_dir: Path
    status: str
    metrics: dict[str, float]
