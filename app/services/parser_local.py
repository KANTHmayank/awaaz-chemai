"""Zero-key deterministic Hinglish order parser using Regex, Hindi numbers & RapidFuzz."""

from __future__ import annotations

import re
from typing import Any

from rapidfuzz import fuzz, process

from app.models.schemas import InvoiceDraft, OrderItem, Party, VoiceResponse
from app.services.parser_base import (
    BaseOrderParser,
    build_catalogue_inquiry_replies,
    build_confirm_order_response,
    build_general_help_replies,
    build_item_removal_replies,
    build_party_inquiry_replies,
    build_rate_inquiry_replies,
    finalize_voice_response,
    load_catalogue,
    load_parties,
    resolve_weight_vs_containers,
)
from app.services.billing import calculate_invoice

_HINDI_UNITS: dict[str, int] = {
    "shunya": 0,
    "zero": 0,
    "ek": 1,
    "ik": 1,
    "do": 2,
    "teen": 3,
    "tin": 3,
    "char": 4,
    "chaar": 4,
    "paanch": 5,
    "panch": 5,
    "chhe": 6,
    "che": 6,
    "chhah": 6,
    "chha": 6,
    "saat": 7,
    "sat": 7,
    "aath": 8,
    "ath": 8,
    "nau": 9,
    "das": 10,
    "dass": 10,
    "gyarah": 11,
    "barah": 12,
    "terah": 13,
    "chaudah": 14,
    "chaudh": 14,
    "pandrah": 15,
    "solah": 16,
    "satrah": 17,
    "atharah": 18,
    "athrah": 18,
    "attharah": 18,
    "unnis": 19,
    "unees": 19,
    "bees": 20,
    "bis": 20,
    "ikhis": 21,
    "ikkis": 21,
    "bais": 22,
    "teis": 23,
    "chaubis": 24,
    "pachis": 25,
    "pachees": 25,
    "pachhis": 25,
    "chhabis": 26,
    "satais": 27,
    "athais": 28,
    "untis": 29,
    "tees": 30,
    "ikattis": 31,
    "battis": 32,
    "paintis": 35,
    "chalis": 40,
    "paitalis": 45,
    "pachas": 50,
    "pachpan": 55,
    "saath": 60,
    "painsath": 65,
    "sattar": 70,
    "pachhattar": 75,
    "assi": 80,
    "pachasi": 85,
    "nabbe": 90,
    "pichanve": 95,
}

_MULTIPLIERS: dict[str, int] = {
    "sau": 100,
    "so": 100,
    "hazaar": 1000,
    "hazar": 1000,
}

_VERB_BEFORE_DO = {
    "kar",
    "karo",
    "bhej",
    "likh",
    "daal",
    "dal",
    "laga",
    "hata",
    "nikal",
    "badal",
    "de",
    "bana",
    "bata",
    "dikha",
    "suna",
    "sunao",
    "confirm",
    "final",
    "save",
    "lock",
    "check",
    "print",
    "export",
    "update",
    "change",
    "set",
    "remove",
    "delete",
    "cancel",
    "drop",
}

_CONTAINER_MAP: dict[str, str] = {
    "dabba": "Box",
    "dabbe": "Box",
    "dabbon": "Box",
    "dibba": "Box",
    "dibbe": "Box",
    "box": "Box",
    "boxes": "Box",
    "drum": "Drum",
    "drums": "Drum",
    "drumm": "Drum",
    "bag": "Bag",
    "bags": "Bag",
    "bora": "Bag",
    "bori": "Bag",
    "boriyan": "Bag",
    "can": "Carboy",
    "cans": "Carboy",
    "carboy": "Carboy",
    "carboys": "Carboy",
    "jerrycan": "Carboy",
    "jar": "Carboy",
}

_RESET_CUES = (
    "naya order",
    "new order",
    "fresh order",
    "clear order",
    "reset order",
    "naya bill",
    "new bill",
)

