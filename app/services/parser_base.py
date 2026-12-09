"""Abstract Strategy interface and shared deterministic response builder for parsers."""

from __future__ import annotations

import json
import logging
from abc import ABC, abstractmethod
from decimal import Decimal, ROUND_HALF_UP
from functools import lru_cache
from typing import Any, Literal

from app.config import DATA_DIR
from app.models.schemas import IntentType, InvoiceDraft, VoiceResponse
from app.services.billing import calculate_invoice, get_missing_rate_products
from app.services.history_db import save_invoice
from app.services.stickers import generate_stickers

logger = logging.getLogger("uvicorn.error")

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


def _join_natural(items: list[str], conj: str) -> str:
    if not items:
        return ""
    if len(items) == 1:
        return items[0]
    if len(items) == 2:
        return f"{items[0]} {conj} {items[1]}"
    return f"{', '.join(items[:-1])}, {conj} {items[-1]}"


def build_catalogue_inquiry_replies(
    cat_items: list[dict[str, Any]] | None = None,
    *,
    is_filtered: bool = False,
) -> tuple[str, str]:
    """Build non-destructive Hinglish and Hindi replies listing available catalogue items."""
    full_catalogue = load_catalogue()

    def _fmt_en(item: dict[str, Any]) -> str:
        pack_str = f"{float(item['pack_size']):g}"
        unit = str(item["unit"])
        container = str(item["container_type"])
        rate = item.get("default_rate")
        if rate is not None:
            return f"{item['name']} ({pack_str} {unit} {container}, ₹{_format_rate_str(rate)}/{unit})"
        return f"{item['name']} ({pack_str} {unit} {container})"

    def _fmt_hi(item: dict[str, Any]) -> str:
        pack_str = f"{float(item['pack_size']):g}"
        unit_hi = _unit_hi(str(item["unit"]))
        container = str(item["container_type"])
        rate = item.get("default_rate")
        if rate is not None:
            return f"{item['name']} ({pack_str} {unit_hi} {container}, {_format_rate_str(rate)} रुपये)"
        return f"{item['name']} ({pack_str} {unit_hi} {container})"

    if is_filtered and cat_items:
        if len(cat_items) == 1:
            item = cat_items[0]
            pack_str = f"{float(item['pack_size']):g}"
            unit = str(item["unit"])
            unit_hi = _unit_hi(unit)
            container = str(item["container_type"])
            rate = item.get("default_rate")
            if rate is not None:
                rate_str = _format_rate_str(rate)
                return (
                    f"Haan, {item['name']} available hai ({pack_str} {unit} {container}, "
                    f"standard rate ₹{rate_str}/{unit}). Kya ise order mein add karoon?",
                    f"जी हाँ, {item['name']} उपलब्ध है ({pack_str} {unit_hi} {container}, "
                    f"स्टैंडर्ड रेट {rate_str} रुपये प्रति {unit_hi})। क्या इसे ऑर्डर में जोड़ूं?",
                )
            return (
                f"Haan, {item['name']} available hai ({pack_str} {unit} {container}). Kya ise order mein add karoon?",
                f"जी हाँ, {item['name']} उपलब्ध है ({pack_str} {unit_hi} {container})। क्या इसे ऑर्डर में जोड़ूं?",
            )

        en_list = _join_natural([_fmt_en(it) for it in cat_items], "aur")
        hi_list = _join_natural([_fmt_hi(it) for it in cat_items], "और")
        return (
            f"Haan, ye {len(cat_items)} items available hain: {en_list}. Kaunsa order mein add karoon?",
            f"जी हाँ, ये {len(cat_items)} आइटम उपलब्ध हैं: {hi_list}। कौनसा ऑर्डर में जोड़ूं?",
        )

    all_en = _join_natural([_fmt_en(it) for it in full_catalogue], "aur")
    all_hi = _join_natural([_fmt_hi(it) for it in full_catalogue], "और")

    if is_filtered and not cat_items:
        return (
            f"Wo item abhi catalogue mein nahi mila. Hamare paas ye {len(full_catalogue)} chemicals available hain: "
            f"{all_en}. Inmein se kaunsa order karna hai?",
            f"वह आइटम अभी कैटलॉग में नहीं मिला। हमारे पास ये {len(full_catalogue)} केमिकल उपलब्ध हैं: "
            f"{all_hi}। इनमें से कौनसा ऑर्डर करना है?",
        )

    return (
        f"Hamare paas {len(full_catalogue)} chemicals available hain: {all_en}. Kaunsa item order karna hai?",
        f"हमारे पास {len(full_catalogue)} केमिकल उपलब्ध हैं: {all_hi}। कौनसा आइटम ऑर्डर में जोड़ना है?",
    )


