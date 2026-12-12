"""TC-DAT-10 (T02): the Pydantic and TypeScript types generated from contracts/ match the ones in the repo.

The Python part runs everywhere; the full check (TypeScript and openapi.yaml too) needs node and `npm ci` in
apps/web, which CI has (`make check-types`)."""
import importlib.util
import shutil
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("gen_types", ROOT / "scripts" / "gen_types.py")
gen_types = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen_types)


def test_tc_dat_10_python_types_are_up_to_date():
    expected = {d / module: source for module, source in gen_types.python_types().items() for d in gen_types.PY_OUT}
    stale = [str(p.relative_to(ROOT)) for p, text in expected.items()
             if not p.is_file() or p.read_text(encoding="utf-8") != text]
    stale += [str(p.relative_to(ROOT)) for d in gen_types.PY_OUT for p in d.glob("*.py") if p not in expected]
    assert stale == [], "run `make gen-types`"


@pytest.mark.skipif(shutil.which("node") is None or not (ROOT / "apps/web/node_modules").is_dir(),
                    reason="needs node and npm ci in apps/web (checked in CI by make check-types)")
def test_tc_dat_10_typescript_and_openapi_are_up_to_date():
    assert gen_types.stale_files(gen_types.expected_files()) == [], "run `make gen-types`"
