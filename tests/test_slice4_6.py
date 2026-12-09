"""Slice 4.6 verification tests: Catalogue/general inquiries, Gemini safety guard & dynamic thinking UI."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services.parser_gemini import (
    GeminiOrderParser,
    _GeminiParsedItem,
    _GeminiParsedOrder,
)
from app.services.parser_local import LocalHinglishParser

client = TestClient(app)

ALL_CATALOGUE_NAMES = (
    "Antiscalant",
    "Polyelectrolyte",
    "Hydrogen Peroxide",
    "pH Correction Chemical",
    "Hindion-7002",
    "Hindion-7020",
)


def test_local_catalogue_inquiry_lists_all_items_without_creating_order(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    queries = [
        "mujhe naam batao, kaun-kaun se items available hain",
        "mere paas kaun-kaun se items available hain, jaise Indian ka ho gaya, anti-skillet ka ho gaya",
        "कौन-कौन से आइटम उपलब्ध हैं?",
        "catalogue dikhao",
    ]

    for query in queries:
        resp = client.post(
            "/api/voice/process",
            json={"transcript": query, "current_draft": None},
        )
        assert resp.status_code == 200, query
        data = resp.json()
        assert data["intent"] == "catalogue_inquiry", query
        assert data["invoice"]["items"] == [], query
        assert data["stickers"] == [], query
        assert data["changed_fields"] == [], query
        assert data["missing_fields"] == [], query
        for name in ALL_CATALOGUE_NAMES:
            assert name in data["spoken_reply"], f"Missing {name} in reply for: {query}"
            assert name in data["spoken_reply_hi"], f"Missing {name} in hi reply for: {query}"
        assert len(data["thinking_steps"]) == 3
        joined_steps = " ".join(data["thinking_steps"]).lower()
        assert "catalogue" in joined_steps or "available" in joined_steps
        assert "gst" not in joined_steps


def test_catalogue_inquiry_preserves_existing_active_draft(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    order_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180", "current_draft": None},
    )
    active_draft = order_resp.json()["invoice"]

    inq_resp = client.post(
        "/api/voice/process",
        json={
            "transcript": "mujhe naam batao, kaun-kaun se items available hain",
            "current_draft": active_draft,
        },
    )
    assert inq_resp.status_code == 200
    inq_data = inq_resp.json()
    assert inq_data["intent"] == "catalogue_inquiry"
    assert inq_data["invoice"] == active_draft
    assert inq_data["changed_fields"] == []
    assert "Hindion-7020" in inq_data["spoken_reply"]


def test_filtered_catalogue_and_party_inquiries(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Filtered family inquiry: Hindion variants
    hindion_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Hindion ke kaun-kaun se items available hain?", "current_draft": None},
    )
    assert hindion_resp.status_code == 200
    h_data = hindion_resp.json()
    assert h_data["intent"] == "catalogue_inquiry"
    assert h_data["invoice"]["items"] == []
    assert "Hindion-7002" in h_data["spoken_reply"]
    assert "Hindion-7020" in h_data["spoken_reply"]
    assert "Hydrogen Peroxide" not in h_data["spoken_reply"]

    # Single product availability check
    poly_resp = client.post(
        "/api/voice/process",
        json={"transcript": "kya Polyelectrolyte available hai?", "current_draft": None},
    )
    assert poly_resp.status_code == 200
    p_data = poly_resp.json()
    assert p_data["intent"] == "catalogue_inquiry"
    assert p_data["invoice"]["items"] == []
    assert "Polyelectrolyte" in p_data["spoken_reply"]
    assert "240" in p_data["spoken_reply"]

    # Unknown product availability check falls back helpfully to all 6 items without making an order
    unknown_resp = client.post(
        "/api/voice/process",
        json={"transcript": "kya Bleaching Powder available hai?", "current_draft": None},
    )
    assert unknown_resp.status_code == 200
    u_data = unknown_resp.json()
    assert u_data["intent"] == "catalogue_inquiry"
    assert u_data["invoice"]["items"] == []
    assert "nahi mila" in u_data["spoken_reply"].lower()
    assert "Antiscalant" in u_data["spoken_reply"]

    # Party list inquiry
    party_resp = client.post(
        "/api/voice/process",
        json={"transcript": "kaun-kaun si parties hain?", "current_draft": None},
    )
    assert party_resp.status_code == 200
    pt_data = party_resp.json()
    assert pt_data["intent"] == "general_inquiry"
    assert pt_data["invoice"]["items"] == []
    assert "Sharma RO Plant" in pt_data["spoken_reply"]
    assert "Apex Utilities" in pt_data["spoken_reply"]


def test_gemini_catalogue_inquiry_and_misclassification_safety_guard() -> None:
    g_parser = GeminiOrderParser()
    active_draft = LocalHinglishParser().parse(
        "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180"
    ).invoice

    # 1. Native Gemini catalogue_inquiry (all)
    res_all = g_parser._apply_parsed_order(
        _GeminiParsedOrder(intent="catalogue_inquiry", catalogue_scope="all"),
        active_draft,
        source_transcript="mujhe naam batao kaun-kaun se items available hain",
    )
    assert res_all.intent == "catalogue_inquiry"
    assert res_all.invoice == active_draft
    assert res_all.changed_fields == []
    for name in ALL_CATALOGUE_NAMES:
        assert name in res_all.spoken_reply

    # 2. Native Gemini catalogue_inquiry (filtered)
    res_filtered = g_parser._apply_parsed_order(
        _GeminiParsedOrder(
            intent="catalogue_inquiry",
            catalogue_scope="filtered",
            items=[_GeminiParsedItem(product_name="Hindion", is_ambiguous=True, candidates=["Hindion-7002", "Hindion-7020"])],
        ),
        None,
        source_transcript="Hindion ke kaun se variants available hain?",
    )
    assert res_filtered.intent == "catalogue_inquiry"
    assert res_filtered.invoice.items == []
    assert "Hindion-7002" in res_filtered.spoken_reply
    assert "Hindion-7020" in res_filtered.spoken_reply
    assert "Hydrogen Peroxide" not in res_filtered.spoken_reply

    # 3. Safety guard: even if Gemini wrongly classifies a catalogue question as new_order with bogus items,
    # _apply_parsed_order MUST NOT create a fake order!
    res_guarded = g_parser._apply_parsed_order(
        _GeminiParsedOrder(
            intent="new_order",
            items=[
                _GeminiParsedItem(product_name="Hindion-7002", quantity=1),
                _GeminiParsedItem(product_name="Antiscalant", quantity=1),
            ],
        ),
        None,
        transcript="mere paas kaun-kaun se items available hain, jaise Indian ka ho gaya, anti-skillet ka ho gaya",
    )
    assert res_guarded.intent == "catalogue_inquiry"
    assert res_guarded.invoice.items == []
    assert res_guarded.stickers == []
    assert res_guarded.changed_fields == []
    for name in ALL_CATALOGUE_NAMES:
        assert name in res_guarded.spoken_reply


def test_phonetic_anti_skillet_order_and_intent_specific_thinking_steps(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Actual order using STT phonetic "anti-skillet" maps to Antiscalant
    order_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Sharma RO Plant, 2 dabbe anti-skillet 25kg rate 180", "current_draft": None},
    )
    assert order_resp.status_code == 200
    o_data = order_resp.json()
    assert o_data["intent"] == "new_order"
    assert o_data["invoice"]["items"][0]["product_name"] == "Antiscalant"
    assert o_data["invoice"]["items"][0]["quantity"] == 2
    assert any("Sharma RO Plant" in s for s in o_data["thinking_steps"])

    # Edit intent thinking steps
    edit_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Antiscalant ka rate 190 kar do", "current_draft": o_data["invoice"]},
    )
    e_data = edit_resp.json()
    assert e_data["intent"] == "patch_draft"
    assert any("rate" in s.lower() for s in e_data["thinking_steps"])

    # Rate inquiry thinking steps
    rate_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Polyelectrolyte ka rate kya hai?", "current_draft": e_data["invoice"]},
    )
    r_data = rate_resp.json()
    assert r_data["intent"] == "rate_inquiry"
    assert any("Polyelectrolyte" in s for s in r_data["thinking_steps"])
    assert not any("gst" in s.lower() for s in r_data["thinking_steps"])


def test_frontend_intent_aware_stepper_and_thinking_trace_hooks() -> None:
    html = client.get("/").text
    assert 'id="processing-intent-badge"' in html
    assert 'id="ai-thinking-trace"' in html
    assert 'id="ai-intent-pill"' in html
    assert 'id="ai-thinking-steps-list"' in html
    assert 'id="confirmed-actions-bar"' in html
    assert 'id="confirmed-download-invoice-btn"' in html
    assert 'id="confirmed-download-stickers-btn"' in html

    js = client.get("/static/app.js").text
    assert "PROCESSING_PROFILES" in js
    assert "inferProcessingProfile" in js
    assert "catalogue_inquiry" in js
    assert "confirm_order" in js
    assert "audio_auto" in js
    assert "Order samajh rahe hain..." not in js


def test_confirm_order_saves_to_history_and_never_wipes_draft(tmp_path, monkeypatch) -> None:
    db_path = tmp_path / "confirm_history.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # 1. Create a complete order
    order_resp = client.post(
        "/api/voice/process",
        json={
            "transcript": "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180",
            "current_draft": {"invoice_number": "INV-2026-042", "items": []},
        },
    )
    assert order_resp.status_code == 200
    draft = order_resp.json()["invoice"]
    assert len(draft["items"]) == 1
    assert draft["grand_total"] == 21240.0

    # 2. User says exact phrase "haan, confirm karna hai order"
    confirm_resp = client.post(
        "/api/voice/process",
        json={"transcript": "haan, confirm karna hai order", "current_draft": draft},
    )
    assert confirm_resp.status_code == 200
    c_data = confirm_resp.json()
    assert c_data["intent"] == "confirm_order"
    assert c_data["order_confirmed"] is True
    assert c_data["invoice"] == draft
    assert len(c_data["stickers"]) == 4
    assert "INV-2026-042" in c_data["spoken_reply"]
    assert "history" in c_data["spoken_reply"].lower()
    assert "कन्फर्म" in c_data["spoken_reply_hi"]
    assert any("History mein save" in step for step in c_data["thinking_steps"])

    # 3. Verify invoice is now actually persisted in SQLite history
    history = client.get("/api/invoices").json()
    assert history["count"] == 1
    assert history["invoices"][0]["invoice_number"] == "INV-2026-042"
    assert history["invoices"][0]["grand_total"] == 21240.0

    # 4. Also verify PDF download still works cleanly on confirmed draft
    pdf_resp = client.post("/api/export/invoice-pdf", json={"invoice_draft": c_data["invoice"]})
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    # 5. Missing-rate draft cannot be confirmed prematurely (keeps draft intact, does not save)
    miss_draft = client.post(
        "/api/voice/process",
        json={
            "transcript": "Metro Aqua Solutions, 2 drum Polyelectrolyte",
            "current_draft": {"invoice_number": "INV-2026-043", "items": []},
        },
    ).json()["invoice"]
    blocked_confirm = client.post(
        "/api/voice/process",
        json={"transcript": "haan confirm kar do", "current_draft": miss_draft},
    ).json()
    assert blocked_confirm["intent"] == "confirm_order"
    assert blocked_confirm["order_confirmed"] is False
    assert len(blocked_confirm["invoice"]["items"]) == 1
    assert "rate" in blocked_confirm["spoken_reply"].lower()
    assert client.get("/api/invoices").json()["count"] == 1


def test_gemini_confirm_order_and_empty_new_order_wipe_protection(tmp_path, monkeypatch) -> None:
    db_path = tmp_path / "gemini_confirm.db"
    monkeypatch.setenv("DB_PATH", str(db_path))

    g_parser = GeminiOrderParser()
    active_draft = LocalHinglishParser().parse(
        "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180",
        current_draft=None,
    ).invoice
    active_draft = active_draft.model_copy(update={"invoice_number": "INV-2026-055"})

    # 1. Even if Gemini misclassifies "haan, confirm karna hai order" as new_order with items=[],
    # the guard intercepts it, preserves the draft, confirms it, and saves to history!
    res_guarded = g_parser._apply_parsed_order(
        _GeminiParsedOrder(intent="new_order", items=[]),
        active_draft,
        transcript="haan, confirm karna hai order",
    )
    assert res_guarded.intent == "confirm_order"
    assert res_guarded.order_confirmed is True
    assert len(res_guarded.invoice.items) == 1
    assert res_guarded.invoice.grand_total == 21240.0
    assert client.get("/api/invoices").json()["count"] == 1

    # 2. Active draft wipe protection: if Gemini returns new_order with empty payload for any unparsed remark,
    # NEVER wipe the user's active draft!
    res_safe = g_parser._apply_parsed_order(
        _GeminiParsedOrder(intent="new_order", items=[]),
        active_draft,
        transcript="achha ek minute ruko",
    )
    assert len(res_safe.invoice.items) == 1
    assert res_safe.invoice.invoice_number == "INV-2026-055"
    assert "safe" in res_safe.spoken_reply.lower()