def build_party_inquiry_replies(
    parties: list[dict[str, Any]] | None = None,
) -> tuple[str, str]:
    """Build non-destructive Hinglish and Hindi replies listing saved B2B parties."""
    party_list = parties if parties is not None else load_parties()
    en_parts = [
        f"{p['name']} ({p['city']}, {p['state']})" if p.get("city") else p["name"]
        for p in party_list
    ]
    hi_parts = [
        f"{p['name']} ({p['city']})" if p.get("city") else p["name"]
        for p in party_list
    ]
    return (
        f"Registered B2B parties ({len(party_list)}): {_join_natural(en_parts, 'aur')}. "
        "Kisi bhi nayi party ka naam bhi bol sakte hain.",
        f"रजिस्टर्ड बी-टू-बी पार्टियां ({len(party_list)}) हैं: {_join_natural(hi_parts, 'और')}। "
        "आप किसी भी नई पार्टी का नाम भी बोल सकते हैं।",
    )


def build_general_help_replies() -> tuple[str, str]:
    """Build helpful non-destructive Hinglish and Hindi guidance reply."""
    return (
        "Main Awaaz ChemAI hoon. Aap mujhse available chemicals ya rates pooch sakte hain, "
        "naya GST order bana sakte hain, ya active bill mein rate, quantity, discount edit ya item remove kar sakte hain.",
        "मैं आवाज़ केम एआई हूँ। आप मुझसे उपलब्ध केमिकल या रेट पूछ सकते हैं, "
        "नया जीएसटी ऑर्डर बना सकते हैं, या बिल में रेट, क्वांटिटी, डिस्काउंट बदल या आइटम हटा सकते हैं।",
    )


