"""Client of the Remotion render service (services/video, `POST /render`)."""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.request

DEFAULT_URL = "http://video:3100"
RENDER_TIMEOUT_S = 900  # a 3-minute aftermovie renders for several minutes on a laptop


class RenderError(RuntimeError):
    pass


def service_url() -> str:
    return os.environ.get("VIDEO_SERVICE_URL", DEFAULT_URL).rstrip("/")


def render(kind: str, props: dict, output_key: str, *, base_url: str | None = None,
           timeout: float = RENDER_TIMEOUT_S) -> dict:
    """`kind` is 'video' (props of remotion_props.schema.json) or 'poster'. `output_key` is `<bucket>/<key>`.

    Returns {key, duration_s, width, height}; raises RenderError with the service's message otherwise.
    """
    body = json.dumps({"kind": kind, "props": props, "output_key": output_key}).encode()
    req = urllib.request.Request(f"{base_url or service_url()}/render", data=body, method="POST",
                                 headers={"content-type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read())
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:800]
        raise RenderError(f"render service answered {exc.code}: {detail}") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RenderError(f"render service unreachable: {exc}") from exc
