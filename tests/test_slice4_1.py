"""Slice 4.1 verification tests: Hindi TTS, Gemini party preservation & diagnostics."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.api import routes
from app.config import get_gemini_api_key
from app.main import app
from app.models.schemas import InvoiceDraft, OrderItem
from app.services import parser_gemini
from app.services.parser_gemini import (
    GeminiOrderParser,
    _GeminiParsedItem,
    _GeminiParsedOrder,
    clear_last_gemini_error,
    get_last_gemini_error,
)

client = TestClient(app)


def test_config_strips_quotes_and_whitespace(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", '  "AIzaTestKey12345"  ')
    assert get_gemini_api_key() == "AIzaTestKey12345"

    monkeypatch.setenv("GEMINI_API_KEY", " 'your_gemini_api_key_here' ")
    assert get_gemini_api_key() is None


def test_spoken_reply_hi_devanagari_replies(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    r1 = client.post(
        "/api/voice/process",
        json={
            "transcript": (
                "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, "
                "2 drum Hindion-7002 25kg rate 210, 5% discount, 18% GST"
            ),
            "current_draft": None,
        },
    )
    assert r1.status_code == 200
    d1 = r1.json()
    assert "31,948 रुपये 50 पैसे" in d1["spoken_reply_hi"]
    assert "6 स्टिकर्स" in d1["spoken_reply_hi"]

    r_miss = client.post(
        "/api/voice/process",
        json={"transcript": "Metro Aqua Solutions, 3 dabbe Antiscalant 25kg", "current_draft": None},
    )
    assert r_miss.status_code == 200
    assert "रेट" in r_miss.json()["spoken_reply_hi"]


def test_tts_endpoint_success_and_offline_503(monkeypatch) -> None:
    empty_resp = client.post("/api/tts", json={"text": "   "})
    assert empty_resp.status_code == 400

    async def _fake_synth_ok(text: str, voice: str) -> bytes:
        assert voice == "hi-IN-SwaraNeural"
        assert "बिल" in text
        return b"ID3FAKEAUDIOBYTES"

    monkeypatch.setattr(routes, "_synthesize_edge_tts", _fake_synth_ok)
    ok_resp = client.post("/api/tts", json={"text": "बिल तैयार है"})
    assert ok_resp.status_code == 200
    assert ok_resp.headers["content-type"] == "audio/mpeg"
    assert ok_resp.content == b"ID3FAKEAUDIOBYTES"

    async def _fake_synth_offline(text: str, voice: str) -> bytes:
        raise RuntimeError("Simulated offline DNS error")

    monkeypatch.setattr(routes, "_synthesize_edge_tts", _fake_synth_offline)
    err_resp = client.post("/api/tts", json={"text": "बिल तैयार है"})
    assert err_resp.status_code == 503


def test_gemini_preserves_custom_party_and_fuzzy_matches() -> None:
    parser = GeminiOrderParser()

    custom_parsed = _GeminiParsedOrder(
        intent="new_order",
        party_name="Gupta Water Works",
        party_city="Bhiwadi",
        party_state="Rajasthan",
        items=[_GeminiParsedItem(product_name="Antiscalant", quantity=2, rate=190.0)],
    )
    res_custom = parser._apply_parsed_order(custom_parsed, None)
    assert res_custom.invoice.party is not None
    assert res_custom.invoice.party.name == "Gupta Water Works"
    assert res_custom.invoice.party.city == "Bhiwadi"
    assert res_custom.invoice.gst_mode == "IGST"
    assert res_custom.engine_mode == "gemini"

    fuzzy_parsed = _GeminiParsedOrder(
        intent="new_order",
        party_name="Apex Utilities Noida",
        items=[_GeminiParsedItem(product_name="Hindion-7002", quantity=2, rate=210.0, is_ambiguous=True, candidates=["Hindion-7002", "Hindion-7020"])],
    )
    res_ambig = parser._apply_parsed_order(fuzzy_parsed, None)
    assert res_ambig.invoice.party is not None
    assert res_ambig.invoice.party.name == "Apex Utilities"
    assert res_ambig.invoice.gst_mode == "IGST"
    assert len(res_ambig.ambiguities) == 1

    clarify_parsed = _GeminiParsedOrder(
        intent="patch_draft",
        items=[_GeminiParsedItem(product_name="Hindion-7020", is_ambiguous=False)],
    )
    res_resolved = parser._apply_parsed_order(clarify_parsed, res_ambig.invoice)
    assert len(res_resolved.invoice.items) == 1
    assert res_resolved.invoice.items[0].product_name == "Hindion-7020"
    assert res_resolved.invoice.items[0].quantity == 2
    assert res_resolved.invoice.items[0].rate == 210.0
    assert res_resolved.ambiguities == []


def test_gemini_error_records_sanitized_fallback_reason_and_health(monkeypatch) -> None:
    clear_last_gemini_error()
    monkeypatch.setenv("GEMINI_API_KEY", "AIzaFakeSecretKey987654321")

    class _FailingClient:
        def __init__(self, *args, **kwargs) -> None:
            raise RuntimeError("API error with AIzaFakeSecretKey987654321 quota exceeded")

    monkeypatch.setattr(parser_gemini.genai, "Client", _FailingClient)

    resp = client.post(
        "/api/voice/process",
        json={"transcript": "Sharma RO Plant, 2 dabbe Antiscalant rate 180", "current_draft": None},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["engine_mode"] == "local_fallback"
    assert data["fallback_reason"] is not None
    assert "AIzaFakeSecretKey" not in data["fallback_reason"]
    assert "[REDACTED]" in data["fallback_reason"]

    health = client.get("/api/health").json()
    assert health["key_configured"] is True
    assert health["last_error"] == get_last_gemini_error()
    clear_last_gemini_error()