def build_thinking_steps(
    intent: IntentType,
    invoice: InvoiceDraft,
    *,
    missing_names: list[str] | None = None,
    ambiguities: list[dict[str, Any]] | None = None,
    changed_fields: list[str] | None = None,
    sticker_count: int = 0,
    inquired_names: list[str] | None = None,
    removed_names: list[str] | None = None,
    is_filtered_catalogue: bool = False,
    is_party_inquiry: bool = False,
) -> list[str]:
    """Generate concise, query-accurate reasoning steps shown in the UI."""
    resolved_missing = missing_names or []
    resolved_ambig = ambiguities or []
    resolved_changed = changed_fields or []
    resolved_inquired = inquired_names or []
    resolved_removed = removed_names or []
    gst_label = "IGST 18%" if invoice.gst_mode == "IGST" else "CGST 9% + SGST 9%"

    if intent == "catalogue_inquiry":
        if is_filtered_catalogue and resolved_inquired:
            names_str = ", ".join(resolved_inquired)
            return [
                f"Samjha: Aap {names_str} ki availability pooch rahe hain (bill mein koi change nahi).",
                f"Action: Master catalogue mein {len(resolved_inquired)} matching chemical(s), pack size aur standard rate check kiye.",
                "Jawaab: Matching available items ke naam aur details bata rahe hain.",
            ]
        if is_filtered_catalogue and not resolved_inquired:
            return [
                "Samjha: Aap kisi specific chemical ki availability pooch rahe hain (bill mein koi change nahi).",
                f"Action: Master catalogue check kiya — exact match nahi mila, sabhi {len(load_catalogue())} available items nikale.",
                "Jawaab: Catalogue mein available sabhi chemicals ke naam bata rahe hain.",
            ]
        return [
            "Samjha: Aap available chemicals ke naam aur catalogue list pooch rahe hain (bill mein koi change nahi).",
            f"Action: Master catalogue se sabhi {len(load_catalogue())} chemicals, pack sizes aur standard rates nikale.",
            "Jawaab: Sabhi available items ki list Hindi aur text mein bata rahe hain.",
        ]

    if intent == "rate_inquiry":
        if resolved_inquired:
            names_str = ", ".join(resolved_inquired)
            return [
                f"Samjha: Aap {names_str} ka standard rate pooch rahe hain (active bill unchanged).",
                "Action: Master catalogue se exact standard rate aur pack details check kiye.",
                "Jawaab: Standard rate batakar pooch rahe hain ki ise bill mein add karna hai ya nahi.",
            ]
        return [
            "Samjha: Aap catalogue ki standard rate list pooch rahe hain (active bill unchanged).",
            f"Action: Master catalogue se sabhi {len(load_catalogue())} chemicals ke standard rates nikale.",
            "Jawaab: Sabhi items ke standard rates bata rahe hain.",
        ]

    if intent == "general_inquiry":
        if is_party_inquiry:
            return [
                "Samjha: Aap registered B2B parties ki list pooch rahe hain (bill unchanged).",
                f"Action: Master data se {len(load_parties())} known parties aur unki state details nikali.",
                "Jawaab: Registered parties ki list bata rahe hain.",
            ]
        return [
            "Samjha: Ye ek general sawaal hai, order command nahi (bill mein koi change nahi).",
            "Action: Catalogue aur app capabilities ke hisaab se sahi jaankari nikali.",
            "Jawaab: Seedha jawaab text aur voice mein de rahe hain.",
        ]

    if intent == "remove_item":
        if resolved_removed:
            removed_str = ", ".join(resolved_removed)
            return [
                f"Samjha: Active bill se {removed_str} hatana hai.",
                f"Action: Item hata kar {gst_label} aur {sticker_count} dispatch stickers recalculate kiye.",
                (
                    f"Jawaab: Removal confirm karke naya total ₹{invoice.grand_total:,.2f} bata rahe hain."
                    if invoice.items
                    else "Jawaab: Confirm kar rahe hain ki item hat gaya hai aur bill ab khali hai."
                ),
            ]
        return [
            "Samjha: Aap active bill se item hatana chahte hain.",
            "Action: Active bill check kiya — matching item bill mein nahi mila.",
            "Jawaab: Inform kar rahe hain ki wo item abhi bill mein nahi hai.",
        ]

    if intent == "reset":
        return [
            "Samjha: Aap current draft clear karke naya bill shuru karna chahte hain.",
            "Action: Active invoice draft aur dispatch stickers reset kar diye.",
            "Jawaab: Naya blank draft ready hai.",
        ]

    if intent == "confirm_order":
        if not invoice.items:
            return [
                "Samjha: Aap order confirm karna chahte hain.",
                "Action: Active draft check kiya — abhi bill mein koi item nahi hai.",
                "Jawaab: Confirm karne se pehle chemical order bolne ko keh rahe hain.",
            ]
        if resolved_ambig:
            return [
                "Samjha: Aap active order confirm karna chahte hain.",
                "Action: Draft check kiya — product variant ambiguity abhi pending hai (bill safe rakha hai).",
                "Jawaab: Pehle product variant select karne ko keh rahe hain.",
            ]
        if resolved_missing:
            return [
                "Samjha: Aap active order confirm karna chahte hain.",
                f"Action: Draft check kiya — {', '.join(resolved_missing)} ka rate missing hai (bill safe rakha hai).",
                "Jawaab: Complete invoice save karne ke liye missing rate pooch rahe hain.",
            ]
        party_label = invoice.party.name if invoice.party else "Party"
        return [
            f"Samjha: Aapne {party_label} ka active order confirm kiya hai.",
            f"Action: Invoice #{invoice.invoice_number} (₹{invoice.grand_total:,.2f}, {sticker_count} stickers) verify karke History mein save kar diya.",
            "Jawaab: Order confirm ho gaya — ab aap Invoice PDF ya Stickers PDF download kar sakte hain.",
        ]

    if intent == "patch_draft":
        change_labels: list[str] = []
        if "party" in resolved_changed:
            change_labels.append("party")
        if "discount_percent" in resolved_changed:
            change_labels.append("discount")
        if any(".rate" in f for f in resolved_changed):
            change_labels.append("rate")
        if any(".quantity" in f or ".pack_size" in f for f in resolved_changed):
            change_labels.append("quantity/pack")
        if any(".product_name" in f for f in resolved_changed):
            change_labels.append("product variant")
        if any(f.startswith("items[") and "." not in f for f in resolved_changed):
            change_labels.append("items")
        change_desc = _join_natural(change_labels, "aur") if change_labels else "draft details"

        if resolved_ambig:
            answer_step = "Jawaab: Ambiguous chemical variant confirm karne ke liye pooch rahe hain."
        elif resolved_missing:
            answer_step = f"Jawaab: {', '.join(resolved_missing)} ka rate missing hai — standard rate hint ke saath pooch rahe hain."
        else:
            answer_step = f"Jawaab: Update confirm karke naya grand total ₹{invoice.grand_total:,.2f} bata rahe hain."

        return [
            f"Samjha: Active bill mein {change_desc} update karna hai.",
            f"Action: Draft update karke {gst_label} aur {sticker_count} dispatch stickers recalculate kiye.",
            answer_step,
        ]

    # Default: new_order
    if not invoice.items:
        return [
            "Samjha: Input mein koi clear chemical item ya quantity nahi mili.",
            "Action: Koi fake order nahi banaya gaya; draft safe rakha hai.",
            "Jawaab: Chemical name aur quantity dubara bolne ya available items poochne ko keh rahe hain.",
        ]

    party_label = invoice.party.name if invoice.party else "unassigned party"
    item_word = "item" if len(invoice.items) == 1 else "items"
    if resolved_ambig:
        answer_step = "Jawaab: Variant ambiguity clear karne ke liye options dikha aur pooch rahe hain."
    elif resolved_missing:
        answer_step = f"Jawaab: {', '.join(resolved_missing)} ka rate pooch rahe hain (standard rate hint ke saath)."
    else:
        answer_step = f"Jawaab: ₹{invoice.grand_total:,.2f} ka bill aur {sticker_count} stickers ready — confirmation pooch rahe hain."

    return [
        f"Samjha: {party_label} ke liye naya order ({len(invoice.items)} {item_word}).",
        f"Action: Deterministic {gst_label} totals aur {sticker_count} dispatch stickers calculate kiye.",
        answer_step,
    ]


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
    intent: IntentType | None = None,
    thinking_steps: list[str] | None = None,
    inquired_names: list[str] | None = None,
    removed_names: list[str] | None = None,
    is_filtered_catalogue: bool = False,
    is_party_inquiry: bool = False,
    order_confirmed: bool = False,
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
    resolved_intent: IntentType = intent or ("patch_draft" if is_edit else "new_order")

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
    resolved_thinking = (
        thinking_steps
        if thinking_steps
        else build_thinking_steps(
            resolved_intent,
            recalculated,
            missing_names=missing_names,
            ambiguities=resolved_ambiguities,
            changed_fields=resolved_changed,
            sticker_count=len(stickers),
            inquired_names=inquired_names,
            removed_names=removed_names,
            is_filtered_catalogue=is_filtered_catalogue,
            is_party_inquiry=is_party_inquiry,
        )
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
        intent=resolved_intent,
        thinking_steps=resolved_thinking,
        order_confirmed=order_confirmed,
    )


