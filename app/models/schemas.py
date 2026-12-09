"""Pydantic data contracts for Awaaz ChemAI."""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.config import SUPPLIER_PROFILE


class Party(BaseModel):
    """Buyer B2B party profile."""

    id: str | None = None
    name: str
    city: str = ""
    state: str = ""
    state_code: str = ""
    gstin: str = ""
    address: str = ""


class OrderItem(BaseModel):
    """Single chemical line item in an order/invoice."""

    product_id: str | None = None
    product_name: str
    hsn_code: str = ""
    quantity: int = Field(default=1, ge=0)
    container_type: str = "Box"
    pack_size: float = Field(default=25.0, gt=0)
    unit: str = "kg"
    total_quantity: float = 0.0
    rate: float | None = None
    gst_rate: float = Field(default=18.0, ge=0)
    line_total: float = 0.0
    is_ambiguous: bool = False
    candidates: list[str] = Field(default_factory=list)


class InvoiceDraft(BaseModel):
    """Complete GST invoice draft with deterministic tax totals."""

    invoice_number: str = "INV-2026-001"
    invoice_date: str = Field(default_factory=lambda: date.today().isoformat())
    supplier: dict[str, str] = Field(default_factory=lambda: dict(SUPPLIER_PROFILE))
    party: Party | None = None
    items: list[OrderItem] = Field(default_factory=list)
    discount_percent: float = Field(default=0.0, ge=0.0, le=100.0)
    subtotal: float = 0.0
    discount_amount: float = 0.0
    taxable_amount: float = 0.0
    gst_mode: Literal["CGST_SGST", "IGST"] = "CGST_SGST"
    cgst_rate: float = 9.0
    sgst_rate: float = 9.0
    igst_rate: float = 0.0
    cgst_amount: float = 0.0
    sgst_amount: float = 0.0
    igst_amount: float = 0.0
    total_gst: float = 0.0
    grand_total: float = 0.0


class StickerItem(BaseModel):
    """Individual dispatch label for a box, drum, bag, or carboy."""

    sticker_id: str
    unit_badge: str
    label_index: int
    label_total: int
    product_name: str
    pack_display: str
    container_type: str
    hsn_code: str = ""
    party_name: str = ""
    invoice_number: str = ""
    barcode_value: str


class VoiceRequest(BaseModel):
    """Inbound Hinglish transcript and optional active draft."""

    transcript: str
    current_draft: InvoiceDraft | None = None


IntentType = Literal[
    "new_order",
    "patch_draft",
    "remove_item",
    "confirm_order",
    "rate_inquiry",
    "catalogue_inquiry",
    "general_inquiry",
    "reset",
]


class VoiceResponse(BaseModel):
    """Structured response returned after voice parsing and billing."""

    invoice: InvoiceDraft
    stickers: list[StickerItem] = Field(default_factory=list)
    spoken_reply: str = ""
    spoken_reply_hi: str = ""
    changed_fields: list[str] = Field(default_factory=list)
    missing_fields: list[str] = Field(default_factory=list)
    ambiguities: list[dict[str, Any]] = Field(default_factory=list)
    engine_mode: Literal["gemini", "local_fallback"] = "local_fallback"
    fallback_reason: str | None = None
    transcript: str | None = None
    intent: IntentType = "new_order"
    thinking_steps: list[str] = Field(default_factory=list)
    order_confirmed: bool = False


class TTSRequest(BaseModel):
    """Text-to-speech synthesis request payload."""

    text: str
    voice: Literal["hi-IN-SwaraNeural", "hi-IN-MadhurNeural"] = "hi-IN-SwaraNeural"
