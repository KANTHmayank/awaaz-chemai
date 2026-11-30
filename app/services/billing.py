"""Pure deterministic GST & discount calculator (never use an LLM for math)."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP

from app.config import SUPPLIER_PROFILE, SUPPLIER_STATE_CODE
from app.models.schemas import InvoiceDraft, OrderItem, Party

_TWO_DP = Decimal("0.01")
_HUNDRED = Decimal("100")
_TWO = Decimal("2")
_DEFAULT_GST_RATE = Decimal("18")


def _q2(value: Decimal) -> Decimal:
    """Quantize a Decimal to 2 decimal places using standard half-up rounding."""
    return value.quantize(_TWO_DP, rounding=ROUND_HALF_UP)


def _to_decimal(value: float | int | str | None, default: str = "0") -> Decimal:
    """Safely convert numeric values into Decimal via string representation."""
    if value is None:
        return Decimal(default)
    return Decimal(str(value))


def _resolve_party_state_code(party: Party | None) -> str:
    """Extract 2-digit GST state code from party profile or GSTIN."""
    if party is None:
        return ""
    if party.state_code and party.state_code.strip():
        return party.state_code.strip()[:2]
    if party.gstin and len(party.gstin.strip()) >= 2:
        return party.gstin.strip()[:2]
    return ""


def get_missing_rate_products(draft: InvoiceDraft) -> list[str]:
    """Return product names whose rate is missing or <= 0."""
    return [
        item.product_name
        for item in draft.items
        if item.rate is None or item.rate <= 0
    ]


def calculate_invoice(draft: InvoiceDraft) -> InvoiceDraft:
    """Recalculate all line items, discount, CGST/SGST or IGST, and grand total."""
    updated_items: list[OrderItem] = []
    subtotal = Decimal("0.00")
    active_gst_rates: set[Decimal] = set()

    for item in draft.items:
        qty_dec = _to_decimal(item.quantity)
        pack_dec = _to_decimal(item.pack_size)
        total_qty = _q2(qty_dec * pack_dec)

        if item.rate is None or item.rate <= 0:
            line_total = Decimal("0.00")
        else:
            rate_dec = _to_decimal(item.rate)
            line_total = _q2(total_qty * rate_dec)
            active_gst_rates.add(_to_decimal(item.gst_rate, "18"))

        subtotal = _q2(subtotal + line_total)
        updated_items.append(
            item.model_copy(
                update={
                    "total_quantity": float(total_qty),
                    "line_total": float(line_total),
                }
            )
        )

    discount_pct = _to_decimal(draft.discount_percent)
    discount_amount = _q2(subtotal * discount_pct / _HUNDRED)
    taxable_amount = _q2(subtotal - discount_amount)

    supplier_state = (
        draft.supplier.get("state_code") if draft.supplier else None
    ) or SUPPLIER_STATE_CODE
    buyer_state = _resolve_party_state_code(draft.party)
    is_intra_state = buyer_state == supplier_state

    # Determine applicable GST rate (uniform 18% in catalogue; proportional fallback if mixed).
    if not active_gst_rates:
        effective_gst_rate = _DEFAULT_GST_RATE
    elif len(active_gst_rates) == 1:
        effective_gst_rate = next(iter(active_gst_rates))
    else:
        # Mixed GST rates: derive weighted average rate from discounted line totals.
        weighted_tax = Decimal("0.00")
        for item in updated_items:
            if item.line_total > 0:
                line_dec = _to_decimal(item.line_total)
                discounted_line = line_dec * (_HUNDRED - discount_pct) / _HUNDRED
                weighted_tax += discounted_line * _to_decimal(item.gst_rate) / _HUNDRED
        effective_gst_rate = (
            (weighted_tax / taxable_amount) * _HUNDRED
            if taxable_amount > 0
            else _DEFAULT_GST_RATE
        )

    if is_intra_state:
        gst_mode = "CGST_SGST"
        half_rate = effective_gst_rate / _TWO
        cgst_rate = half_rate
        sgst_rate = half_rate
        igst_rate = Decimal("0")
        cgst_amount = _q2(taxable_amount * cgst_rate / _HUNDRED)
        sgst_amount = _q2(taxable_amount * sgst_rate / _HUNDRED)
        igst_amount = Decimal("0.00")
    else:
        gst_mode = "IGST"
        cgst_rate = Decimal("0")
        sgst_rate = Decimal("0")
        igst_rate = effective_gst_rate
        cgst_amount = Decimal("0.00")
        sgst_amount = Decimal("0.00")
        igst_amount = _q2(taxable_amount * igst_rate / _HUNDRED)

    total_gst = _q2(cgst_amount + sgst_amount + igst_amount)
    grand_total = _q2(taxable_amount + total_gst)

    return draft.model_copy(
        update={
            "supplier": draft.supplier or dict(SUPPLIER_PROFILE),
            "items": updated_items,
            "subtotal": float(subtotal),
            "discount_amount": float(discount_amount),
            "taxable_amount": float(taxable_amount),
            "gst_mode": gst_mode,
            "cgst_rate": float(_q2(cgst_rate)),
            "sgst_rate": float(_q2(sgst_rate)),
            "igst_rate": float(_q2(igst_rate)),
            "cgst_amount": float(cgst_amount),
            "sgst_amount": float(sgst_amount),
            "igst_amount": float(igst_amount),
            "total_gst": float(total_gst),
            "grand_total": float(grand_total),
        }
    )
