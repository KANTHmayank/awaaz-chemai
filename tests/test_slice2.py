"""Slice 2 verification tests: Hinglish parsing, edits, ambiguities, fallback & API."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services import parser_gemini
from app.services.parser_local import LocalHinglishParser

client = TestClient(app)


def test_health_zero_key_mode(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    resp = client.get("/api/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "ok"
    assert data["engine_mode"] == "local_fallback"
    assert data["key_configured"] is False
    assert "Local Hinglish Mode" in data["message"]


def test_master_data_endpoint() -> None:
    resp = client.get("/api/master-data")
    assert resp.status_code == 200
    data = resp.json()
    assert data["supplier"]["gstin"] == "06AABCA1234F1Z5"
    assert len(data["catalogue"]) == 6
    assert len(data["parties"]) == 5
    assert len(data["sample_commands"]) == 3


def test_full_hinglish_order_via_api(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    transcript = (
        "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, "
        "2 drum Hindion-7002 25kg rate 210, 5% discount, 18% GST"
    )
    resp = client.post("/api/voice/process", json={"transcript": transcript, "current_draft": None})
    assert resp.status_code == 200
    data = resp.json()

    assert data["engine_mode"] == "local_fallback"
    assert data["invoice"]["party"]["name"] == "Sharma RO Plant"
    assert len(data["invoice"]["items"]) == 2
    assert data["invoice"]["subtotal"] == 28500.0
    assert data["invoice"]["discount_amount"] == 1425.0
    assert data["invoice"]["taxable_amount"] == 27075.0
    assert data["invoice"]["cgst_amount"] == 2436.75
    assert data["invoice"]["sgst_amount"] == 2436.75
    assert data["invoice"]["grand_total"] == 31948.50
    assert len(data["stickers"]) == 6
    assert data["missing_fields"] == []
    assert data["ambiguities"] == []


def test_hindi_number_words_order() -> None:
    parser = LocalHinglishParser()
    transcript = (
        "Sharma RO Plant, char dabbe Antiscalant pachis kg rate ek so assi, "
        "do drum Hindion-7002 pachis kg rate do so das, paanch percent discount, atharah percent gst"
    )
    res = parser.parse(transcript)

    assert res.invoice.party is not None
    assert res.invoice.party.name == "Sharma RO Plant"
    assert res.invoice.items[0].quantity == 4
    assert res.invoice.items[0].pack_size == 25.0
    assert res.invoice.items[0].rate == 180.0
    assert res.invoice.items[1].quantity == 2
    assert res.invoice.items[1].rate == 210.0
    assert res.invoice.discount_percent == 5.0
    assert res.invoice.grand_total == 31948.50


def test_single_field_voice_edits(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    initial_resp = client.post(
        "/api/voice/process",
        json={
            "transcript": (
                "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, "
                "2 drum Hindion-7002 25kg rate 210, 5% discount, 18% GST"
            ),
            "current_draft": None,
        },
    )
    draft = initial_resp.json()["invoice"]

    # Rate edit: 210 -> 220 => 32,509.00
    rate_edit_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Hindion-7002 ka rate 220 kar do", "current_draft": draft},
    )
    assert rate_edit_resp.status_code == 200
    rate_data = rate_edit_resp.json()
    assert rate_data["invoice"]["items"][1]["rate"] == 220.0
    assert rate_data["invoice"]["grand_total"] == 32509.0
    assert "items[1].rate" in rate_data["changed_fields"]

    # Discount edit: 5% -> 10%
    disc_edit_resp = client.post(
        "/api/voice/process",
        json={"transcript": "discount 10 percent kar do", "current_draft": rate_data["invoice"]},
    )
    assert disc_edit_resp.status_code == 200
    disc_data = disc_edit_resp.json()
    assert disc_data["invoice"]["discount_percent"] == 10.0
    assert "discount_percent" in disc_data["changed_fields"]
    assert disc_data["invoice"]["taxable_amount"] == 26100.0


def test_missing_rate_detection(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    resp = client.post(
        "/api/voice/process",
        json={"transcript": "Metro Aqua Solutions, 2 drum Polyelectrolyte", "current_draft": None},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["invoice"]["party"]["name"] == "Metro Aqua Solutions"
    assert data["invoice"]["items"][0]["product_name"] == "Polyelectrolyte"
    assert data["invoice"]["items"][0]["rate"] is None
    assert data["missing_fields"] == ["items[0].rate"]
    assert "Polyelectrolyte" in data["spoken_reply"]
    assert "rate" in data["spoken_reply"].lower()


def test_hindion_ambiguity_detection_and_resolution(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    resp = client.post(
        "/api/voice/process",
        json={"transcript": "Sharma RO Plant, 2 drum Hindion rate 210", "current_draft": None},
    )
    assert resp.status_code == 200
    data = resp.json()

    assert data["invoice"]["items"][0]["is_ambiguous"] is True
    assert len(data["ambiguities"]) == 1
    assert data["ambiguities"][0]["candidates"] == ["Hindion-7002", "Hindion-7020"]
    assert "7002" in data["spoken_reply"] and "7020" in data["spoken_reply"]

    # Follow-up clarification resolves ambiguity to Hindion-7020
    clarify_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Hindion-7020 kar do", "current_draft": data["invoice"]},
    )
    assert clarify_resp.status_code == 200
    clarified = clarify_resp.json()
    assert clarified["invoice"]["items"][0]["product_name"] == "Hindion-7020"
    assert clarified["invoice"]["items"][0]["is_ambiguous"] is False
    assert clarified["ambiguities"] == []


def test_recalculate_endpoint() -> None:
    resp = client.post(
        "/api/voice/process",
        json={"transcript": "Sharma RO Plant, 4 dabbe Antiscalant rate 180", "current_draft": None},
    )
    draft = resp.json()["invoice"]
    draft["items"][0]["quantity"] = 5

    recalc_resp = client.post("/api/invoice/recalculate", json={"invoice_draft": draft})
    assert recalc_resp.status_code == 200
    data = recalc_resp.json()
    assert data["invoice"]["items"][0]["total_quantity"] == 125.0
    assert data["invoice"]["subtotal"] == 22500.0
    assert len(data["stickers"]) == 5


def test_gemini_error_falls_back_to_local(monkeypatch) -> None:
    monkeypatch.setenv("GEMINI_API_KEY", "dummy-configured-key")

    class _FailingClient:
        def __init__(self, *args, **kwargs) -> None:
            raise RuntimeError("Simulated Gemini 429 quota error")

    monkeypatch.setattr(parser_gemini.genai, "Client", _FailingClient)

    resp = client.post(
        "/api/voice/process",
        json={
            "transcript": (
                "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, "
                "2 drum Hindion-7002 25kg rate 210, 5% discount"
            ),
            "current_draft": None,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["engine_mode"] == "local_fallback"
    assert data["invoice"]["grand_total"] == 31948.50
