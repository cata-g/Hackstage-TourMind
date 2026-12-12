"""Writes contracts/api/openapi.yaml from the FastAPI app. Meant to be called by `make gen-types` (#3)."""
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "services" / "api"), str(ROOT / "packages" / "tourmind_common")]

from app.main import create_app  # noqa: E402

out = ROOT / "contracts" / "api" / "openapi.yaml"
out.write_text(yaml.safe_dump(create_app().openapi(), sort_keys=False, allow_unicode=True), encoding="utf-8")
print(f"wrote {out.relative_to(ROOT)}")