_EDIT_CUES = ("kar do", "kardo", "update", "change", "set", "badal", "edit", "laga do", "lagado")
_ADD_CUES = ("add", "bhi", "aur ek", "jod", "extra")
_REMOVE_CUES = (
    "hata do",
    "hatado",
    "hatao",
    "hata de",
    "remove",
    "delete",
    "nikal do",
    "nikaldo",
    "nikalo",
    "nahi chahiye",
    "nhi chahiye",
    "mat bhejo",
    "cancel karo",
    "cancel kar do",
    "drop",
    "हटा दो",
    "निकाल दो",
    "नहीं चाहिए",
)
_RATE_INQUIRY_CUES = (
    "kya hai",
    "kitne",
    "kitna",
    "batao",
    "bataiye",
    "bata do",
    "bata de",
    "rate kya",
    "price kya",
    "bhav kya",
    "what is",
    "how much",
    "rate list",
    "क्या है",
    "कितने",
    "कितना",
    "बताओ",
)
_STANDARD_RATE_CUES = (
    "standard rate",
    "default rate",
    "normal rate",
    "catalogue rate",
    "catalog rate",
    "std rate",
)
_RATE_WORD_CUES = (
    "rate",
    "price",
    "bhav",
    "daam",
    "dam",
    "kitne ka",
    "kitna ka",
    "cost",
    "रेट",
    "दाम",
    "भाव",
)
_CATALOGUE_STRONG_CUES = (
    "catalogue",
    "catalog",
    "कैटलॉग",
    "inventory",
    "stock mein",
    "in stock",
    "available items",
    "available item",
    "available chemicals",
    "available chemical",
    "available products",
    "available product",
    "items available",
    "item available",
    "chemicals available",
    "chemical available",
    "products available",
    "product available",
    "product list",
    "products list",
    "item list",
    "items list",
    "chemical list",
    "chemicals list",
    "list of items",
    "list of chemicals",
    "list of products",
    "kaun kaun se",
    "kaun-kaun se",
    "kon kon se",
    "kon-kon se",
    "kaun kaun",
    "kaun-kaun",
    "kon kon",
    "kon-kon",
    "kaun se items",
    "kaunse items",
    "kaun se item",
    "kaunse item",
    "kaun se chemical",
    "kaunse chemical",
    "kaun se product",
    "kaunse product",
    "kaun se variant",
    "kaunse variant",
    "kya kya item",
    "kya kya chemical",
    "kya kya product",
    "kya-kya item",
    "kya-kya chemical",
    "kya-kya product",
    "kya kya available",
    "kya-kya available",
    "kya kya hai",
    "kya-kya hai",
    "kya milta",
    "kya bechte",
    "कौन-कौन से",
    "कौन कौन से",
    "कौन-कौन",
    "कौन कौन",
    "कौन से आइटम",
    "कौन से केमिकल",
    "कौन से प्रोडक्ट",
    "क्या-क्या",
    "क्या क्या",
    "उपलब्ध हैं",
    "उपलब्ध है",
    "आइटम उपलब्ध",
    "आइटम्स उपलब्ध",
    "केमिकल उपलब्ध",
)
_CATALOGUE_AVAIL_WORDS = (
    "available",
    "uplabdh",
    "उपलब्ध",
    "stock",
    "milta",
    "मिलता",
)
_CATALOGUE_SUBJECT_WORDS = (
    "item",
    "items",
    "chemical",
    "chemicals",
    "product",
    "products",
    "variant",
    "variants",
    "maal",
    "samaan",
    "saman",
    "naam",
    "name",
    "names",
    "आइटम",
    "आइटम्स",
    "केमिकल",
    "प्रोडक्ट",
    "नाम",
    "लिस्ट",
    "list",
)
_CATALOGUE_QUESTION_WORDS = (
    "kaun",
    "kon",
    "kya",
    "which",
    "what",
    "do you have",
    "batao",
    "bataiye",
    "bata do",
    "bata de",
    "dikhao",
    "dikha do",
    "list",
    "show",
    "tell",
    "कौन",
    "क्या",
    "बताओ",
    "दिखाओ",
    "?",
)
_EXAMPLE_CUES = (
    "jaise",
    "like",
    "example",
    "for example",
    "e.g.",
    "wagera",
    "wagerah",
    "vagerah",
    "etc",
    "ho gaya",
    "hogaya",
    "जैसे",
    "वगैरह",
    "आदि",
)
_ALL_CATALOGUE_CUES = (
    "sabhi",
    "saare",
    "sare",
    "poore",
    "poora",
    "full list",
    "complete list",
    "all items",
    "all chemicals",
    "all products",
    "mere paas",
    "hamare paas",
    "aapke paas",
    "tumhare paas",
    "हमारे पास",
    "मेरे पास",
    "आपके पास",
    "सभी",
    "सारे",
)
_PARTY_INQUIRY_SUBJECTS = (
    "party",
    "parties",
    "customer",
    "customers",
    "client",
    "clients",
    "buyer",
    "buyers",
    "पार्टी",
    "पार्टियां",
    "ग्राहक",
)
_GENERAL_HELP_CUES = (
    "hello",
    "namaste",
    "namaskar",
    "नमस्ते",
    "help",
    "madad",
    "मदद",
    "kya kar sakte",
    "kya kar sakta",
    "kaise use",
    "kaise kaam",
    "what can you do",
    "how do i use",
    "how does this work",
    "क्या कर सकते",
    "कैसे इस्तेमाल",
)
_CONFIRM_STRONG_CUES = (
    "confirm",
    "कन्फर्म",
    "कंफर्म",
    "कनफर्म",
    "finalize",
    "finalise",
    "final kar",
    "order final",
    "bill final",
    "फाइनल",
    "pakka kar",
    "pakka hai",
    "पक्का",
    "lock kar",
    "save kar",
    "save bill",
    "save invoice",
    "bill save",
    "invoice save",
    "सेव कर",
    "सेव करो",
    "place order",
    "order place",
    "done kar",
)
_CONFIRM_AFFIRMATIVE_EXACT = {
    "haan",
    "ha",
    "han",
    "haan ji",
    "han ji",
    "ha ji",
    "hanji",
    "yes",
    "yep",
    "yeah",
    "ok",
    "okay",
    "okey",
    "theek hai",
    "thik hai",
    "sahi hai",
    "bilkul",
    "bilkul sahi",
    "bilkul theek",
    "bilkul thik",
    "done",
    "done hai",
    "chalo done",
    "proceed",
    "all good",
    "looks good",
    "perfect",
    "haan theek hai",
    "haan thik hai",
    "haan sahi hai",
    "ha theek hai",
    "ha thik hai",
    "ha sahi hai",
    "yes ok",
    "ok done",
    "हाँ",
    "हां",
    "जी हाँ",
    "जी हां",
    "ठीक है",
    "सही है",
    "बिल्कुल",
    "हो गया",
}
_CONFIRM_BLOCKING_CUES = (
    "nahi",
    "nhi",
    "mat ",
    "cancel",
    "no ",
    "not ",
    "badal",
    "change",
    "edit",
    "hata",
    "remove",
    "delete",
    "nikal",
    "drop",
    "naya order",
    "new order",
    "fresh order",
    "reset",
    "clear",
    "standard rate",
    "default rate",
    "normal rate",
    "discount",
    "available",
    "uplabdh",
    "kaun-kaun",
    "kaun kaun",
    "kya hai",
    "kitne",
    "kitna",
    "नहीं",
    "मत ",
    "कैंसल",
    "बदल",
    "हटा",
)


def _eval_number_tokens(tokens: list[str]) -> int:
    """Evaluate a sequence of Hindi number words (e.g. ['do', 'so', 'das'] -> 210)."""
    total = 0
    current = 0
    for tok in tokens:
        if tok in _HINDI_UNITS:
            current += _HINDI_UNITS[tok]
        elif tok in _MULTIPLIERS:
            mult = _MULTIPLIERS[tok]
            current = (current if current > 0 else 1) * mult
            if mult >= 1000:
                total += current
                current = 0
    return total + current


