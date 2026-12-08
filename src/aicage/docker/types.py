from dataclasses import dataclass


@dataclass(frozen=True)
class ImageRefRepository:
    image_ref: str
    repository: str
