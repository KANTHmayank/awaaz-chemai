"""Slice 1 verification tests: config safety, master data, GST math, and stickers."""

from __future__ import annotations

import json
from pathlib import Path

from app import config
from app.models.schemas import InvoiceDraft, OrderItem, Party
from app.services.billing import calculate_invoice, get_missing_rate_products
from app.services.stickers import generate_stickers

DATA_DIR = Path(__file__).resolve().parent.parent / "app" / "data"


def _load_parties() -> list[dict]:
    return json.loads((DATA_DIR / "parties.json").read_text(encoding="utf-8"))


def _load_catalogue() -> list[dict]:
    return json.loads((DATA_DIR / "catalogue.json").read_text(encoding="utf-8"))


def _sample_order_items(hindion_rate: float = 210.0) -> list[OrderItem]:
    return [
        OrderItem(
            product_id="antiscalant",
            product_name="Antiscalant",
            hsn_code="38249900",
            quantity=4,
            container_type="Box",
            pack_size=25,
            unit="kg",
            rate=180.0,
            gst_rate=18.0,
        ),
        OrderItem(
            product_id="hindion-7002",
            product_name="Hindion-7002",
            hsn_code="39140090",
            quantity=2,
            container_type="Drum",
            pack_size=25,
            unit="kg",
            rate=hindion_rate,
            gst_rate=18.0,
        ),
    ]


def test_config_safe_without_env_and_placeholder(monkeypatch) -> None:
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    assert config.get_gemini_api_key() is None
    assert config.is_gemini_configured() is False

    monkeypatch.setenv("GEMINI_API_KEY", "your_gemini_api_key_here")
    assert config.get_gemini_api_key() is None
    assert config.is_gemini_configured() is False

    monkeypatch.setenv("GEMINI_API_KEY", "   ")
    assert config.is_gemini_configured() is False

    monkeypatch.setenv("GEMINI_API_KEY", "dummy-test-value-not-real")
    assert config.is_gemini_configured() is True


def test_master_data_catalogue_and_parties() -> None:
    catalogue = _load_catalogue()
    parties = _load_parties()

    assert len(catalogue) == 6
    names = [item["name"] for item in catalogue]
    assert names == [
        "Antiscalant",
        "Polyelectrolyte",
        "Hydrogen Peroxide",
        "pH Correction Chemical",
        "Hindion-7002",
        "Hindion-7020",
    ]
    hsn_by_name = {item["name"]: item["hsn_code"] for item in catalogue}
    assert hsn_by_name["Antiscalant"] == "38249900"
    assert hsn_by_name["Polyelectrolyte"] == "39069090"
    assert hsn_by_name["Hydrogen Peroxide"] == "28470000"
    assert hsn_by_name["pH Correction Chemical"] == "38249990"
    assert hsn_by_name["Hindion-7002"] == "39140090"
    assert hsn_by_name["Hindion-7020"] == "39140090"
    assert all(item["gst_rate"] == 18 for item in catalogue)

    assert len(parties) == 5
    party_names = [p["name"] for p in parties]
    assert party_names == [
        "Sharma RO Plant",
        "Metro Aqua Solutions",
        "Apex Utilities",
        "Verma Water Works",
        "Sunrise Bottlers",
    ]


def test_exact_gst_calculation_sharma_ro_plant() -> None:
    sharma = Party(**_load_parties()[0])
    draft = InvoiceDraft(
        invoice_number="INV-2026-001",
        party=sharma,
        items=_sample_order_items(hindion_rate=210.0),
        discount_percent=5.0,
    )

    result = calculate_invoice(draft)

    assert result.items[0].total_quantity == 100.0
    assert result.items[0].line_total == 18000.0
    assert result.items[1].total_quantity == 50.0
    assert result.items[1].line_total == 10500.0

    assert result.subtotal == 28500.0
    assert result.discount_amount == 1425.0
    assert result.taxable_amount == 27075.0
    assert result.gst_mode == "CGST_SGST"
    assert result.cgst_rate == 9.0
    assert result.sgst_rate == 9.0
    assert result.igst_rate == 0.0
    assert result.cgst_amount == 2436.75
    assert result.sgst_amount == 2436.75
    assert result.igst_amount == 0.0
    assert result.total_gst == 4873.50
    assert result.grand_total == 31948.50