def normalize_hindi_numbers(text: str) -> str:
    """Convert spoken Hindi number words into numeric digits while preserving verbs."""
    tokens = re.findall(r"[A-Za-z0-9]+|[^A-Za-z0-9]+", text)
    word_positions = [i for i, t in enumerate(tokens) if re.fullmatch(r"[A-Za-z0-9]+", t)]

    def prev_word(pos_idx: int) -> str:
        return tokens[word_positions[pos_idx - 1]].lower() if pos_idx > 0 else ""

    def next_word(pos_idx: int) -> str:
        return (
            tokens[word_positions[pos_idx + 1]].lower()
            if pos_idx + 1 < len(word_positions)
            else ""
        )

    def is_number_word(pos_idx: int) -> bool:
        w = tokens[word_positions[pos_idx]].lower()
        if w == "do" and prev_word(pos_idx) in _VERB_BEFORE_DO:
            return False
        if w in _HINDI_UNITS:
            return True
        if w in _MULTIPLIERS:
            # Avoid turning English conversational "so" into 100 unless paired with a number.
            if w == "so":
                pw = prev_word(pos_idx)
                nw = next_word(pos_idx)
                return pw in _HINDI_UNITS or nw in _HINDI_UNITS or pw.isdigit() or nw.isdigit()
            return True
        return False

    out = list(tokens)
    idx = 0
    while idx < len(word_positions):
        if is_number_word(idx):
            run_indices = [idx]
            j = idx + 1
            while j < len(word_positions):
                # Ensure only whitespace separates tokens in a compound Hindi number.
                start_tok = word_positions[j - 1]
                end_tok = word_positions[j]
                between = "".join(tokens[start_tok + 1 : end_tok])
                if between.strip() != "":
                    break
                if not is_number_word(j):
                    break
                run_indices.append(j)
                j += 1

            words = [tokens[word_positions[k]].lower() for k in run_indices]
            number_val = _eval_number_tokens(words)
            first_tok = word_positions[run_indices[0]]
            last_tok = word_positions[run_indices[-1]]
            out[first_tok] = str(number_val)
            for k in range(first_tok + 1, last_tok + 1):
                out[k] = ""
            idx = j
        else:
            idx += 1

    return "".join(out)


def _match_party(segment: str, parties: list[dict[str, Any]]) -> tuple[Party | None, float]:
    """Fuzzy match a transcript segment against known parties."""
    cleaned = segment.strip()
    if not cleaned:
        return None, 0.0

    best_party: dict[str, Any] | None = None
    best_score = 0.0
    low = cleaned.lower()
    for p in parties:
        score = max(
            fuzz.token_set_ratio(low, p["name"].lower()),
            fuzz.partial_ratio(p["name"].lower(), low),
        )
        if score > best_score:
            best_score = float(score)
            best_party = p

    if best_party is not None and best_score >= 72.0:
        return Party(**best_party), best_score
    return None, best_score


_HINDION_NAME_RE = re.compile(r"\bhind[iey]*o?n\b|\bhindi\s+on\b|\bindian\b")


def _extract_hindion_code_candidates(low: str) -> list[str]:
    """Extract numeric product-code candidates near Hindion, excluding rate and pack sizes."""
    direct = re.findall(
        r"(?:hind[iey]*o?n|hindi\s+on|indian)[-\s]*(\d{3,5})\b",
        low,
    )
    if direct:
        return direct

    stripped = re.sub(
        r"(?:rate|@|rs\.?|rupees|rupaye|price|bhav)\s*(?:of|is|ka|ke|:)?\s*\d+(?:\.\d+)?",
        " ",
        low,
    )
    stripped = re.sub(
        r"\b\d+(?:\.\d+)?\s*(?:kg|kilo|kilogram|l|ltr|litre|liter|litres|liters|rs|rupees|rupaye|per)\b",
        " ",
        stripped,
    )
    return re.findall(r"\b(\d{3,5})\b", stripped)


def _match_hindion_variant(
    low: str,
    catalogue: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, bool, list[str]]:
    """Match Hindion with exact or fuzzy/edit-distance numeric code resolution."""
    by_name = {c["name"]: c for c in catalogue}

    has_7002 = bool(re.search(r"\b7002\b", low))
    has_7020 = bool(re.search(r"\b7020\b", low))
    if has_7002 and not has_7020:
        return by_name["Hindion-7002"], False, []
    if has_7020 and not has_7002:
        return by_name["Hindion-7020"], False, []
    if has_7002 and has_7020:
        return by_name["Hindion-7002"], True, ["Hindion-7002", "Hindion-7020"]

    tokens = re.findall(r"[a-z]+", low)
    has_hindion_word = bool(_HINDION_NAME_RE.search(low)) or any(
        tok.startswith("h") and fuzz.ratio(tok, "hindion") >= 75.0
        for tok in tokens
    )
    indian_code_match = re.search(r"\bindian[-\s]*(\d{3,5})\b", low)

    if not has_hindion_word and not indian_code_match:
        return None, False, []

    code_candidates = _extract_hindion_code_candidates(low)
    for code in code_candidates:
        s_7002 = float(fuzz.ratio(code, "7002"))
        s_7020 = float(fuzz.ratio(code, "7020"))
        best_score = max(s_7002, s_7020)
        diff = abs(s_7002 - s_7020)
        if best_score >= 70.0 and diff >= 15.0:
            winner = "Hindion-7002" if s_7002 > s_7020 else "Hindion-7020"
            return by_name[winner], False, []
        if best_score >= 65.0:
            return by_name["Hindion-7002"], True, ["Hindion-7002", "Hindion-7020"]

    if has_hindion_word:
        return by_name["Hindion-7002"], True, ["Hindion-7002", "Hindion-7020"]
    return None, False, []


