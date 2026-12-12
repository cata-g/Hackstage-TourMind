"""Poster of a fan (11 §10.6, TMM-03): the tour template with the fan's best photo, or best frame without photos."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from worker.montage.props import bucket_key

WIDTH, HEIGHT = 1080, 1350
FACE_BONUS = 0.05  # per face up to MAX_FACES: a photo with people reads better on a poster than an empty stage
MAX_FACES = 4


@dataclass(frozen=True)
class PosterCandidate:
    media_id: str
    kind: Literal["photo", "frame"]  # a photo of the fan, or a frame (thumbnail) of one of their clips
    quality: float  # 0..1, `media_windows.quality`
    faces: int
    image_key: str  # `<bucket>/<key>` of a JPEG


def score(c: PosterCandidate) -> float:
    return c.quality + FACE_BONUS * min(c.faces, MAX_FACES)


def choose_source(candidates: list[PosterCandidate]) -> PosterCandidate | None:
    """The best photo (quality, faces); only when there are no photos, the best frame of their clips."""
    for kind in ("photo", "frame"):
        pool = [c for c in candidates if c.kind == kind]
        if pool:
            return max(pool, key=score)
    return None


def build_request(source: PosterCandidate, *, tour_name: str, city: str, date_label: str, output_key: str,
                  template_key: str | None = None) -> dict:
    """Body of `POST /render` for `kind = 'poster'`; a missing template falls back to the built-in neutral one."""
    props = {"width": WIDTH, "height": HEIGHT, "image": {"key": source.image_key},
             "lines": [tour_name, city, date_label]}
    if template_key:
        props["template"] = {"key": template_key}
    return {"kind": "poster", "props": props, "output_key": bucket_key("renders", output_key)}