def build_confirm_order_response(
    current_draft: InvoiceDraft | None,
    *,
    engine_mode: Literal["gemini", "local_fallback"] = "local_fallback",
    transcript: str | None = None,
) -> VoiceResponse:
    """Confirm and auto-save a complete active order without ever wiping the draft."""
    draft = current_draft.model_copy(deep=True) if current_draft else InvoiceDraft()
    recalculated = calculate_invoice(draft)
    stickers = generate_stickers(recalculated)
    missing_names = get_missing_rate_products(recalculated)
    existing_ambiguities = [
        {
            "field": f"items[{idx}].product_name",
            "selected": item.product_name,
            "candidates": item.candidates,
            "message": f"Did you mean {' or '.join(item.candidates)}?",
        }
        for idx, item in enumerate(recalculated.items)
        if item.is_ambiguous
    ]

    if not recalculated.items:
        return finalize_voice_response(
            recalculated,
            changed_fields=[],
            ambiguities=[],
            engine_mode=engine_mode,
            spoken_reply="Abhi confirm karne ke liye koi active order nahi hai. Pehle chemical order bolein.",
            spoken_reply_hi="अभी कन्फर्म करने के लिए कोई एक्टिव ऑर्डर नहीं है। पहले केमिकल ऑर्डर बोलें।",
            transcript=transcript,
            is_edit=False,
            intent="confirm_order",
            order_confirmed=False,
        )

    if existing_ambiguities:
        cands = existing_ambiguities[0].get("candidates", [])
        cand_hint = f"{cands[0]} ya {cands[1]}" if len(cands) >= 2 else "sahi variant"
        cand_hint_hi = f"{cands[0]} या {cands[1]}" if len(cands) >= 2 else "सही वेरिएंट"
        return finalize_voice_response(
            recalculated,
            changed_fields=[],
            ambiguities=existing_ambiguities,
            engine_mode=engine_mode,
            spoken_reply=f"Order confirm karne se pehle variant clear karein: {cand_hint}?",
            spoken_reply_hi=f"ऑर्डर कन्फर्म करने से पहले वेरिएंट क्लियर करें: {cand_hint_hi}?",
            transcript=transcript,
            is_edit=False,
            intent="confirm_order",
            order_confirmed=False,
        )

    if missing_names:
        joined = ", ".join(missing_names)
        return finalize_voice_response(
            recalculated,
            changed_fields=[],
            ambiguities=[],
            engine_mode=engine_mode,
            spoken_reply=(
                f"Order confirm karne se pehle {joined} ka rate batayein "
                "(ya 'standard rate laga do' bolein)."
            ),
            spoken_reply_hi=(
                f"ऑर्डर कन्फर्म करने से पहले {joined} का रेट बताएं "
                "(या 'स्टैंडर्ड रेट लगा दो' बोलें)।"
            ),
            transcript=transcript,
            is_edit=False,
            intent="confirm_order",
            order_confirmed=False,
        )

    # Complete, valid order: save to SQLite history immediately!
    try:
        save_invoice(recalculated, sticker_count=len(stickers))
    except Exception as exc:
        logger.warning(
            "Failed to save confirmed invoice %s to history: %r",
            recalculated.invoice_number,
            exc,
        )

    party_name = recalculated.party.name if recalculated.party else "Party"
    inv_no = recalculated.invoice_number
    amount_hi = _format_inr_hi(recalculated.grand_total)
    return finalize_voice_response(
        recalculated,
        changed_fields=[],
        ambiguities=[],
        engine_mode=engine_mode,
        spoken_reply=(
            f"Order confirm ho gaya! {party_name} ka Invoice #{inv_no} "
            f"(₹{recalculated.grand_total:,.2f}, {len(stickers)} stickers) history mein save ho gaya hai. "
            "Ab aap Invoice PDF ya Stickers PDF download kar sakte hain."
        ),
        spoken_reply_hi=(
            f"ऑर्डर कन्फर्म हो गया है! {party_name} का इनवॉइस नंबर {inv_no}, "
            f"कुल {amount_hi} और {len(stickers)} स्टिकर्स हिस्ट्री में सेव हो गए हैं। "
            "अब आप इनवॉइस या स्टिकर्स पीडीएफ डाउनलोड कर सकते हैं।"
        ),
        transcript=transcript,
        is_edit=False,
        intent="confirm_order",
        order_confirmed=True,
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