def _match_chemical(
    clause: str,
    catalogue: list[dict[str, Any]],
) -> tuple[dict[str, Any] | None, bool, list[str]]:
    """Match a chemical clause against catalogue items and detect Hindion ambiguity."""
    low = clause.lower()

    hindion_match = _match_hindion_variant(low, catalogue)
    if hindion_match[0] is not None:
        return hindion_match

    # Strip numbers, container words, pricing/intent filler words before fuzzy chemical matching.
    stripped = re.sub(
        r"\b(rate|price|bhav|qty|quantity|kg|kgs|kilo|kilos|kilogram|kilograms|l|ltr|litre|liter|litres|liters|"
        r"dabba|dabbe|dabbon|box|boxes|drum|drums|bag|bags|bora|bori|can|cans|carboy|carboys|"
        r"ka|ki|ke|pe|par|kar|karo|do|de|rs|rupees|rupaye|per|bhi|add|please|kripya|"
        r"standard|default|normal|catalogue|catalog|std|laga|lagao|"
        r"hata|hatao|remove|delete|nikal|nikalo|cancel|drop|nahi|nhi|chahiye|mat|bhejo|"
        r"kya|hai|hain|kitne|kitna|batao|bataiye|what|is|are|how|much|list|available|uplabdh|stock|"
        r"item|items|chemical|chemicals|product|products|variant|variants|naam|name|names|"
        r"kaun|kon|se|mere|hamare|aapke|paas|mujhe|jaise|ho|gaya|dikhao|dikha|show|tell|all|sab|sabhi|saare)\b",
        " ",
        low,
    )
    stripped = re.sub(r"\b\d+(?:\.\d+)?\b", " ", stripped)
    stripped = re.sub(r"\s+", " ", stripped).strip()
    target = stripped
    if not target:
        return None, False, []

    target_words = target.split()
    ngrams = set(target_words)
    for n in (2, 3):
        for i in range(len(target_words) - n + 1):
            ngrams.add(" ".join(target_words[i : i + n]))

    scores: list[tuple[float, dict[str, Any]]] = []
    for item in catalogue:
        candidates = [item["name"].lower(), *[a.lower() for a in item.get("aliases", [])]]
        best_for_item = 0.0
        for cand in candidates:
            if len(cand) >= 4 and re.search(rf"\b{re.escape(cand)}\b", target):
                best_for_item = 100.0
                break
            score_full = max(
                fuzz.ratio(target, cand),
                fuzz.token_sort_ratio(target, cand),
            )
            score_ngram = max(
                (fuzz.ratio(ng, cand) for ng in ngrams if len(ng) >= 4),
                default=0.0,
            )
            best_for_item = max(best_for_item, float(score_full), float(score_ngram))
        scores.append((best_for_item, item))

    scores.sort(key=lambda pair: pair[0], reverse=True)
    top_score, top_item = scores[0]
    if top_score < 72.0:
        return None, False, []

    # General fuzzy ambiguity if top two products are nearly tied.
    if len(scores) > 1 and scores[1][0] >= 75.0 and (top_score - scores[1][0]) <= 5.0:
        return top_item, True, [top_item["name"], scores[1][1]["name"]]

    return top_item, False, []


def _extract_item_fields_with_meta(
    clause: str,
    cat_item: dict[str, Any],
    is_ambiguous: bool,
    candidates: list[str],
    *,
    force_standard_rate: bool = False,
) -> tuple[OrderItem, dict[str, bool]]:
    """Extract quantity, container, pack_size, rate, and extraction metadata from a clause."""
    low = clause.lower()
    # Mask numeric product codes (7002 / 7020 / near-miss Hindion codes) so they are never treated as qty or rate.
    masked = re.sub(r"(?:hind[iey]*o?n|hindi\s+on|indian)[-\s]*\d{3,5}\b", "hindion", low)
    masked = re.sub(r"\b(7002|7020)\b", " ", masked)

    # 1. Extract rate first and remove from masked string.
    rate: float | None = None
    rate_pattern = re.compile(
        r"(?:(?:rate|@|rs\.?|rupees|rupaye|price|bhav)\s*(?:of|is|ka|ke|:)?\s*(\d+(?:\.\d+)?))"
        r"|(?:(\d+(?:\.\d+)?)\s*(?:rs|rupees|rupaye|per\s*kg|per\s*l|/kg|/l)\b)"
    )
    rate_match = rate_pattern.search(masked)
    if rate_match:
        rate_str = rate_match.group(1) or rate_match.group(2)
        rate = float(rate_str)
        masked = masked[: rate_match.start()] + " " + masked[rate_match.end() :]
    elif (force_standard_rate or any(cue in low for cue in _STANDARD_RATE_CUES)) and cat_item.get("default_rate") is not None:
        rate = float(cat_item["default_rate"])

    # 2. Extract weight/pack size (e.g. 25kg, 50 kg, 100 kilo, 50 litre) and remove from masked string.
    pack_size = float(cat_item["pack_size"])
    unit = str(cat_item["unit"])
    pack_pattern = re.compile(
        r"\b(\d+(?:\.\d+)?)\s*(kgs?|kilos?|kilograms?|l|ltr|litre|liter|litres|liters)\b"
    )
    pack_match = pack_pattern.search(masked)
    extracted_weight: float | None = None
    if pack_match:
        extracted_weight = float(pack_match.group(1))
        raw_unit = pack_match.group(2)
        unit = "kg" if raw_unit.startswith("k") else "L"
        masked = masked[: pack_match.start()] + " " + masked[pack_match.end() :]

    # 3. Mask standalone near-miss Hindion codes (after rate & pack extraction) before quantity lookup.
    if cat_item["name"].startswith("Hindion"):
        masked = re.sub(
            r"\b(\d{3,5})\b",
            lambda m: (
                " "
                if max(fuzz.ratio(m.group(1), "7002"), fuzz.ratio(m.group(1), "7020")) >= 65.0
                else m.group(1)
            ),
            masked,
        )

    # 4. Extract container + quantity (e.g. "4 dabbe", "2 drum").
    container_type = str(cat_item["container_type"])
    quantity = 1
    has_explicit_qty = False
    container_words = "|".join(sorted(_CONTAINER_MAP.keys(), key=len, reverse=True))
    qty_container_match = re.search(
        rf"\b(\d+)\s*({container_words})\b",
        masked,
    )
    if qty_container_match:
        quantity = int(qty_container_match.group(1))
        container_type = _CONTAINER_MAP[qty_container_match.group(2)]
        has_explicit_qty = True
    else:
        container_only_match = re.search(rf"\b({container_words})\b", masked)
        if container_only_match:
            container_type = _CONTAINER_MAP[container_only_match.group(1)]
        num_match = re.search(r"\b(\d+)\b", masked)
        if num_match:
            quantity = int(num_match.group(1))
            has_explicit_qty = True

    # 5. Distinguish total weight/volume vs container count + pack size.
    weight_only = False
    if extracted_weight is not None:
        if has_explicit_qty:
            # User explicitly specified both container/count and pack size (e.g. "4 dabbe 25 kg").
            pack_size = extracted_weight
        else:
            # User specified ONLY total weight/volume (e.g. "Hindion-7002 50 kg", "Antiscalant 100 kilo").
            weight_only = True
            quantity, pack_size = resolve_weight_vs_containers(
                extracted_weight,
                float(cat_item["pack_size"]),
            )

    item = OrderItem(
        product_id=cat_item["id"],
        product_name=cat_item["name"],
        hsn_code=cat_item["hsn_code"],
        quantity=quantity,
        container_type=container_type,
        pack_size=pack_size,
        unit=unit,
        rate=rate,
        gst_rate=float(cat_item["gst_rate"]),
        is_ambiguous=is_ambiguous,
        candidates=candidates,
    )
    return item, {
        "has_explicit_qty": has_explicit_qty,
        "has_weight": extracted_weight is not None,
        "weight_only": weight_only,
    }


