"""Pure deterministic dispatch sticker generator."""

from __future__ import annotations

from app.models.schemas import InvoiceDraft, StickerItem


def generate_stickers(draft: InvoiceDraft) -> list[StickerItem]:
    """Generate individual BOX 1/N & DRUM 1/N dispatch stickers for each item unit."""
    stickers: list[StickerItem] = []
    party_name = draft.party.name if draft.party else "Walk-in / Unassigned Party"

    for item_idx, item in enumerate(draft.items, start=1):
        total_units = int(item.quantity)
        if total_units <= 0:
            continue

        prefix = item.container_type.strip().upper() or "UNIT"
        pack_num = f"{item.pack_size:g}"
        pack_display = f"{pack_num} {item.unit}".strip()

        for unit_idx in range(1, total_units + 1):
            stickers.append(
                StickerItem(
                    sticker_id=f"{item_idx}-{unit_idx}",
                    unit_badge=f"{prefix} {unit_idx}/{total_units}",
                    label_index=unit_idx,
                    label_total=total_units,
                    product_name=item.product_name,
                    pack_display=pack_display,
                    container_type=item.container_type,
                    hsn_code=item.hsn_code,
                    party_name=party_name,
                    invoice_number=draft.invoice_number,
                    barcode_value=f"{draft.invoice_number}-{item_idx:02d}-{unit_idx:02d}",
                )
            )

    return stickers
