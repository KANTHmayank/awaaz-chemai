"""Slice 3 verification tests: ReportLab Invoice/Stickers PDF export & guards."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.services.pdf_export import format_currency, resolve_font_config

client = TestClient(app)


def _create_sharma_order_draft() -> dict:
    resp = client.post(
        "/api/voice/process",
        json={
            "transcript": (
                "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, "
                "2 drum Hindion-7002 25kg rate 210, 5% discount, 18% GST"
            ),
            "current_draft": None,
        },
    )
    assert resp.status_code == 200
    return resp.json()["invoice"]


def _create_noida_interstate_draft() -> dict:
    resp = client.post(
        "/api/voice/process",
        json={
            "transcript": (
                "Apex Utilities, 4 dabbe Antiscalant 25kg rate 180, "
                "2 drum Hindion-7002 25kg rate 210, 5% discount, 18% GST"
            ),
            "current_draft": None,
        },
    )
    assert resp.status_code == 200
    data = resp.json()["invoice"]
    assert data["gst_mode"] == "IGST"
    return data


def test_export_invoice_and_stickers_pdf_intrastate() -> None:
    draft = _create_sharma_order_draft()
    assert draft["gst_mode"] == "CGST_SGST"
    assert draft["grand_total"] == 31948.50

    inv_resp = client.post("/api/export/invoice-pdf", json={"invoice_draft": draft})
    assert inv_resp.status_code == 200
    assert inv_resp.headers["content-type"] == "application/pdf"
    assert "invoice-INV-2026-001.pdf" in inv_resp.headers["content-disposition"]
    assert inv_resp.content.startswith(b"%PDF")
    assert len(inv_resp.content) > 1500

    stk_resp = client.post("/api/export/stickers-pdf", json={"invoice_draft": draft})
    assert stk_resp.status_code == 200
    assert stk_resp.headers["content-type"] == "application/pdf"
    assert "stickers-INV-2026-001.pdf" in stk_resp.headers["content-disposition"]
    assert stk_resp.content.startswith(b"%PDF")
    assert len(stk_resp.content) > 2000


def test_export_invoice_and_stickers_pdf_interstate_and_bare_payload() -> None:
    draft = _create_noida_interstate_draft()

    # Verify bare InvoiceDraft payload shape also works cleanly alongside wrapped payload
    inv_resp = client.post("/api/export/invoice-pdf", json=draft)
    assert inv_resp.status_code == 200
    assert inv_resp.headers["content-type"] == "application/pdf"
    assert inv_resp.content.startswith(b"%PDF")
    assert len(inv_resp.content) > 1500

    stk_resp = client.post("/api/export/stickers-pdf", json=draft)
    assert stk_resp.status_code == 200
    assert stk_resp.headers["content-type"] == "application/pdf"
    assert stk_resp.content.startswith(b"%PDF")
    assert len(stk_resp.content) > 2000


def test_stickers_pdf_pagination_over_eight_labels() -> None:
    draft = _create_sharma_order_draft()
    # 8 boxes + 2 drums = 10 stickers (forces page 2 on 2x4 grid)
    draft["items"][0]["quantity"] = 8
    stk_resp = client.post("/api/export/stickers-pdf", json={"invoice_draft": draft})
    assert stk_resp.status_code == 200
    assert stk_resp.content.startswith(b"%PDF")
    assert len(stk_resp.content) > 3000


def test_export_guard_blocks_missing_rate_and_empty_items() -> None:
    # 1. Empty items draft
    empty_draft = {"invoice_number": "INV-EMPTY", "items": []}
    for endpoint in ("/api/export/invoice-pdf", "/api/export/stickers-pdf"):
        resp = client.post(endpoint, json={"invoice_draft": empty_draft})
        assert resp.status_code == 400
        assert "no items" in resp.json()["detail"].lower()

    # 2. Missing rate draft
    missing_resp = client.post(
        "/api/voice/process",
        json={"transcript": "Metro Aqua Solutions, 2 drum Polyelectrolyte", "current_draft": None},
    )
    assert missing_resp.status_code == 200
    missing_draft = missing_resp.json()["invoice"]

    for endpoint in ("/api/export/invoice-pdf", "/api/export/stickers-pdf"):
        resp = client.post(endpoint, json={"invoice_draft": missing_draft})
        assert resp.status_code == 400
        detail = resp.json()["detail"]
        assert "Polyelectrolyte" in detail
        assert "rate" in detail.lower()

    # 3. Zero rate draft
    zero_draft = _create_sharma_order_draft()
    zero_draft["items"][1]["rate"] = 0
    for endpoint in ("/api/export/invoice-pdf", "/api/export/stickers-pdf"):
        resp = client.post(endpoint, json={"invoice_draft": zero_draft})
        assert resp.status_code == 400
        assert "Hindion-7002" in resp.json()["detail"]


def test_currency_rendering_guard_never_uses_helvetica_with_rupee() -> None:
    fonts = resolve_font_config()
    if fonts.regular == "Helvetica":
        assert fonts.currency == "Rs. "
    else:
        assert fonts.regular == "DejaVuSans"
        assert fonts.currency == "₹"
    assert format_currency(31948.5, fonts.currency).endswith("31,948.50")