def _extract_item_fields(
    clause: str,
    cat_item: dict[str, Any],
    is_ambiguous: bool,
    candidates: list[str],
) -> OrderItem:
    """Extract quantity, container, pack_size, and rate from a single clause."""
    item, _ = _extract_item_fields_with_meta(clause, cat_item, is_ambiguous, candidates)
    return item


def _has_explicit_order_transaction_markers(low_norm: str) -> bool:
    """Return True when text contains concrete order/edit/remove/discount quantities or actions."""
    container_words_re = "|".join(_CONTAINER_MAP.keys())
    return (
        any(cue in low_norm for cue in _RESET_CUES)
        or any(cue in low_norm for cue in _REMOVE_CUES)
        or any(cue in low_norm for cue in _EDIT_CUES)
        or bool(
            re.search(
                r"(?:discount\s*(?:of|is|ko)?\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:%|percent|pct|pratishat)\s*discount)",
                low_norm,
            )
        )
        or bool(
            re.search(
                r"\b\d+(?:\.\d+)?\s*(?:kgs?|kilos?|kilograms?|l|ltr|litre|liter|litres|liters)\b",
                low_norm,
            )
        )
        or bool(re.search(rf"\b\d+\s*({container_words_re})\b", low_norm))
        or bool(
            re.search(
                r"(?:rate|@|rs\.?|rupees|rupaye|price|bhav)\s*(?:of|is|ka|ke|:)?\s*\d+",
                low_norm,
            )
        )
        or bool(
            re.search(
                r"\b\d+(?:\.\d+)?\s*(?:rs|rupees|rupaye|per\s*kg|per\s*l|/kg|/l)\b",
                low_norm,
            )
        )
    )


def detect_party_inquiry(text: str) -> bool:
    """Detect non-destructive questions asking for the list of saved B2B parties."""
    low = text.strip().lower()
    if not low or _has_explicit_order_transaction_markers(low):
        return False
    has_party_subject = any(w in low for w in _PARTY_INQUIRY_SUBJECTS)
    has_question = any(q in low for q in _CATALOGUE_QUESTION_WORDS) or any(
        w in low for w in ("kaun", "kon", "list", "available", "registered", "saved", "sabhi", "all")
    )
    return has_party_subject and has_question


def detect_general_help(text: str) -> bool:
    """Detect greetings or general capability/help questions."""
    low = text.strip().lower()
    if not low or _has_explicit_order_transaction_markers(low):
        return False
    if re.fullmatch(r"(hi|hey|hello|namaste|namaskar|नमस्ते|help|madad)[!.?\s]*", low):
        return True
    return any(cue in low for cue in _GENERAL_HELP_CUES)


def detect_confirm_order(
    text: str,
    catalogue: list[dict[str, Any]],
    *,
    has_active_draft: bool = False,
) -> bool:
    """Detect voice/text order confirmation commands (e.g. 'haan confirm karna hai order')."""
    low = normalize_hindi_numbers(text.strip()).lower()
    if not low:
        return False

    if any(cue in low for cue in _CONFIRM_BLOCKING_CUES):
        return False

    # Reject if concrete order quantities, weights, or rates are present.
    container_words_re = "|".join(_CONTAINER_MAP.keys())
    if (
        re.search(
            r"\b\d+(?:\.\d+)?\s*(?:kgs?|kilos?|kilograms?|l|ltr|litre|liter|litres|liters)\b",
            low,
        )
        or re.search(rf"\b\d+\s*({container_words_re})\b", low)
        or re.search(
            r"(?:rate|@|rs\.?|rupees|rupaye|price|bhav)\s*(?:of|is|ka|ke|:)?\s*\d+",
            low,
        )
        or re.search(r"\b\d+(?:\.\d+)?\s*(?:rs|rupees|rupaye|per\s*kg|per\s*l|/kg|/l)\b", low)
    ):
        return False

    # If a specific chemical is named (e.g. "Hindion-7020 kar do"), treat as edit/clarification, not confirm.
    chem, _, _ = _match_chemical(low, catalogue)
    if chem is not None:
        return False

    if any(cue in low for cue in _CONFIRM_STRONG_CUES):
        return True

    if has_active_draft:
        cleaned = re.sub(r"[,.!?।]+", " ", low)
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned in _CONFIRM_AFFIRMATIVE_EXACT:
            return True

    return False


