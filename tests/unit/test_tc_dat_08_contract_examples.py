"""TC-DAT-08 (T02): every schema in contracts/json/ accepts its example from the PRDs and rejects a broken variant
(one required field missing), with an error that names the field. The generated Pydantic models agree."""
import importlib
import json
from pathlib import Path

import pytest
from jsonschema.validators import Draft202012Validator

ROOT = Path(__file__).resolve().parents[2]
SCHEMAS = ROOT / "contracts" / "json"
EXAMPLES = SCHEMAS / "examples"

# 02 §7: the ten formats shared by backend, worker, frontend and LLM
NAMES = ["edl", "director_input", "director_output", "remotion_props", "rider_requirements", "stage_plot",
         "copilot_answer", "show_report", "setlist_proposal", "post_proposal"]
# the field removed in <name>.invalid.json
MISSING = {"director_input": "slots", "director_output": "cand", "edl": "shots", "remotion_props": "fps",
           "rider_requirements": "qty", "stage_plot": "stage", "copilot_answer": "not_found",
           "show_report": "capacity", "setlist_proposal": "data_basis", "post_proposal": "caption"}


def validator(name: str) -> Draft202012Validator:
    schema = json.loads((SCHEMAS / f"{name}.schema.json").read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)


def example(name: str, kind: str):
    return json.loads((EXAMPLES / f"{name}.{kind}.json").read_text(encoding="utf-8"))


def test_tc_dat_08_the_ten_schemas_exist():
    assert sorted(p.name.removesuffix(".schema.json") for p in SCHEMAS.glob("*.schema.json")) == sorted(NAMES)
    assert sorted(p.name for p in EXAMPLES.glob("*.json")) == sorted(
        f"{n}.{k}.json" for n in NAMES for k in ("valid", "invalid"))


@pytest.mark.parametrize("name", NAMES)
def test_tc_dat_08_example_is_valid(name):
    assert [e.message for e in validator(name).iter_errors(example(name, "valid"))] == []


@pytest.mark.parametrize("name", NAMES)
def test_tc_dat_08_broken_variant_names_the_missing_field(name):
    errors = list(validator(name).iter_errors(example(name, "invalid")))
    assert [e.message for e in errors] == [f"'{MISSING[name]}' is a required property"]


@pytest.mark.parametrize("package", ["app.contracts", "contracts"])  # services/api and services/worker
@pytest.mark.parametrize("name", NAMES)
def test_tc_dat_08_generated_models_agree(package, name):
    from pydantic import ValidationError
    module = importlib.import_module(f"{package}.{name}")
    model = getattr(module, "".join(part.capitalize() for part in name.split("_")))
    model.model_validate(example(name, "valid"))
    with pytest.raises(ValidationError) as exc:
        model.model_validate(example(name, "invalid"))
    assert MISSING[name] in {str(loc) for err in exc.value.errors() for loc in err["loc"]}