def test_post_edit_gst_calculation_rate_220() -> None:
    sharma = Party(**_load_parties()[0])
    draft = InvoiceDraft(
        invoice_number="INV-2026-001",
        party=sharma,
        items=_sample_order_items(hindion_rate=220.0),
        discount_percent=5.0,
    )

    result = calculate_invoice(draft)

    assert result.items[1].line_total == 11000.0
    assert result.subtotal == 29000.0
    assert result.discount_amount == 1450.0
    assert result.taxable_amount == 27550.0
    assert result.gst_mode == "CGST_SGST"
    assert result.cgst_amount == 2479.50
    assert result.sgst_amount == 2479.50
    assert result.total_gst == 4959.0
    assert result.grand_total == 32509.0


def test_interstate_igst_for_noida_party() -> None:
    parties = _load_parties()
    apex_noida = Party(**next(p for p in parties if p["name"] == "Apex Utilities"))
    draft = InvoiceDraft(
        invoice_number="INV-2026-002",
        party=apex_noida,
        items=_sample_order_items(hindion_rate=210.0),
        discount_percent=5.0,
    )

    result = calculate_invoice(draft)

    assert result.gst_mode == "IGST"
    assert result.cgst_rate == 0.0
    assert result.sgst_rate == 0.0
    assert result.igst_rate == 18.0
    assert result.cgst_amount == 0.0
    assert result.sgst_amount == 0.0
    assert result.igst_amount == 4873.50
    assert result.total_gst == 4873.50
    assert result.grand_total == 31948.50


def test_missing_rate_resilience() -> None:
    sharma = Party(**_load_parties()[0])
    items = [
        OrderItem(
            product_id="antiscalant",
            product_name="Antiscalant",
            hsn_code="38249900",
            quantity=4,
            container_type="Box",
            pack_size=25,
            unit="kg",
            rate=180.0,
            gst_rate=18.0,
        ),
        OrderItem(
            product_id="polyelectrolyte",
            product_name="Polyelectrolyte",
            hsn_code="39069090",
            quantity=2,
            container_type="Bag",
            pack_size=25,
            unit="kg",
            rate=None,
            gst_rate=18.0,
        ),
    ]
    draft = InvoiceDraft(party=sharma, items=items, discount_percent=0.0)
    result = calculate_invoice(draft)

    assert result.items[0].line_total == 18000.0
    assert result.items[1].line_total == 0.0
    assert result.subtotal == 18000.0
    assert result.grand_total == 21240.0
    assert get_missing_rate_products(result) == ["Polyelectrolyte"]


def test_six_sticker_generation() -> None:
    sharma = Party(**_load_parties()[0])
    draft = calculate_invoice(
        InvoiceDraft(
            invoice_number="INV-2026-001",
            party=sharma,
            items=_sample_order_items(hindion_rate=210.0),
            discount_percent=5.0,
        )
    )

    stickers = generate_stickers(draft)

    assert len(stickers) == 6
    assert [s.unit_badge for s in stickers] == [
        "BOX 1/4",
        "BOX 2/4",
        "BOX 3/4",
        "BOX 4/4",
        "DRUM 1/2",
        "DRUM 2/2",
    ]
    assert stickers[0].product_name == "Antiscalant"
    assert stickers[0].pack_display == "25 kg"
    assert stickers[0].party_name == "Sharma RO Plant"
    assert stickers[4].product_name == "Hindion-7002"
    assert stickers[4].hsn_code == "39140090"
    assert len({s.barcode_value for s in stickers}) == 6
