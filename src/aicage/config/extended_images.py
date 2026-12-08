from dataclasses import dataclass
from pathlib import Path

import yaml

from aicage.paths import EXTENDED_IMAGE_DEFINITION_FILENAME, IMAGE_EXTENDED_STATE_DIR

_AGENT_KEY: str = "agent"
_BASE_KEY: str = "base"
_EXTENSIONS_KEY: str = "extensions"
_IMAGE_REF_KEY: str = "image_ref"


@dataclass(frozen=True)
class ExtendedImageConfig:
    name: str
    agent: str
    base: str
    extensions: list[str]
    image_ref: str
    path: Path


def write_extended_image_config(config: ExtendedImageConfig) -> None:
    config.path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        _AGENT_KEY: config.agent,
        _BASE_KEY: config.base,
        _EXTENSIONS_KEY: list(config.extensions),
        _IMAGE_REF_KEY: config.image_ref,
    }
    config.path.write_text(yaml.safe_dump(payload, sort_keys=True), encoding="utf-8")


def extended_image_config_path(name: str) -> Path:
    return IMAGE_EXTENDED_STATE_DIR / name / EXTENDED_IMAGE_DEFINITION_FILENAME
