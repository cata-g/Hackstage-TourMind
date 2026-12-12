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


# ---------------------------------------------------------------- the real model (T00 §3, #5)
# U/I/A tests inject FakeLLM. Outside tests marked `llm` (make eval), building an SDK client fails the test,
# even when the code under test swallows the error (checked again at teardown).
from types import SimpleNamespace  # noqa: E402

import anthropic  # noqa: E402
from llm.client import ClaudeLLM  # noqa: E402

class RealModelCalled(BaseException):
    """BaseException, so an agent's `except Exception` fallback cannot hide it."""


_REAL_MODEL = SimpleNamespace(allowed=False, calls=[], error=RealModelCalled)


def _guarded(original):
    def guard(*args, **kwargs):
        if not _REAL_MODEL.allowed:
            _REAL_MODEL.calls.append(original.__qualname__)
            raise RealModelCalled("the real model only runs in tests marked @pytest.mark.llm (make eval); use FakeLLM")
        return original(*args, **kwargs)
    return guard


def _load_dotenv(path: Path = Path(__file__).resolve().parents[1] / ".env") -> None:
    """make eval reads the key and the model from .env; variables already set win."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        key, sep, value = line.partition("=")
        if sep and key.strip() and not key.lstrip().startswith("#"):
            os.environ.setdefault(key.strip(), value.strip())


def pytest_configure(config):
    ClaudeLLM._client = _guarded(ClaudeLLM._client)
    anthropic.Anthropic.__init__ = _guarded(anthropic.Anthropic.__init__)
    anthropic.AsyncAnthropic.__init__ = _guarded(anthropic.AsyncAnthropic.__init__)


@pytest.hookimpl(tryfirst=True)
def pytest_runtest_setup(item):
    # before any fixture of the test, module-scoped ones included
    _REAL_MODEL.allowed = item.get_closest_marker("llm") is not None
    _REAL_MODEL.calls.clear()
    if _REAL_MODEL.allowed:
        _load_dotenv()


@pytest.fixture(autouse=True)
def real_model_guard():
    yield _REAL_MODEL
    if _REAL_MODEL.calls:
        pytest.fail(f"the test tried to call the real model ({', '.join(_REAL_MODEL.calls)}); use FakeLLM")
