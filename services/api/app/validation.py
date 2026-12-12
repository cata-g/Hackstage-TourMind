"""Request bodies validated against `contracts/json/<name>.schema.json`; a mismatch is a 422 (DAT-04)."""
import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Callable

from fastapi import HTTPException, Request
from jsonschema.validators import validator_for

from .config import get_settings


@lru_cache
def _validator(path: str):
    schema = json.loads(Path(path).read_text(encoding="utf-8"))
    cls = validator_for(schema)
    cls.check_schema(schema)
    return cls(schema, format_checker=cls.FORMAT_CHECKER)


def schema_errors(name: str, data: Any, schemas_dir: Path | str | None = None) -> list[dict]:
    directory = Path(schemas_dir) if schemas_dir else get_settings().contracts_dir / "json"
    errors = _validator(str(directory / f"{name}.schema.json")).iter_errors(data)
    return [{"loc": list(e.absolute_path), "msg": e.message}
            for e in sorted(errors, key=lambda e: [str(p) for p in e.absolute_path])]


def validated_body(name: str, schemas_dir: Path | str | None = None) -> Callable:
    """FastAPI dependency: `body: dict = Depends(validated_body("copilot_answer"))`."""
    async def dependency(request: Request) -> Any:
        try:
            data = await request.json()
        except ValueError:
            raise HTTPException(422, detail=[{"loc": [], "msg": "invalid JSON"}])
        errors = schema_errors(name, data, schemas_dir)
        if errors:
            raise HTTPException(422, detail=errors)
        return data
    return dependency
