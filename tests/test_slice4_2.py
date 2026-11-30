"""Slice 4.2 verification tests: Gemini multimodal audio STT, zero-key 503 guard & Hindion near-miss codes."""

from __future__ import annotations

import json
from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app
from app.services import parser_gemini
from app.services.parser_gemini import clear_last_gemini_error
from app.services.parser_local import LocalHinglishParser

client = TestClient(app)


def test_voice_audio_returns_503_when_zero_key(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    resp = client.post(
        "/api/voice/audio",
        files={"audio": ("order.webm", b"WEBMFAKEBYTES", "audio/webm")},
        data={"current_draft": "null"},
    )
    assert resp.status_code == 503
    assert "not configured" in resp.json()["detail"].lower()


def test_voice_audio_validation_guards(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeKey12345")

    empty_resp = client.post(
        "/api/voice/audio",
        files={"audio": ("order.webm", b"", "audio/webm")},
        data={"current_draft": "null"},
    )
    assert empty_resp.status_code == 400

    bad_draft_resp = client.post(
        "/api/voice/audio",
        files={"audio": ("order.webm", b"WEBMFAKEBYTES", "audio/webm")},
        data={"current_draft": "{bad-json"},
    )
    assert bad_draft_resp.status_code == 400


def test_voice_audio_mocked_gemini_multimodal_parse(monkeypatch) -> None:
    clear_last_gemini_error()
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeKey12345")
    captured: dict[str, object] = {}

    class _FakeModels:
        def generate_content(self, model, contents, config):
            captured["model"] = model
            captured["contents"] = contents
            captured["schema"] = config.response_schema
            payload = {
                "intent": "new_order",
                "party_name": "Sharma RO Plant",
                "discount_percent": 5.0,
                "items": [
                    {
                        "product_name": "Antiscalant",
                        "quantity": 4,
                        "container_type": "Box",
                        "pack_size": 25.0,
                        "unit": "kg",
                        "rate": 180.0,
                        "is_ambiguous": False,
                        "candidates": [],
                    },
                    {
                        "product_name": "Hindion-7002",
                        "quantity": 2,
                        "container_type": "Drum",
                        "pack_size": 25.0,
                        "unit": "kg",
                        "rate": 210.0,
                        "is_ambiguous": False,
                        "candidates": [],
                    },
                ],
                "transcript": "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, 2 drum Hindion-7002 25kg rate 210, 5% discount",
            }
            return SimpleNamespace(text=json.dumps(payload))

    class _FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            self.models = _FakeModels()

    monkeypatch.setattr(parser_gemini.genai, "Client", _FakeClient)

    resp = client.post(
        "/api/voice/audio",
        files={"audio": ("order.webm", b"WEBMFAKEAUDIOBLOB", "audio/webm;codecs=opus")},
        data={"current_draft": "null"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert captured["model"] == "gemini-3.5-flash-lite"
    assert isinstance(captured["contents"], list) and len(captured["contents"]) == 2
    assert data["engine_mode"] == "gemini"
    assert "Hindion-7002" in data["transcript"]
    assert data["invoice"]["party"]["name"] == "Sharma RO Plant"
    assert data["invoice"]["grand_total"] == 31948.50
    assert len(data["stickers"]) == 6
    assert data["ambiguities"] == []


def test_local_parser_hindion_near_miss_codes() -> None:
    parser = LocalHinglishParser()

    for code in ("7200", "70020", "702"):
        res = parser.parse(f"Sharma RO Plant, 2 drum Hindion {code} 25kg rate 210")
        assert len(res.invoice.items) == 1
        item = res.invoice.items[0]
        assert item.product_name in ("Hindion-7002", "Hindion-7020")
        assert item.quantity == 2
        assert item.rate == 210.0
        assert item.is_ambiguous is True
        assert res.ambiguities[0]["candidates"] == ["Hindion-7002", "Hindion-7020"]

    # Also ensure near-miss code without explicit qty does not leak code into quantity
    res_no_qty = parser.parse("Sharma RO Plant, Hindion 7200 rate 210")
    assert len(res_no_qty.invoice.items) == 1
    assert res_no_qty.invoice.items[0].quantity == 1
    assert res_no_qty.invoice.items[0].rate == 210.0
    assert res_no_qty.ambiguities[0]["candidates"] == ["Hindion-7002", "Hindion-7020"]

    # Clear single-winner near-miss (e.g. 7003 -> Hindion-7002) and spaced "Hindi on 7002"
    res_clear = parser.parse("Sharma RO Plant, 2 drum Hindi on 7002 rate 210")
    assert len(res_clear.invoice.items) == 1
    assert res_clear.invoice.items[0].product_name == "Hindion-7002"
    assert res_clear.invoice.items[0].is_ambiguous is False
    assert res_clear.ambiguities == []
