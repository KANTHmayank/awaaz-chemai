"""Slice 4 verification tests: Frontend HTML/static serving & 4-demo end-to-end flows."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_root_serves_awaaz_chemai_html_and_static_assets() -> None:
    resp = client.get("/")
    assert resp.status_code == 200
    assert "text/html" in resp.headers["content-type"]
    html = resp.text
    assert "Awaaz ChemAI" in html
    assert "/static/styles.css" in html
    assert "/static/app.js" in html

    css_resp = client.get("/static/styles.css")
    assert css_resp.status_code == 200
    assert "cellFlash" in css_resp.text

    js_resp = client.get("/static/app.js")
    assert js_resp.status_code == 200
    assert "/api/voice/process" in js_resp.text


def test_slice4_four_demo_cycle_end_to_end(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)

    # Demo 1: Full intra-state Hinglish order -> 31,948.50, CGST_SGST, 6 stickers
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
    assert d1["invoice"]["gst_mode"] == "CGST_SGST"
    assert d1["invoice"]["grand_total"] == 31948.50
    assert len(d1["stickers"]) == 6

    # Demo 2: Single-field voice edit -> 32,509.00
    r2 = client.post(
        "/api/voice/process",
        json={
            "transcript": "Hindion-7002 ka rate 220 kar do",
            "current_draft": d1["invoice"],
        },
    )
    assert r2.status_code == 200
    d2 = r2.json()
    assert d2["invoice"]["grand_total"] == 32509.00
    assert "items[1].rate" in d2["changed_fields"]

    # Demo 3: Missing rate edge case -> amber missing field + export guard 400
    r3 = client.post(
        "/api/voice/process",
        json={
            "transcript": "Metro Aqua Solutions, 3 dabbe Antiscalant 25kg",
            "current_draft": d2["invoice"],
        },
    )
    assert r3.status_code == 200
    d3 = r3.json()
    assert d3["invoice"]["party"]["name"] == "Metro Aqua Solutions"
    assert d3["invoice"]["items"][0]["quantity"] == 3
    assert d3["missing_fields"] == ["items[0].rate"]

    pdf_guard = client.post(
        "/api/export/invoice-pdf",
        json={"invoice_draft": d3["invoice"]},
    )
    assert pdf_guard.status_code == 400
    assert "Antiscalant" in pdf_guard.json()["detail"]

    # Demo 4: Inter-state IGST + Hindion ambiguity edge case + pill resolution
    r4 = client.post(
        "/api/voice/process",
        json={
            "transcript": "Apex Utilities Noida, 2 drum Hindion 25kg rate 210",
            "current_draft": d3["invoice"],
        },
    )
    assert r4.status_code == 200
    d4 = r4.json()
    assert d4["invoice"]["party"]["name"] == "Apex Utilities"
    assert d4["invoice"]["gst_mode"] == "IGST"
    assert len(d4["ambiguities"]) == 1
    assert d4["ambiguities"][0]["candidates"] == ["Hindion-7002", "Hindion-7020"]

    r4_resolved = client.post(
        "/api/voice/process",
        json={
            "transcript": "Hindion-7020 kar do",
            "current_draft": d4["invoice"],
        },
    )
    assert r4_resolved.status_code == 200
    d4r = r4_resolved.json()
    assert d4r["invoice"]["items"][0]["product_name"] == "Hindion-7020"
    assert d4r["invoice"]["items"][0]["quantity"] == 2
    assert d4r["invoice"]["items"][0]["rate"] == 210.0
    assert d4r["invoice"]["gst_mode"] == "IGST"
    assert d4r["ambiguities"] == []
