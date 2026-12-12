import os
import shutil
from pathlib import Path
from urllib.parse import urlparse

import pytest
from minio import Minio

if os.name == "nt" and shutil.which("ffmpeg") is None:
    _winget_ffmpeg = (
        Path.home()
        / "AppData/Local/Microsoft/WinGet/Packages"
        / "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe/ffmpeg-9.1-full_build/bin"
    )
    if (_winget_ffmpeg / "ffmpeg.exe").is_file():
        os.environ["PATH"] = f"{_winget_ffmpeg}{os.pathsep}{os.environ.get('PATH', '')}"


@pytest.fixture(scope="session")
def minio_endpoint() -> str:
    return os.environ.get("MINIO_ENDPOINT", "http://localhost:9000")


@pytest.fixture(scope="session")
def minio_client(minio_endpoint) -> Minio:
    url = urlparse(minio_endpoint)
    return Minio(
        url.netloc,
        access_key=os.environ.get("MINIO_ROOT_USER", "tourmind"),
        secret_key=os.environ.get("MINIO_ROOT_PASSWORD", "tourmind-secret"),
        secure=url.scheme == "https",
    )
