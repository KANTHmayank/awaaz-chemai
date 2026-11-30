"""Slice 4.3 verification tests: weight vs containers, phonetic Hindion, item removal, and standard rates."""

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


def test_weight_vs_container_count_disambiguation(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Total weight evenly divisible by 25 kg pack -> 2 drums of 25 kg = 50 kg (2 stickers)
    r_50 = client.post(
        "/api/voice/process",
        json={"transcript": "Sharma RO Plant, Hindion 7002 50 kg rate 210", "current_draft": None},
    )
    assert r_50.status_code == 200
    d_50 = r_50.json()
    item_50 = d_50["invoice"]["items"][0]
    assert item_50["product_name"] == "Hindion-7002"
    assert item_50["quantity"] == 2
    assert item_50["pack_size"] == 25.0
    assert item_50["total_quantity"] == 50.0
    assert len(d_50["stickers"]) == 2
    assert [s["unit_badge"] for s in d_50["stickers"]] == ["DRUM 1/2", "DRUM 2/2"]

    # "100 kilo" -> 4 boxes of 25 kg = 100 kg
    r_100 = client.post(
        "/api/voice/process",
        json={"transcript": "Sharma RO Plant, Antiscalant 100 kilo rate 180", "current_draft": None},
    )
    assert r_100.status_code == 200
    item_100 = r_100.json()["invoice"]["items"][0]
    assert item_100["quantity"] == 4
    assert item_100["pack_size"] == 25.0
    assert item_100["total_quantity"] == 100.0
    assert len(r_100.json()["stickers"]) == 4

    # Not evenly divisible ("30 kg") -> 1 drum of 30 kg = 30 kg
    r_30 = client.post(
        "/api/voice/process",
        json={"transcript": "Sharma RO Plant, Hindion-7002 30 kg rate 210", "current_draft": None},
    )
    assert r_30.status_code == 200
    item_30 = r_30.json()["invoice"]["items"][0]
    assert item_30["quantity"] == 1
    assert item_30["pack_size"] == 30.0
    assert item_30["total_quantity"] == 30.0
    assert len(r_30.json()["stickers"]) == 1

    # Both container count and pack size ("4 dabbe 25 kg") -> keep 4 x 25 = 100 kg
    r_both = client.post(
        "/api/voice/process",
        json={"transcript": "Sharma RO Plant, 4 dabbe Antiscalant 25 kg rate 180", "current_draft": None},
    )
    assert r_both.status_code == 200
    item_both = r_both.json()["invoice"]["items"][0]
    assert item_both["quantity"] == 4
    assert item_both["pack_size"] == 25.0
    assert item_both["total_quantity"] == 100.0

    # Gemini parser handles total_weight AND guards against misplaced quantity=50
    g_parser = GeminiOrderParser()
    res_total_weight = g_parser._apply_parsed_order(
        _GeminiParsedOrder(
            intent="new_order",
            party_name="Sharma RO Plant",
            items=[_GeminiParsedItem(product_name="Hindion-7002", total_weight=50.0, rate=210.0)],
        ),
        None,
    )
    assert res_total_weight.invoice.items[0].quantity == 2
    assert res_total_weight.invoice.items[0].pack_size == 25.0
    assert res_total_weight.invoice.items[0].total_quantity == 50.0

    res_guarded = g_parser._apply_parsed_order(
        _GeminiParsedOrder(
            intent="new_order",
            party_name="Sharma RO Plant",
            items=[_GeminiParsedItem(product_name="Hindion-7002", quantity=50, rate=210.0)],
        ),
        None,
        source_transcript="Sharma RO Plant, Hindion-7002 50 kg rate 210",
    )
    assert res_guarded.invoice.items[0].quantity == 2
    assert res_guarded.invoice.items[0].pack_size == 25.0
    assert res_guarded.invoice.items[0].total_quantity == 50.0


def test_phonetic_indian_alias_maps_to_hindion() -> None:
    parser = LocalHinglishParser()

    res_7002 = parser.parse("Sharma RO Plant, Indian 7002 50 kg rate 210")
    assert len(res_7002.invoice.items) == 1
    assert res_7002.invoice.items[0].product_name == "Hindion-7002"
    assert res_7002.invoice.items[0].is_ambiguous is False
    assert res_7002.invoice.items[0].quantity == 2
    assert res_7002.invoice.items[0].total_quantity == 50.0

    res_7020 = parser.parse("Sharma RO Plant, 2 drum Indian 7020 rate 225")
    assert len(res_7020.invoice.items) == 1
    assert res_7020.invoice.items[0].product_name == "Hindion-7020"
    assert res_7020.invoice.items[0].is_ambiguous is False

    res_ambig = parser.parse("Sharma RO Plant, 2 drum Indian rate 210")
    assert len(res_ambig.invoice.items) == 1
    assert res_ambig.invoice.items[0].is_ambiguous is True
    assert res_ambig.ambiguities[0]["candidates"] == ["Hindion-7002", "Hindion-7020"]


def test_voice_item_removal_local_and_gemini(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    init_resp = client.post(
        "/api/voice/process",
        json={
            "transcript": (
                "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, "
                "2 bag Polyelectrolyte 25kg rate 240"
            ),
            "current_draft": None,
        },
    )
    assert init_resp.status_code == 200
    draft = init_resp.json()["invoice"]
    assert len(draft["items"]) == 2
    assert len(init_resp.json()["stickers"]) == 6

    # Remove Polyelectrolyte via voice
    rem_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Polyelectrolyte hata do", "current_draft": draft},
    )
    assert rem_resp.status_code == 200
    rem_data = rem_resp.json()
    assert len(rem_data["invoice"]["items"]) == 1
    assert rem_data["invoice"]["items"][0]["product_name"] == "Antiscalant"
    assert rem_data["invoice"]["grand_total"] == 21240.0
    assert len(rem_data["stickers"]) == 4
    assert "Polyelectrolyte" in rem_data["spoken_reply"]
    assert "Polyelectrolyte" in rem_data["spoken_reply_hi"]

    # Remove last remaining item
    rem_last = client.post(
        "/api/voice/process",
        json={"transcript": "Antiscalant remove kar do", "current_draft": rem_data["invoice"]},
    )
    assert rem_last.status_code == 200
    last_data = rem_last.json()
    assert last_data["invoice"]["items"] == []
    assert last_data["invoice"]["grand_total"] == 0.0
    assert last_data["stickers"] == []
    assert "Antiscalant" in last_data["spoken_reply"]

    # Gemini remove_item intent
    g_parser = GeminiOrderParser()
    two_item_draft = LocalHinglishParser().parse(
        "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, 2 bag Polyelectrolyte 25kg rate 240"
    ).invoice
    g_rem = g_parser._apply_parsed_order(
        _GeminiParsedOrder(intent="remove_item", remove_items=["Polyelectrolyte"]),
        two_item_draft,
    )
    assert len(g_rem.invoice.items) == 1
    assert g_rem.invoice.items[0].product_name == "Antiscalant"
    assert g_rem.invoice.grand_total == 21240.0
    assert len(g_rem.stickers) == 4


def test_catalogue_standard_rates_and_non_destructive_rate_inquiry(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Master data exposes default_rate on all 6 catalogue items
    master = client.get("/api/master-data").json()
    rates_by_name = {c["name"]: c["default_rate"] for c in master["catalogue"]}
    assert rates_by_name == {
        "Antiscalant": 180,
        "Polyelectrolyte": 240,
        "Hydrogen Peroxide": 65,
        "pH Correction Chemical": 95,
        "Hindion-7002": 210,
        "Hindion-7020": 225,
    }

    # Build an active draft first
    order_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180", "current_draft": None},
    )
    active_draft = order_resp.json()["invoice"]

    # Rate inquiry MUST NOT mutate current_draft
    inq_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Polyelectrolyte ka rate kya hai?", "current_draft": active_draft},
    )
    assert inq_resp.status_code == 200
    inq_data = inq_resp.json()
    assert inq_data["invoice"] == active_draft
    assert inq_data["changed_fields"] == []
    assert "240" in inq_data["spoken_reply"]
    assert "Polyelectrolyte" in inq_data["spoken_reply"]
    assert "240" in inq_data["spoken_reply_hi"]

    # Alternate inquiry phrasings
    inq_2 = client.post(
        "/api/voice/process",
        json={"transcript": "Hindion-7002 ka price batao", "current_draft": active_draft},
    ).json()
    assert inq_2["invoice"] == active_draft
    assert "210" in inq_2["spoken_reply"]

    # Gemini rate_inquiry intent is also non-destructive
    g_parser = GeminiOrderParser()
    g_inq = g_parser._apply_parsed_order(
        _GeminiParsedOrder(
            intent="rate_inquiry",
            items=[_GeminiParsedItem(product_name="Polyelectrolyte")],
        ),
        LocalHinglishParser().parse("Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180").invoice,
    )
    assert len(g_inq.invoice.items) == 1
    assert g_inq.invoice.items[0].product_name == "Antiscalant"
    assert "240" in g_inq.spoken_reply
    assert g_inq.changed_fields == []


