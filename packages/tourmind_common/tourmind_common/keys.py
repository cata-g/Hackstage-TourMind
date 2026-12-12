"""MinIO object keys (02 §4), shared by the API and the workers.

Keys contain only IDs, never names or emails; the link to a person exists only in the database.
"""
import re
from uuid import UUID

BUCKETS = ("raw", "derived", "reference", "documents", "renders", "assets")
_EXT = re.compile(r"^\.[a-z0-9]{1,5}$")


def _id(value) -> str:
    return str(UUID(str(value)))


def _ext(ext: str) -> str:
    ext = ext.lower() if ext.startswith(".") else f".{ext.lower()}"
    if not _EXT.match(ext):
        raise ValueError(f"bad extension: {ext!r}")
    return ext


def media_raw_key(concert_id, media_id, ext: str) -> str:
    return f"concerts/{_id(concert_id)}/media/{_id(media_id)}{_ext(ext)}"


def media_derived_key(concert_id, media_id, name: str) -> str:
    if name not in ("proxy.mp4", "photo.jpg", "audio.wav", "embeddings.npz"):
        raise ValueError(f"unknown derived file: {name!r}")
    return f"concerts/{_id(concert_id)}/media/{_id(media_id)}/{name}"


def media_thumbs_prefix(concert_id, media_id) -> str:
    return f"concerts/{_id(concert_id)}/media/{_id(media_id)}/thumbs/"


def media_thumb_key(concert_id, media_id, n: int) -> str:
    return f"{media_thumbs_prefix(concert_id, media_id)}{int(n)}.jpg"


def song_reference_key(tour_id, song_id) -> str:
    return f"tours/{_id(tour_id)}/songs/{_id(song_id)}.wav"


def song_analysis_key(tour_id, song_id) -> str:
    return f"tours/{_id(tour_id)}/songs/{_id(song_id)}.analysis.json"


def song_sections_key(tour_id, song_id) -> str:
    """Manually annotated sections (02 §5.5); take priority over allin1 (10 §5)."""
    return f"tours/{_id(tour_id)}/songs/{_id(song_id)}.sections.json"


def song_sync_key(tour_id, song_id) -> str:
    """Precomputed sync features (chroma + onset) of the reference song (10 §5 step 4)."""
    return f"tours/{_id(tour_id)}/songs/{_id(song_id)}.sync.npz"


def document_key(tour_id, document_id, ext: str) -> str:
    return f"tours/{_id(tour_id)}/docs/{_id(document_id)}{_ext(ext)}"


def render_key(concert_id, render_id, ext: str) -> str:
    return f"concerts/{_id(concert_id)}/renders/{_id(render_id)}{_ext(ext)}"


def cut_key(concert_id, edl_id, n: int) -> str:
    return f"concerts/{_id(concert_id)}/cuts/{_id(edl_id)}/{int(n)}.mp4"


def tour_asset_key(tour_id, name: str) -> str:
    if "/" in name or ".." in name:
        raise ValueError(f"bad asset name: {name!r}")
    return f"tours/{_id(tour_id)}/assets/{name}"


def venue_layout_key(venue_id) -> str:
    return f"venues/{_id(venue_id)}/layout.svg"
