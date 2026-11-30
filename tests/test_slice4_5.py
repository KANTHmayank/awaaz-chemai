"""Slice 4.5 verification tests: SQLite invoice history, search/filter API, auto-save & UI."""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.main import app
from app.models.schemas import InvoiceDraft
from app.services.history_db import (
    delete_invoice,
    get_invoice,
    get_next_invoice_number,
    init_db,
    list_invoices,
    save_invoice,
)
from app.services.parser_gemini import (
    GeminiOrderParser,
    _GeminiParsedItem,
    _GeminiParsedOrder,
)

client = TestClient(app)


def _make_draft(
    monkeypatch,
    transcript: str,
    *,
    invoice_number: str = "INV-2026-001",
    invoice_date: str = "2026-11-29",
) -> dict:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    resp = client.post(
        "/api/voice/process",
        json={
            "transcript": transcript,
            "current_draft": {"invoice_number": invoice_number, "items": []},
        },
    )
    assert resp.status_code == 200
    draft = resp.json()["invoice"]
    draft["invoice_number"] = invoice_number
    draft["invoice_date"] = invoice_date
    return draft


def test_history_db_save_and_idempotent_upsert(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "nested" / "invoices.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    created_path = init_db()
    assert created_path == db_path
    assert db_path.is_file()

    # Initial save for Sharma RO Plant -> ₹31,948.50, 6 stickers
    draft_dict = _make_draft(
        monkeypatch,
        "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, "
        "2 drum Hindion-7002 25kg rate 210, 5% discount, 18% GST",
        invoice_number="INV-2026-001",
        invoice_date="2026-11-25",
    )
    save_resp = client.post("/api/invoices/save", json={"invoice_draft": draft_dict})
    assert save_resp.status_code == 200
    saved = save_resp.json()
    assert saved["status"] == "saved"
    assert saved["invoice_number"] == "INV-2026-001"
    assert saved["party_name"] == "Sharma RO Plant"
    assert saved["grand_total"] == 31948.50
    assert saved["sticker_count"] == 6
    assert saved["item_count"] == 2

    # Edit Hindion-7002 rate to 220 and upsert SAME invoice_number -> no duplicate row
    draft_dict["items"][1]["rate"] = 220.0
    upsert_resp = client.post("/api/invoices/save", json=draft_dict)
    assert upsert_resp.status_code == 200
    upserted = upsert_resp.json()
    assert upserted["grand_total"] == 32509.00

    all_rows = client.get("/api/invoices").json()
    assert all_rows["count"] == 1
    assert all_rows["invoices"][0]["invoice_number"] == "INV-2026-001"
    assert all_rows["invoices"][0]["grand_total"] == 32509.00
    assert all_rows["invoices"][0]["created_at"] == saved["created_at"]


def test_history_filtering_by_company_invoice_number_and_date_range(
    tmp_path: Path, monkeypatch
) -> None:
    db_path = tmp_path / "filters.db"
    monkeypatch.setenv("DB_PATH", str(db_path))

    d1 = InvoiceDraft.model_validate(
        _make_draft(
            monkeypatch,
            "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180",
            invoice_number="INV-2026-001",
            invoice_date="2026-11-10",
        )
    )
    d2 = InvoiceDraft.model_validate(
        _make_draft(
            monkeypatch,
            "Apex Utilities Noida, 2 drum Hindion-7020 25kg rate 225",
            invoice_number="INV-2026-002",
            invoice_date="2026-11-20",
        )
    )
    d3 = InvoiceDraft.model_validate(
        _make_draft(
            monkeypatch,
            "Metro Aqua Solutions, 3 dabbe Antiscalant 25kg rate 180",
            invoice_number="INV-2026-003",
            invoice_date="2026-11-28",
        )
    )
    save_invoice(d1, 4)
    save_invoice(d2, 2)
    save_invoice(d3, 3)

    # Filter by company name (case-insensitive)
    by_company = client.get("/api/invoices", params={"q": "sharma"}).json()
    assert by_company["count"] == 1
    assert by_company["invoices"][0]["invoice_number"] == "INV-2026-001"

    by_party_param = client.get("/api/invoices", params={"party": "apex"}).json()
    assert by_party_param["count"] == 1
    assert by_party_param["invoices"][0]["party_name"] == "Apex Utilities"

    # Filter by invoice number
    by_inv = client.get("/api/invoices", params={"q": "INV-2026-002"}).json()
    assert by_inv["count"] == 1
    assert by_inv["invoices"][0]["party_name"] == "Apex Utilities"

    # Filter by date range
    by_range = client.get(
        "/api/invoices",
        params={"date_from": "2026-11-15", "date_to": "2026-11-25"},
    ).json()
    assert by_range["count"] == 1
    assert by_range["invoices"][0]["invoice_number"] == "INV-2026-002"

    # Ordering newest updated first
    listed = list_invoices()
    assert [row["invoice_number"] for row in listed] == [
        "INV-2026-003",
        "INV-2026-002",
        "INV-2026-001",
    ]


def test_auto_save_on_pdf_and_stickers_export(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "autosave.db"
    monkeypatch.setenv("DB_PATH", str(db_path))

    # Empty items rejected by /api/invoices/save
    empty_save = client.post(
        "/api/invoices/save",
        json={"invoice_draft": {"invoice_number": "INV-2026-099", "items": []}},
    )
    assert empty_save.status_code == 400

    # Missing-rate export blocked (400) and NOT auto-saved
    missing_draft = _make_draft(
        monkeypatch,
        "Metro Aqua Solutions, 2 drum Polyelectrolyte",
        invoice_number="INV-2026-010",
    )
    blocked = client.post("/api/export/invoice-pdf", json={"invoice_draft": missing_draft})
    assert blocked.status_code == 400
    assert client.get("/api/invoices").json()["count"] == 0

    # Successful invoice PDF export auto-saves INV-2026-011
    inv_draft = _make_draft(
        monkeypatch,
        "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180",
        invoice_number="INV-2026-011",
    )
    pdf_resp = client.post("/api/export/invoice-pdf", json={"invoice_draft": inv_draft})
    assert pdf_resp.status_code == 200
    assert pdf_resp.content.startswith(b"%PDF")

    # Successful stickers PDF export auto-saves INV-2026-012
    stk_draft = _make_draft(
        monkeypatch,
        "Apex Utilities Noida, 2 drum Hindion-7020 25kg rate 225",
        invoice_number="INV-2026-012",
    )
    stk_resp = client.post("/api/export/stickers-pdf", json={"invoice_draft": stk_draft})
    assert stk_resp.status_code == 200
    assert stk_resp.content.startswith(b"%PDF")

    history = client.get("/api/invoices").json()
    assert history["count"] == 2
    saved_nums = {row["invoice_number"] for row in history["invoices"]}
    assert saved_nums == {"INV-2026-011", "INV-2026-012"}


def test_reload_and_delete_invoice_roundtrip(tmp_path: Path, monkeypatch) -> None:
    db_path = tmp_path / "reload.db"
    monkeypatch.setenv("DB_PATH", str(db_path))

    draft = _make_draft(
        monkeypatch,
        "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, 2 drum Hindion-7002 25kg rate 210, 5% discount",
        invoice_number="INV-2026-007",
    )
    assert client.post("/api/invoices/save", json={"invoice_draft": draft}).status_code == 200

    loaded_resp = client.get("/api/invoices/INV-2026-007")
    assert loaded_resp.status_code == 200
    loaded = loaded_resp.json()
    assert loaded["invoice"]["invoice_number"] == "INV-2026-007"
    assert loaded["invoice"]["party"]["name"] == "Sharma RO Plant"
    assert loaded["invoice"]["grand_total"] == 31948.50
    assert len(loaded["stickers"]) == 6
    assert loaded["stickers"][0]["barcode_value"] == "INV-2026-007-01-01"

    # Direct service get_invoice check
    direct = get_invoice("INV-2026-007")
    assert direct is not None
    assert direct["metadata"]["grand_total"] == 31948.50

    # Delete invoice and verify 404 afterwards
    del_resp = client.delete("/api/invoices/INV-2026-007")
    assert del_resp.status_code == 200
    assert del_resp.json() == {"status": "deleted", "invoice_number": "INV-2026-007"}
    assert client.get("/api/invoices/INV-2026-007").status_code == 404
    assert client.delete("/api/invoices/INV-2026-007").status_code == 404
    assert delete_invoice("INV-2026-007") is False


def test_sequential_next_invoice_number_and_parser_preservation(
    tmp_path: Path, monkeypatch
) -> None:
    db_path = tmp_path / "seq.db"
    monkeypatch.setenv("DB_PATH", str(db_path))
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Empty DB -> INV-2026-001 (or current year)
    r0 = client.get("/api/invoices/next-number")
    assert r0.status_code == 200
    first_num = r0.json()["invoice_number"]
    assert first_num.endswith("-001")
    assert get_next_invoice_number(year=2026) == "INV-2026-001"

    # Save INV-2026-001 -> next becomes INV-2026-002
    d1 = _make_draft(
        monkeypatch,
        "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180",
        invoice_number="INV-2026-001",
    )
    client.post("/api/invoices/save", json={"invoice_draft": d1})
    assert get_next_invoice_number(year=2026) == "INV-2026-002"

    # Reset flow passes empty skeleton with next_number -> local parser preserves INV-2026-002
    next_api = client.get("/api/invoices/next-number").json()["invoice_number"]
    voice_resp = client.post(
        "/api/voice/process",
        json={
            "transcript": "Apex Utilities Noida, 2 drum Hindion-7020 25kg rate 225",
            "current_draft": {"invoice_number": next_api, "items": []},
        },
    )
    assert voice_resp.status_code == 200
    v_data = voice_resp.json()
    assert v_data["invoice"]["invoice_number"] == next_api
    assert v_data["stickers"][0]["invoice_number"] == next_api
    assert v_data["stickers"][0]["barcode_value"] == f"{next_api}-01-01"

    # Gemini parser also preserves pre-assigned sequential invoice_number on new_order
    g_res = GeminiOrderParser()._apply_parsed_order(
        _GeminiParsedOrder(
            intent="new_order",
            party_name="Apex Utilities",
            items=[_GeminiParsedItem(product_name="Hindion-7020", quantity=2, rate=225.0)],
        ),
        InvoiceDraft(invoice_number="INV-2026-005", items=[]),
    )
    assert g_res.invoice.invoice_number == "INV-2026-005"
    assert g_res.stickers[0].invoice_number == "INV-2026-005"


def test_frontend_history_drawer_markup_and_js_hooks() -> None:
    html = client.get("/").text
    assert 'id="history-btn"' in html
    assert 'id="history-count"' in html
    assert 'id="history-drawer"' in html
    assert 'id="history-search-input"' in html
    assert 'id="history-date-from"' in html
    assert 'id="history-date-to"' in html
    assert 'id="history-clear-filters-btn"' in html

    js = client.get("/static/app.js").text
    assert "/api/invoices/save" in js
    assert "/api/invoices/next-number" in js
    assert "loadInvoiceFromHistory" in js
