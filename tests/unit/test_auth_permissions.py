"""Unit tests for #15: password hashing, signed session tokens and recursive `strip_costs`."""
from uuid import uuid4

from app.config import Settings
from app.deps.permissions import decode_session, encode_session, hash_password, strip_costs


def test_argon2_hash_never_stores_plaintext():
    hashed = hash_password("secret-demo-123")
    assert hashed.startswith("$argon2")
    assert "secret-demo-123" not in hashed


def test_session_encode_decode_and_tamper_rejection():
    settings = Settings(session_secret="unit-test-secret", demo_mode=False)
    uid = uuid4()
    token = encode_session(uid, settings, demo_role="artist")
    # demo_role is ignored unless DEMO_MODE=1
    assert decode_session(token, settings) == (uid, None)

    demo_settings = Settings(session_secret="unit-test-secret", demo_mode=True)
    assert decode_session(token, demo_settings) == (uid, "artist")

    # tampered signature or expired token -> None
    assert decode_session(token[:-2] + "xx", demo_settings) is None
    expired = encode_session(uid, demo_settings, ttl_seconds=-1)
    assert decode_session(expired, demo_settings) is None


def test_strip_costs_keeps_for_tour_manager_and_strips_recursively_for_others():
    payload = {
        "concert": {
            "code": "ecou-brasov",
            "sold": 400,
            "cost_total_ron": 75000,
            "fees_pct": 0.10,
            "net_price": 108.0,
            "break_even": 695,
            "break_even_alert": {"level": "red", "text": "..."},
            "cost_missing_message": None,
        },
        "venue": {"name": "Arena Tâmpa", "rent_price_ron": 15000},
        "budget_lines": [{"item": "PA", "amount_ron": 8000}],
        "team": [{"role": "FOH", "daily_rate_ron": 1200, "per_diem_ron": 150}],
    }
    assert strip_costs(payload, "tour_manager") == payload

    for role in ("artist", "label", "crew", "photographer"):
        cleaned = strip_costs(payload, role)
        assert cleaned["concert"] == {"code": "ecou-brasov", "sold": 400}
        assert cleaned["venue"] == {"name": "Arena Tâmpa"}
        assert "budget_lines" not in cleaned
        assert cleaned["team"] == [{"role": "FOH"}]