def detect_catalogue_inquiry(
    text: str,
    catalogue: list[dict[str, Any]],
) -> tuple[bool, bool, list[dict[str, Any]]]:
    """Detect questions asking which chemicals/items are available in the catalogue.

    Returns (is_catalogue_inquiry, is_filtered, matched_items).
    """
    low = normalize_hindi_numbers(text.strip()).lower()
    if not low:
        return False, False, []
    if _has_explicit_order_transaction_markers(low):
        return False, False, []
    if detect_party_inquiry(low):
        return False, False, []

    # Keep explicit price/rate questions routed to rate_inquiry unless asking for available items/catalogue.
    has_rate_word = any(w in low for w in _RATE_WORD_CUES)
    has_avail_or_items = any(
        w in low
        for w in (
            "available",
            "uplabdh",
            "उपलब्ध",
            "catalogue",
            "catalog",
            "कैटलॉग",
            "items",
            "chemicals",
            "products",
            "naam",
            "name",
            "names",
            "आइटम",
            "केमिकल",
            "नाम",
        )
    )
    if has_rate_word and not has_avail_or_items:
        return False, False, []

    has_strong = any(cue in low for cue in _CATALOGUE_STRONG_CUES)
    has_avail_and_q = any(w in low for w in _CATALOGUE_AVAIL_WORDS) and (
        any(q in low for q in _CATALOGUE_QUESTION_WORDS)
        or any(s in low for s in _CATALOGUE_SUBJECT_WORDS)
    )
    has_subject_and_ask = (
        any(s in low for s in _CATALOGUE_SUBJECT_WORDS)
        and any(
            q in low
            for q in (
                "batao",
                "bataiye",
                "bata do",
                "bata de",
                "dikhao",
                "dikha do",
                "list",
                "show",
                "tell",
                "kaun",
                "kon",
                "which",
                "what",
                "बताओ",
                "दिखाओ",
                "कौन",
            )
        )
        and any(
            w in low
            for w in (
                "available",
                "uplabdh",
                "hai",
                "hain",
                "paas",
                "catalogue",
                "catalog",
                "naam",
                "name",
                "names",
                "list",
                "all",
                "sab",
                "sabhi",
                "saare",
                "है",
                "हैं",
                "नाम",
                "उपलब्ध",
            )
        )
    )

    if not (has_strong or has_avail_and_q or has_subject_and_ask):
        return False, False, []

    cat_by_name = {c["name"]: c for c in catalogue}
    segments = [
        seg.strip()
        for seg in re.split(r"[,;\n]+|\band\b|\baur\b|\bya\b|\bor\b", low, flags=re.IGNORECASE)
        if seg.strip()
    ]
    matched_items: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    matched_groups = 0
    for seg in segments:
        cat_item, is_ambig, candidates = _match_chemical(seg, catalogue)
        if cat_item is None:
            continue
        matched_groups += 1
        if is_ambig and candidates:
            for cand in candidates:
                c_item = cat_by_name.get(cand)
                if c_item and c_item["name"] not in seen_names:
                    matched_items.append(c_item)
                    seen_names.add(c_item["name"])
        elif cat_item["name"] not in seen_names:
            matched_items.append(cat_item)
            seen_names.add(cat_item["name"])

    has_example_cue = any(cue in low for cue in _EXAMPLE_CUES)
    has_all_cue = any(cue in low for cue in _ALL_CATALOGUE_CUES)
    asks_generic_list = any(
        cue in low
        for cue in (
            "catalogue",
            "catalog",
            "कैटलॉग",
            "kaun-kaun",
            "kaun kaun",
            "kon kon",
            "kon-kon",
            "kya kya",
            "kya-kya",
            "कौन-कौन",
            "कौन कौन",
            "क्या-क्या",
            "क्या क्या",
            "item list",
            "items list",
            "product list",
            "chemical list",
            "naam batao",
            "name batao",
            "नाम बताओ",
        )
    )

    # If user asks for all available items (even while mentioning examples like "jaise Indian, antiscalant"),
    # return the full catalogue rather than filtering to only the examples.
    if (
        has_example_cue
        or has_all_cue
        or (asks_generic_list and (not matched_items or matched_groups >= 2))
    ):
        return True, False, list(catalogue)

    if matched_items:
        return True, True, matched_items

    if asks_generic_list or any(
        w in low for w in ("items", "chemicals", "products", "list", "naam", "names", "आइटम", "केमिकल")
    ):
        return True, False, list(catalogue)

    # User asked availability of a specific unknown product (e.g. "kya Bleaching Powder available hai?").
    return True, True, []


