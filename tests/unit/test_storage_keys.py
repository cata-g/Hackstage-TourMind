import uuid

import pytest

from app import storage

C, M, T = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()


def test_keys_follow_02_section_4():
    assert storage.media_raw_key(C, M, ".MOV") == f"concerts/{C}/media/{M}.mov"
    assert storage.media_derived_key(C, M, "proxy.mp4") == f"concerts/{C}/media/{M}/proxy.mp4"
    assert storage.media_derived_key(C, M, "photo.jpg") == f"concerts/{C}/media/{M}/photo.jpg"
    assert storage.media_thumbs_prefix(C, M) == f"concerts/{C}/media/{M}/thumbs/"
    assert storage.media_thumb_key(C, M, 3) == f"concerts/{C}/media/{M}/thumbs/3.jpg"
    assert storage.song_reference_key(T, M) == f"tours/{T}/songs/{M}.wav"
    assert storage.song_analysis_key(T, M) == f"tours/{T}/songs/{M}.analysis.json"
    assert storage.document_key(T, M, "pdf") == f"tours/{T}/docs/{M}.pdf"
    assert storage.render_key(C, M, "mp4") == f"concerts/{C}/renders/{M}.mp4"
    assert storage.cut_key(C, M, 0) == f"concerts/{C}/cuts/{M}/0.mp4"
    assert storage.venue_layout_key(M) == f"venues/{M}/layout.svg"


def test_keys_only_accept_ids():
    with pytest.raises(ValueError):
        storage.media_raw_key("ana", M, ".mov")
    with pytest.raises(ValueError):
        storage.media_raw_key(C, M, ".ana-popescu")
    with pytest.raises(ValueError):
        storage.tour_asset_key(T, "../secrets")
