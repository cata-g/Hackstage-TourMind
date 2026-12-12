from pathlib import Path

from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient

from app.validation import validated_body

SCHEMAS = Path(__file__).resolve().parents[1] / "fixtures" / "schemas"
VALID = {"concert_id": "7f1d3c1e-2b9a-4c1e-9a0e-5d6f7a8b9c0d", "question": "La ce oră e soundcheck-ul?"}

app = FastAPI()


@app.post("/ping")
def ping(body: dict = Depends(validated_body("ping", SCHEMAS))):
    return body


client = TestClient(app)


def test_valid_body_passes():
    r = client.post("/ping", json=VALID)
    assert r.status_code == 200
    assert r.json() == VALID


def test_missing_field_is_422_with_message():
    r = client.post("/ping", json={"concert_id": VALID["concert_id"]})
    assert r.status_code == 422
    assert "'question' is a required property" in r.json()["detail"][0]["msg"]


def test_wrong_format_and_extra_field_are_422():
    r = client.post("/ping", json={**VALID, "concert_id": "not-a-uuid", "extra": 1})
    assert r.status_code == 422
    msgs = " ".join(e["msg"] for e in r.json()["detail"])
    assert "uuid" in msgs and "extra" in msgs


def test_invalid_json_is_422():
    r = client.post("/ping", content=b"{not json", headers={"content-type": "application/json"})
    assert r.status_code == 422
    assert r.json()["detail"] == [{"loc": [], "msg": "invalid JSON"}]
