"""Abstract Strategy interface and shared deterministic response builder for parsers."""

from __future__ import annotations

import json
from abc import ABC, abstractmethod
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from typing import Any, Literal

from app.config import DATA_DIR
from app.models.schemas import InvoiceDraft, VoiceResponse
from app.services.billing import calculate_invoice, get_missing_rate_products
from app.services.stickers import generate_stickers

SAMPLE_COMMANDS: list[dict[str, str]] = [
    {
        "label": "1. Full Hinglish Order",
        "transcript": (
            "Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, "
            "2 drum Hindion-7002 25kg rate 210, 5% discount, 18% GST"
        ),
    },
    {
        "label": "2. Voice Rate Edit",
        "transcript": "Hindion-7002 ka rate 220 kar do",
    },
    {
        "label": "3. Missing Rate Check",
        "transcript": "Metro Aqua Solutions, 2 drum Polyelectrolyte",
    },
]


@lru_cache(maxsize=1)
def load_catalogue() -> list[dict[str, Any]]:
    """Load pre-defined chemical catalogue from app/data/catalogue.json."""
    return json.loads((DATA_DIR / "catalogue.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=1)
def load_parties() -> list[dict[str, Any]]:
    """Load sample B2B parties from app/data/parties.json."""
    return json.loads((DATA_DIR / "parties.json").read_text(encoding="utf-8"))


def _format_inr_hi(amount: float) -> str:
    """Format INR amount cleanly in natural spoken Devanagari Hindi."""
    quantized = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    rupees = int(quantized)
    paise = int((quantized - rupees) * 100)
    rupees_str = f"{rupees:,}"
    if paise > 0:
        return f"{rupees_str} रुपये {paise} पैसे"
    return f"{rupees_str} रुपये"


def _format_rate_str(rate: float | int) -> str:
    """Format unit rate cleanly without trailing .0 for whole numbers."""
    val = float(rate)
    return str(int(val)) if val.is_integer() else f"{val:g}"


def _unit_hi(unit: str) -> str:
    """Return natural Hindi unit label for spoken TTS."""
    return "लीटर" if unit.strip().lower().startswith("l") else "किलो"


def resolve_weight_vs_containers(
    total_weight: float,
    catalogue_pack_size: float,
) -> tuple[int, float]:
    """Convert total spoken weight/volume into (container_quantity, pack_size).

    When total_weight is evenly divisible by catalogue_pack_size (e.g. 50 kg / 25 kg -> 2),
    returns (2, 25.0). Otherwise returns (1, total_weight) so total units stay exact.
    """
    if total_weight <= 0:
        return 1, float(catalogue_pack_size)
    total_dec = Decimal(str(total_weight))
    pack_dec = Decimal(str(catalogue_pack_size))
    if pack_dec > 0 and total_dec % pack_dec == 0:
        qty = int(total_dec // pack_dec)
        return max(1, qty), float(pack_dec)
    return 1, float(total_weight)


def build_rate_inquiry_replies(cat_items: list[dict[str, Any]]) -> tuple[str, str]:
    """Build non-destructive Hinglish and Devanagari Hindi replies for rate inquiries."""
    if not cat_items:
        catalogue = load_catalogue()
        parts = [
            f"{c['name']} ₹{_format_rate_str(c['default_rate'])}/{c['unit']}"
            for c in catalogue
            if c.get("default_rate") is not None
        ]
        parts_hi = [
            f"{c['name']} {_format_rate_str(c['default_rate'])} रुपये/{_unit_hi(c['unit'])}"
            for c in catalogue
            if c.get("default_rate") is not None
        ]
        return (
            f"Catalogue standard rates: {', '.join(parts)}. Kaunsa item bill mein add karoon?",
            f"कैटलॉग के स्टैंडर्ड रेट हैं: {', '.join(parts_hi)}। कौनसा आइटम बिल में जोड़ूं?",
        )

    if len(cat_items) == 1:
        item = cat_items[0]
        rate = item.get("default_rate")
        if rate is None:
            return (
                f"{item['name']} ka standard rate abhi set nahi hai.",
                f"{item['name']} का स्टैंडर्ड रेट अभी सेट नहीं है।",
            )
        rate_str = _format_rate_str(rate)
        pack_str = f"{float(item['pack_size']):g}"
        unit = str(item["unit"])
        container = str(item["container_type"])
        return (
            f"{item['name']} ka standard rate ₹{rate_str} per {unit} hai "
            f"({pack_str} {unit} {container}). Kya ise bill mein add karoon?",
            f"{item['name']} का स्टैंडर्ड रेट {rate_str} रुपये प्रति {_unit_hi(unit)} है "
            f"({pack_str} {_unit_hi(unit)} {container})। क्या इसे बिल में जोड़ूं?",
        )

    parts_en = []
    parts_hi = []
    for item in cat_items:
        rate = item.get("default_rate")
        if rate is None:
            continue
        rate_str = _format_rate_str(rate)
        pack_str = f"{float(item['pack_size']):g}"
        unit = str(item["unit"])
        container = str(item["container_type"])
        parts_en.append(
            f"{item['name']} ka standard rate ₹{rate_str} per {unit} hai ({pack_str} {unit} {container})"
        )
        parts_hi.append(
            f"{item['name']} का स्टैंडर्ड रेट {rate_str} रुपये प्रति {_unit_hi(unit)} है "
            f"({pack_str} {_unit_hi(unit)} {container})"
        )
    return (
        f"{' aur '.join(parts_en)}. Kaunsa add karoon?",
        f"{' और '.join(parts_hi)}। कौनसा जोड़ूं?",
    )


def build_item_removal_replies(
    removed_names: list[str],
    invoice: InvoiceDraft,
    not_found_names: list[str] | None = None,
) -> tuple[str, str]:
    """Build Hinglish and Devanagari Hindi replies confirming item removal."""
    if not removed_names:
        if not_found_names:
            joined = ", ".join(not_found_names)
            return (
                f"{joined} abhi bill mein nahi hai.",
                f"{joined} अभी बिल में नहीं है।",
            )
        return (
            "Bill mein hatane ke liye koi matching item nahi mila.",
            "बिल में हटाने के लिए कोई आइटम नहीं मिला।",
        )

    joined = ", ".join(removed_names)
    if not invoice.items:
        return (
            f"{joined} hata diya hai. Ab bill mein koi item nahi hai.",
            f"{joined} हटा दिया है। अब बिल में कोई आइटम नहीं है।",
        )

    amount_hi = _format_inr_hi(invoice.grand_total)
    return (
        f"{joined} hata diya hai. Naya grand total {invoice.grand_total:,.2f} rupaye hai.",
        f"{joined} हटा दिया है। नया कुल अमाउंट {amount_hi} है।",
    )


def _missing_rate_lookup() -> dict[str, dict[str, Any]]:
    return {item["name"]: item for item in load_catalogue()}


def build_spoken_reply_hi(
    invoice: InvoiceDraft,
    missing_names: list[str],
    ambiguities: list[dict[str, Any]],
    changed_fields: list[str],
    sticker_count: int = 0,
    is_edit: bool = False,
) -> str:
    """Create a natural Devanagari Hindi spoken confirmation or clarification prompt."""
    if ambiguities:
        first = ambiguities[0]
        candidates = first.get("candidates", [])
        if len(candidates) >= 2:
            return (
                f"क्या आपका मतलब {candidates[0]} या {candidates[1]} है? "
                f"अभी {candidates[0]} चुना गया है।"
            )

    if missing_names:
        cat_by_name = _missing_rate_lookup()
        if len(missing_names) == 1:
            name = missing_names[0]
            cat = cat_by_name.get(name)
            if cat and cat.get("default_rate") is not None:
                rate_str = _format_rate_str(cat["default_rate"])
                unit_hi = _unit_hi(str(cat["unit"]))
                return f"{name} का रेट क्या लगाना है? स्टैंडर्ड रेट {rate_str} रुपये प्रति {unit_hi} है।"
            return f"{name} का रेट क्या है? कृपया रेट बताएं।"
        parts_hi = []
        for name in missing_names:
            cat = cat_by_name.get(name)
            if cat and cat.get("default_rate") is not None:
                rate_str = _format_rate_str(cat["default_rate"])
                unit_hi = _unit_hi(str(cat["unit"]))
                parts_hi.append(f"{name} (स्टैंडर्ड रेट {rate_str} रुपये/{unit_hi})")
            else:
                parts_hi.append(name)
        return f"{', '.join(parts_hi)} का रेट क्या लगाना है? कृपया रेट बताएं।"

    if not invoice.items:
        return "कोई आइटम समझ नहीं आया। कृपया केमिकल और मात्रा दोबारा बोलें।"

    amount_hi = _format_inr_hi(invoice.grand_total)
    if is_edit and changed_fields:
        return f"अपडेट हो गया है। नया कुल अमाउंट {amount_hi} है।"

    party_name = invoice.party.name if invoice.party else "पार्टी"
    return (
        f"{party_name} का बिल तैयार है। कुल {amount_hi} और "
        f"{sticker_count} स्टिकर्स रेडी हैं। कन्फर्म करें या कुछ बदलना है?"
    )


def build_spoken_reply(
    invoice: InvoiceDraft,
    missing_names: list[str],
    ambiguities: list[dict[str, Any]],
    changed_fields: list[str],
    is_edit: bool = False,
) -> str:
    """Create a concise Hinglish spoken confirmation or clarification prompt."""
    if ambiguities:
        first = ambiguities[0]
        candidates = first.get("candidates", [])
        if len(candidates) >= 2:
            return (
                f"Did you mean {candidates[0]} or {candidates[1]}? "
                f"Abhi {candidates[0]} select kiya hai."
            )

    if missing_names:
        cat_by_name = _missing_rate_lookup()
        if len(missing_names) == 1:
            name = missing_names[0]
            cat = cat_by_name.get(name)
            if cat and cat.get("default_rate") is not None:
                rate_str = _format_rate_str(cat["default_rate"])
                unit = str(cat["unit"])
                return f"{name} ka rate kya lagana hai? Standard rate ₹{rate_str} per {unit} hai."
            return f"{name} ka rate kya hai? Kripya rate bataiye."
        parts = []
        for name in missing_names:
            cat = cat_by_name.get(name)
            if cat and cat.get("default_rate") is not None:
                rate_str = _format_rate_str(cat["default_rate"])
                parts.append(f"{name} (standard rate ₹{rate_str}/{cat['unit']})")
            else:
                parts.append(name)
        return f"{', '.join(parts)} ka rate kya lagana hai? Kripya rate bataiye."

    if not invoice.items:
        return "Koi item samajh nahi aaya. Kripya chemical aur quantity dubara boliye."

    if is_edit and changed_fields:
        return f"Updated. Naya grand total {invoice.grand_total:,.2f} rupaye hai."

    party_name = invoice.party.name if invoice.party else "Party"
    return (
        f"{party_name} ke liye {len(invoice.items)} items bill kiye, "
        f"grand total {invoice.grand_total:,.2f} rupaye hai."
    )


def finalize_voice_response(
    draft: InvoiceDraft,
    *,
    changed_fields: list[str] | None = None,
    ambiguities: list[dict[str, Any]] | None = None,
    engine_mode: Literal["gemini", "local_fallback"] = "local_fallback",
    spoken_reply: str | None = None,
    spoken_reply_hi: str | None = None,
    fallback_reason: str | None = None,
    transcript: str | None = None,
    is_edit: bool = False,
) -> VoiceResponse:
    """Deterministically calculate billing & stickers and build VoiceResponse."""
    recalculated = calculate_invoice(draft)
    stickers = generate_stickers(recalculated)

    missing_fields: list[str] = []
    if recalculated.items and recalculated.party is None:
        missing_fields.append("party")
    for idx, item in enumerate(recalculated.items):
        if item.rate is None or item.rate <= 0:
            missing_fields.append(f"items[{idx}].rate")

    missing_names = get_missing_rate_products(recalculated)
    resolved_ambiguities = ambiguities or []
    resolved_changed = changed_fields or []

    reply = spoken_reply or build_spoken_reply(
        recalculated,
        missing_names=missing_names,
        ambiguities=resolved_ambiguities,
        changed_fields=resolved_changed,
        is_edit=is_edit,
    )
    reply_hi = spoken_reply_hi or build_spoken_reply_hi(
        recalculated,
        missing_names=missing_names,
        ambiguities=resolved_ambiguities,
        changed_fields=resolved_changed,
        sticker_count=len(stickers),
        is_edit=is_edit,
    )

    return VoiceResponse(
        invoice=recalculated,
        stickers=stickers,
        spoken_reply=reply,
        spoken_reply_hi=reply_hi,
        changed_fields=resolved_changed,
        missing_fields=missing_fields,
        ambiguities=resolved_ambiguities,
        engine_mode=engine_mode,
        fallback_reason=fallback_reason,
        transcript=transcript,
    )


class BaseOrderParser(ABC):
    """Abstract Strategy interface for Hinglish voice-to-order parsers."""

    @abstractmethod
    def parse(
        self,
        transcript: str,
        current_draft: InvoiceDraft | None = None,
    ) -> VoiceResponse:
        """Parse a voice transcript into a deterministically computed VoiceResponse."""