def test_standard_rate_on_demand_and_missing_rate_hint(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Order without rate preserves missing_fields AND mentions standard rate in spoken prompt
    miss_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Metro Aqua Solutions, 2 drum Polyelectrolyte", "current_draft": None},
    )
    assert miss_resp.status_code == 200
    miss_data = miss_resp.json()
    assert miss_data["missing_fields"] == ["items[0].rate"]
    assert "240" in miss_data["spoken_reply"]
    assert "240" in miss_data["spoken_reply_hi"]

    # "standard rate laga do" applies default_rate=240 to missing-rate item
    apply_resp = client.post(
        "/api/voice/process",
        json={"transcript": "standard rate laga do", "current_draft": miss_data["invoice"]},
    )
    assert apply_resp.status_code == 200
    apply_data = apply_resp.json()
    assert apply_data["missing_fields"] == []
    assert apply_data["invoice"]["items"][0]["rate"] == 240.0
    # 50 kg * 240 = 12,000 + 18% GST = 14,160
    assert apply_data["invoice"]["grand_total"] == 14160.0

    # Fresh order with "default rate pe add karo"
    direct_resp = client.post(
        "/api/voice/process",
        json={
            "transcript": "Sharma RO Plant, 2 drum Polyelectrolyte default rate pe add karo",
            "current_draft": None,
        },
    )
    assert direct_resp.status_code == 200
    direct_data = direct_resp.json()
    assert direct_data["invoice"]["items"][0]["rate"] == 240.0
    assert direct_data["invoice"]["grand_total"] == 14160.0

    # Gemini apply_default_rate=True on missing-rate draft
    g_parser = GeminiOrderParser()
    missing_draft = LocalHinglishParser().parse("Metro Aqua Solutions, 2 drum Polyelectrolyte").invoice
    g_apply = g_parser._apply_parsed_order(
        _GeminiParsedOrder(intent="patch_draft", apply_default_rate=True),
        missing_draft,
    )
    assert g_apply.invoice.items[0].rate == 240.0
    assert g_apply.invoice.grand_total == 14160.0


def test_frontend_includes_row_remove_button() -> None:
    html_resp = client.get("/")
    assert html_resp.status_code == 200
    assert 'colspan="7"' in html_resp.text

    js_resp = client.get("/static/app.js")
    assert js_resp.status_code == 200
    assert "invoice-row-remove-btn" in js_resp.text
    assert 'recalculateDraft(cloned, "items.removed")' in js_resp.text