class LocalHinglishParser(BaseOrderParser):
    """Zero-key deterministic Hinglish voice parser."""

    def parse(
        self,
        transcript: str,
        current_draft: InvoiceDraft | None = None,
    ) -> VoiceResponse:
        catalogue = load_catalogue()
        parties = load_parties()

        normalized = normalize_hindi_numbers(transcript.strip())
        low_norm = normalized.lower()

        has_reset_cue = any(cue in low_norm for cue in _RESET_CUES)
        has_edit_cue = any(cue in low_norm for cue in _EDIT_CUES)
        has_add_cue = any(cue in low_norm for cue in _ADD_CUES)
        has_remove_cue = any(cue in low_norm for cue in _REMOVE_CUES)
        has_std_rate_cue = any(cue in low_norm for cue in _STANDARD_RATE_CUES)
        has_inquiry_cue = any(cue in low_norm for cue in _RATE_INQUIRY_CUES) or (
            "?" in low_norm and any(w in low_norm for w in ("rate", "price", "bhav", "kitne", "kitna"))
        )

        # Extract invoice-wide discount before clause parsing.
        discount_found: float | None = None
        discount_pattern = re.compile(
            r"(?:discount\s*(?:of|is|ko)?\s*(\d+(?:\.\d+)?)\s*(?:%|percent|pct|pratishat)?)"
            r"|(?:(\d+(?:\.\d+)?)\s*(?:%|percent|pct|pratishat)\s*discount)"
        )
        disc_match = discount_pattern.search(low_norm)
        if disc_match:
            disc_str = disc_match.group(1) or disc_match.group(2)
            discount_found = min(100.0, max(0.0, float(disc_str)))

        # Remove discount & GST phrases before splitting item clauses.
        cleaned = discount_pattern.sub(" ", normalized)
        cleaned = re.sub(
            r"\b(?:\d+(?:\.\d+)?\s*(?:%|percent|pct|pratishat)\s*gst|gst\s*\d+(?:\.\d+)?\s*(?:%|percent|pct)?)\b",
            " ",
            cleaned,
            flags=re.IGNORECASE,
        )

        raw_segments = [
            seg.strip()
            for seg in re.split(r"[,;\n]+|\band\b|\baur\b", cleaned, flags=re.IGNORECASE)
            if seg.strip()
        ]

        detected_party: Party | None = None
        item_clauses: list[str] = []

        for idx, seg in enumerate(raw_segments):
            # First check whether segment clearly contains a chemical match.
            chem, _, _ = _match_chemical(seg, catalogue)
            party_match, party_score = _match_party(seg, parties)

            if party_match is not None and chem is None and (idx == 0 or detected_party is None):
                detected_party = party_match
            elif idx == 0 and party_match is not None and party_score >= 85.0 and chem is not None:
                detected_party = party_match
                item_clauses.append(seg)
            else:
                item_clauses.append(seg)

        base_draft = (
            current_draft.model_copy(deep=True)
            if current_draft is not None and not has_reset_cue
            else InvoiceDraft()
        )
        cat_by_name = {c["name"]: c for c in catalogue}
        cat_by_id = {c["id"]: c for c in catalogue}

        def _existing_ambiguities(draft_obj: InvoiceDraft) -> list[dict[str, Any]]:
            return [
                {
                    "field": f"items[{idx}].product_name",
                    "selected": item.product_name,
                    "candidates": item.candidates,
                    "message": f"Did you mean {' or '.join(item.candidates)}?",
                }
                for idx, item in enumerate(draft_obj.items)
                if item.is_ambiguous
            ]

        # 0. Order Confirmation intent (never wipes active draft; validates & saves to history).
        if detect_confirm_order(
            normalized,
            catalogue,
            has_active_draft=bool(base_draft.items),
        ) and detected_party is None:
            return build_confirm_order_response(
                base_draft,
                engine_mode="local_fallback",
            )

        # 0a. Non-destructive Catalogue / Available Items Inquiry (never mutates current_draft).
        is_cat_inquiry, is_cat_filtered, cat_matched = detect_catalogue_inquiry(
            normalized,
            catalogue,
        )
        if is_cat_inquiry and detected_party is None:
            reply_en, reply_hi = build_catalogue_inquiry_replies(
                cat_matched if is_cat_filtered else None,
                is_filtered=is_cat_filtered,
            )
            return finalize_voice_response(
                base_draft,
                changed_fields=[],
                ambiguities=_existing_ambiguities(base_draft),
                engine_mode="local_fallback",
                spoken_reply=reply_en,
                spoken_reply_hi=reply_hi,
                is_edit=False,
                intent="catalogue_inquiry",
                inquired_names=[c["name"] for c in cat_matched] if is_cat_filtered else [],
                is_filtered_catalogue=is_cat_filtered,
            )

        # 0b. Non-destructive Party List Inquiry (never mutates current_draft).
        if detect_party_inquiry(low_norm):
            reply_en, reply_hi = build_party_inquiry_replies(parties)
            return finalize_voice_response(
                base_draft,
                changed_fields=[],
                ambiguities=_existing_ambiguities(base_draft),
                engine_mode="local_fallback",
                spoken_reply=reply_en,
                spoken_reply_hi=reply_hi,
                is_edit=False,
                intent="general_inquiry",
                is_party_inquiry=True,
            )

        # 0c. Non-destructive Greeting / Help Inquiry (never mutates current_draft).
        if detect_general_help(low_norm) and detected_party is None:
            reply_en, reply_hi = build_general_help_replies()
            return finalize_voice_response(
                base_draft,
                changed_fields=[],
                ambiguities=_existing_ambiguities(base_draft),
                engine_mode="local_fallback",
                spoken_reply=reply_en,
                spoken_reply_hi=reply_hi,
                is_edit=False,
                intent="general_inquiry",
            )

        # Non-destructive Rate Inquiry intent (never mutates current_draft).
        container_words_re = "|".join(_CONTAINER_MAP.keys())
        has_order_or_edit_markers = (
            has_reset_cue
            or has_remove_cue
            or has_edit_cue
            or has_add_cue
            or discount_found is not None
            or detected_party is not None
            or bool(
                re.search(
                    r"\b\d+(?:\.\d+)?\s*(?:kgs?|kilos?|kilograms?|l|ltr|litre|liter|litres|liters)\b",
                    low_norm,
                )
            )
            or bool(re.search(rf"\b\d+\s*({container_words_re})\b", low_norm))
            or bool(
                re.search(
                    r"(?:rate|@|rs\.?|rupees|rupaye|price|bhav)\s*(?:of|is|ka|ke|:)?\s*\d+",
                    low_norm,
                )
            )
            or bool(
                re.search(
                    r"\b\d+(?:\.\d+)?\s*(?:rs|rupees|rupaye|per\s*kg|per\s*l|/kg|/l)\b",
                    low_norm,
                )
            )
        )
        if has_inquiry_cue and not has_order_or_edit_markers:
            inquired_cats: list[dict[str, Any]] = []
            seen_names: set[str] = set()
            for clause in item_clauses:
                cat_item, is_ambig, candidates = _match_chemical(clause, catalogue)
                if cat_item is None:
                    continue
                if is_ambig and candidates:
                    for cand in candidates:
                        c_item = cat_by_name.get(cand)
                        if c_item and c_item["name"] not in seen_names:
                            inquired_cats.append(c_item)
                            seen_names.add(c_item["name"])
                elif cat_item["name"] not in seen_names:
                    inquired_cats.append(cat_item)
                    seen_names.add(cat_item["name"])

            reply_en, reply_hi = build_rate_inquiry_replies(inquired_cats)
            return finalize_voice_response(
                base_draft,
                changed_fields=[],
                ambiguities=_existing_ambiguities(base_draft),
                engine_mode="local_fallback",
                spoken_reply=reply_en,
                spoken_reply_hi=reply_hi,
                is_edit=False,
                intent="rate_inquiry",
                inquired_names=[c["name"] for c in inquired_cats],
            )

        # Voice Item Removal intent (e.g. "Polyelectrolyte hata do", "Antiscalant remove kar do").
        if has_remove_cue and not has_reset_cue and not has_add_cue:
            removed_names: list[str] = []
            not_found_names: list[str] = []
            for clause in item_clauses:
                cat_item, is_ambig, candidates = _match_chemical(clause, catalogue)
                if cat_item is None:
                    continue
                target_names = set(candidates) if (is_ambig and candidates) else {cat_item["name"]}
                matched_indices = [
                    i
                    for i, existing in enumerate(base_draft.items)
                    if existing.product_name in target_names
                    or (existing.is_ambiguous and bool(target_names & set(existing.candidates)))
                ]
                if matched_indices:
                    for idx_rem in sorted(matched_indices, reverse=True):
                        removed_item = base_draft.items.pop(idx_rem)
                        if removed_item.product_name not in removed_names:
                            removed_names.append(removed_item.product_name)
                else:
                    label = " / ".join(candidates) if (is_ambig and candidates) else cat_item["name"]
                    if label not in not_found_names:
                        not_found_names.append(label)

            recalc_preview = calculate_invoice(base_draft)
            reply_en, reply_hi = build_item_removal_replies(
                removed_names,
                recalc_preview,
                not_found_names,
            )
            rem_ambiguities = [
                {
                    "field": f"items[{idx}].product_name",
                    "selected": item.product_name,
                    "candidates": item.candidates,
                    "message": f"Did you mean {' or '.join(item.candidates)}?",
                }
                for idx, item in enumerate(base_draft.items)
                if item.is_ambiguous
            ]
            return finalize_voice_response(
                base_draft,
                changed_fields=["items"] if removed_names else [],
                ambiguities=rem_ambiguities,
                engine_mode="local_fallback",
                spoken_reply=reply_en,
                spoken_reply_hi=reply_hi,
                is_edit=bool(removed_names),
                intent="remove_item",
                removed_names=removed_names,
            )

        # Parse chemical items from clauses.
        parsed_items_with_meta: list[tuple[OrderItem, dict[str, bool]]] = []
        ambiguities: list[dict[str, Any]] = []
        for clause in item_clauses:
            cat_item, is_ambig, candidates = _match_chemical(clause, catalogue)
            if cat_item is None:
                continue
            item, meta = _extract_item_fields_with_meta(
                clause,
                cat_item,
                is_ambig,
                candidates,
                force_standard_rate=has_std_rate_cue,
            )
            parsed_items_with_meta.append((item, meta))

        parsed_items = [pair[0] for pair in parsed_items_with_meta]

        # Decide whether to patch current_draft or start a new draft.
        is_new_party = (
            detected_party is not None
            and base_draft.party is not None
            and detected_party.name != base_draft.party.name
        )
        is_fresh_multi_order = (
            detected_party is not None
            and len(parsed_items) >= 1
            and not has_add_cue
            and not has_edit_cue
        )

        if has_reset_cue or is_new_party or is_fresh_multi_order:
            preserved_number = (
                current_draft.invoice_number
                if current_draft is not None and not has_reset_cue and current_draft.invoice_number
                else InvoiceDraft().invoice_number
            )
            base_draft = InvoiceDraft(
                invoice_number=preserved_number,
                party=detected_party,
                items=parsed_items,
                discount_percent=discount_found if discount_found is not None else 0.0,
            )
            changed_fields: list[str] = []
            if detected_party is not None:
                changed_fields.append("party")
            for idx in range(len(parsed_items)):
                changed_fields.append(f"items[{idx}]")
            if discount_found is not None:
                changed_fields.append("discount_percent")
            for idx, item in enumerate(base_draft.items):
                if item.is_ambiguous:
                    ambiguities.append(
                        {
                            "field": f"items[{idx}].product_name",
                            "selected": item.product_name,
                            "candidates": item.candidates,
                            "message": f"Did you mean {' or '.join(item.candidates)}?",
                        }
                    )
            is_pure_reset = has_reset_cue and not parsed_items and detected_party is None
            return finalize_voice_response(
                base_draft,
                changed_fields=changed_fields,
                ambiguities=ambiguities,
                engine_mode="local_fallback",
                is_edit=False,
                intent="reset" if is_pure_reset else "new_order",
                spoken_reply=(
                    "Draft clear kar diya hai. Naya order bol sakte hain ya available items pooch sakte hain."
                    if is_pure_reset
                    else None
                ),
                spoken_reply_hi=(
                    "ड्राफ्ट क्लियर कर दिया है। नया ऑर्डर बोल सकते हैं या उपलब्ध आइटम पूछ सकते हैं।"
                    if is_pure_reset
                    else None
                ),
            )

        # Patch / merge into existing draft.
        changed_fields = []
        if detected_party is not None:
            base_draft.party = detected_party
            changed_fields.append("party")

        if discount_found is not None:
            base_draft.discount_percent = discount_found
            changed_fields.append("discount_percent")

        # Apply standard catalogue rates to existing items when user says "standard rate laga do" without naming items.
        if not parsed_items_with_meta and has_std_rate_cue and base_draft.items:
            missing_indices = [
                i
                for i, existing in enumerate(base_draft.items)
                if existing.rate is None or existing.rate <= 0
            ]
            target_indices = missing_indices or list(range(len(base_draft.items)))
            for idx_rate in target_indices:
                existing = base_draft.items[idx_rate]
                cat = cat_by_name.get(existing.product_name) or cat_by_id.get(existing.product_id or "")
                if cat and cat.get("default_rate") is not None:
                    base_draft.items[idx_rate] = existing.model_copy(
                        update={"rate": float(cat["default_rate"])}
                    )
                    changed_fields.append(f"items[{idx_rate}].rate")

        for new_item, meta in parsed_items_with_meta:
            clause_match_idx = next(
                (
                    i
                    for i, existing in enumerate(base_draft.items)
                    if existing.product_name == new_item.product_name
                    or (new_item.is_ambiguous and existing.product_name in new_item.candidates)
                    or (existing.is_ambiguous and new_item.product_name in existing.candidates)
                ),
                None,
            )
            if clause_match_idx is not None and not has_add_cue:
                existing = base_draft.items[clause_match_idx]
                updates: dict[str, Any] = {}
                low_tr = low_norm
                if existing.is_ambiguous and not new_item.is_ambiguous:
                    updates["product_id"] = new_item.product_id
                    updates["product_name"] = new_item.product_name
                    updates["hsn_code"] = new_item.hsn_code
                    updates["is_ambiguous"] = False
                    updates["candidates"] = []
                    changed_fields.append(f"items[{clause_match_idx}].product_name")
                # Check which fields the edit command actually mentioned.
                if new_item.rate is not None:
                    updates["rate"] = new_item.rate
                    changed_fields.append(f"items[{clause_match_idx}].rate")
                if meta["weight_only"]:
                    updates["quantity"] = new_item.quantity
                    updates["pack_size"] = new_item.pack_size
                    updates["unit"] = new_item.unit
                    changed_fields.append(f"items[{clause_match_idx}].quantity")
                    changed_fields.append(f"items[{clause_match_idx}].pack_size")
                else:
                    if re.search(rf"\b\d+\s*({container_words_re})\b|\b(qty|quantity)\b", low_tr):
                        updates["quantity"] = new_item.quantity
                        updates["container_type"] = new_item.container_type
                        changed_fields.append(f"items[{clause_match_idx}].quantity")
                    if re.search(
                        r"\b\d+(?:\.\d+)?\s*(kgs?|kilos?|kilograms?|l|ltr|litre|liter|litres|liters)\b",
                        low_tr,
                    ):
                        updates["pack_size"] = new_item.pack_size
                        updates["unit"] = new_item.unit
                        changed_fields.append(f"items[{clause_match_idx}].pack_size")
                if not updates and new_item.quantity > 0:
                    updates["quantity"] = new_item.quantity
                    changed_fields.append(f"items[{clause_match_idx}].quantity")
                base_draft.items[clause_match_idx] = existing.model_copy(update=updates)
            else:
                base_draft.items.append(new_item)
                changed_fields.append(f"items[{len(base_draft.items) - 1}]")

        for idx, item in enumerate(base_draft.items):
            if item.is_ambiguous:
                ambiguities.append(
                    {
                        "field": f"items[{idx}].product_name",
                        "selected": item.product_name,
                        "candidates": item.candidates,
                        "message": f"Did you mean {' or '.join(item.candidates)}?",
                    }
                )

        return finalize_voice_response(
            base_draft,
            changed_fields=changed_fields,
            ambiguities=ambiguities,
            engine_mode="local_fallback",
            is_edit=bool(current_draft and current_draft.items),
            intent="patch_draft" if (current_draft and current_draft.items) else "new_order",
        )
