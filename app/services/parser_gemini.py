"""Gemini structured JSON parser with automatic per-request local fallback."""

from __future__ import annotations

import json
import logging
import re
from typing import Any, Literal

from google import genai
from google.genai import types
from pydantic import BaseModel, Field
from rapidfuzz import fuzz

from app.config import get_gemini_api_key
from app.models.schemas import IntentType, InvoiceDraft, OrderItem, Party, VoiceResponse
from app.services.billing import calculate_invoice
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
from app.services.parser_local import (
    _ALL_CATALOGUE_CUES,
    _CONTAINER_MAP,
    _EXAMPLE_CUES,
    _has_explicit_order_transaction_markers,
    _match_chemical,
    LocalHinglishParser,
    detect_catalogue_inquiry,
    detect_confirm_order,
    detect_general_help,
    detect_party_inquiry,
)

logger = logging.getLogger("uvicorn.error")

_last_gemini_error: str | None = None


def get_last_gemini_error() -> str | None:
    """Return the most recent sanitized Gemini runtime failure, if any."""
    return _last_gemini_error


def clear_last_gemini_error() -> None:
    """Clear any recorded Gemini runtime error after a successful call."""
    global _last_gemini_error
    _last_gemini_error = None


def _sanitize_error(exc: Exception, api_key: str | None = None) -> str:
    msg = f"{type(exc).__name__}: {exc}"
    if api_key:
        msg = msg.replace(api_key, "[REDACTED]")
    msg = re.sub(r"AIza[0-9A-Za-z_-]{10,}", "[REDACTED]", msg)
    return msg[:220]


class _GeminiParsedItem(BaseModel):
    product_name: str
    quantity: int | None = None
    container_type: str | None = None
    pack_size: float | None = None
    total_weight: float | None = None
    unit: str | None = None
    rate: float | None = None
    use_default_rate: bool = False
    is_ambiguous: bool = False
    candidates: list[str] = Field(default_factory=list)


class _GeminiParsedOrder(BaseModel):
    intent: IntentType = "new_order"
    catalogue_scope: Literal["all", "filtered"] = "all"
    party_name: str | None = None
    party_city: str | None = None
    party_state: str | None = None
    party_state_code: str | None = None
    discount_percent: float | None = None
    apply_default_rate: bool = False
    remove_items: list[str] = Field(default_factory=list)
    items: list[_GeminiParsedItem] = Field(default_factory=list)
    spoken_reply: str | None = None
    spoken_reply_hi: str | None = None
    thinking_steps: list[str] = Field(default_factory=list)


class _GeminiParsedAudioOrder(_GeminiParsedOrder):
    transcript: str = ""


def _resolve_party(
    party_name: str | None,
    party_city: str | None,
    party_state: str | None,
    party_state_code: str | None,
    parties: list[dict[str, Any]],
) -> Party | None:
    """Match a spoken party against parties.json or preserve custom party details."""
    if not party_name or not party_name.strip():
        return None

    cleaned = party_name.strip()
    low = cleaned.lower()

    for p in parties:
        p_low = p["name"].lower()
        if p_low == low or re.search(rf"\b{re.escape(p_low)}\b", low):
            return Party(**p)

    best_party: dict[str, Any] | None = None
    best_score = 0.0
    for p in parties:
        p_low = p["name"].lower()
        score = max(
            fuzz.ratio(low, p_low),
            fuzz.token_sort_ratio(low, p_low),
        )
        if score > best_score:
            best_score = float(score)
            best_party = p

    if best_party is not None and best_score >= 82.0:
        return Party(**best_party)

    # Preserve spoken custom/new party instead of dropping it.
    city = (party_city or "").strip()
    state = (party_state or "").strip()
    state_code = (party_state_code or "").strip()[:2]
    address_parts = [part for part in (city, state) if part]
    return Party(
        name=cleaned,
        city=city,
        state=state,
        state_code=state_code,
        gstin="",
        address=", ".join(address_parts),
    )


class GeminiOrderParser(BaseOrderParser):
    """Structured Gemini order parser that falls back cleanly to LocalHinglishParser."""

    MODEL_NAME = "gemini-3.5-flash-lite"
    FALLBACK_MODELS = (
        "gemini-3.5-flash-lite",
        "gemini-3.6-flash",
        "gemini-3.5-flash",
        "gemini-3.8-flash",
    )
    TIMEOUT_MS = 12000
    AUDIO_TIMEOUT_MS = 30000

    def __init__(self) -> None:
        self._fallback = LocalHinglishParser()

    def parse(
        self,
        transcript: str,
        current_draft: InvoiceDraft | None = None,
    ) -> VoiceResponse:
        global _last_gemini_error
        api_key = get_gemini_api_key()
        if not api_key:
            return self._fallback.parse(transcript, current_draft)

        try:
            result = self._parse_with_gemini(api_key, transcript, current_draft)
            clear_last_gemini_error()
            return result
        except Exception as exc:
            sanitized = _sanitize_error(exc, api_key)
            _last_gemini_error = sanitized
            logger.exception("Gemini parser failed (%s); falling back to local parser.", sanitized)
            fallback_resp = self._fallback.parse(transcript, current_draft)
            return fallback_resp.model_copy(update={"fallback_reason": sanitized})

    def _build_prompt(
        self,
        catalogue: list[dict[str, Any]],
        parties: list[dict[str, Any]],
        current_draft: InvoiceDraft | None,
        *,
        transcript: str | None = None,
        is_audio: bool = False,
    ) -> str:
        """Build structured extraction prompt shared by text and multimodal audio flows."""
        audio_rules = (
            "0. First transcribe the spoken Hindi/Hinglish/English audio accurately into the `transcript` field "
            "(verbatim clean text without filler hallucinations). Use the pre-loaded Catalogue below as vocabulary "
            "context so spoken product codes like 'saat hazaar do' / 'seven zero zero two' / '7002' / 'indian 7002' "
            "map accurately to 'Hindion-7002' (not 7200 or 70020) and 'saat hazaar bees' / '7020' / 'indian 7020' "
            "map to 'Hindion-7020'.\n"
            if is_audio
            else ""
        )
        input_line = (
            "Input: Listen to the attached voice audio clip and return both `transcript` and the structured order JSON."
            if is_audio
            else f"Transcript: {transcript}"
        )
        return (
            "You are a structured B2B chemical order extractor for Indian Hinglish, English, "
            "and Devanagari Hindi voice dictations (including free-form Wispr Flow transcripts).\n"
            "Extract ONLY structured fields; NEVER compute totals, discounts, or GST math.\n"
            f"Catalogue: {json.dumps(catalogue, ensure_ascii=False)}\n"
            f"Known Parties: {json.dumps(parties, ensure_ascii=False)}\n"
            f"Current Draft: {current_draft.model_dump_json() if current_draft else 'null'}\n"
            "Rules:\n"
            f"{audio_rules}"
            "1. Map spoken products strictly to exact Catalogue names (handle Hindi/English spellings and STT homophones like "
            "'एंटीस्केलेंट' / 'anti-skillet' / 'anti skillet' / 'antiscalent' -> 'Antiscalant', 'पॉलीइलेक्ट्रोलाइट' -> 'Polyelectrolyte', 'हाइड्रोजन पेरोक्साइड' -> 'Hydrogen Peroxide', "
            "'indian 7002' / 'indian-7002' -> 'Hindion-7002', 'indian 7020' / 'indian-7020' -> 'Hindion-7020').\n"
            "2. If 'Hindion' or 'Indian' is mentioned without 7002 or 7020, pick Hindion-7002, set is_ambiguous=true, "
            "and candidates=['Hindion-7002', 'Hindion-7020'].\n"
            "3. Distinguish container count (e.g. '2 drum', '4 dabbe', '3 box', '2 bag') from total weight/volume "
            "(e.g. '50 kg', '100 kilo', '50 litre'):\n"
            "   - When BOTH container count and pack size are spoken (e.g. '4 dabbe Antiscalant 25kg'), set quantity=4, pack_size=25, total_weight=null.\n"
            "   - When ONLY total weight/volume is spoken without a container count (e.g. 'Hindion-7002 50 kg', 'Antiscalant 100 kilo'), "
            "set total_weight=50 (or 100) and leave quantity=null and pack_size=null — NEVER put kg/litre weight into quantity.\n"
            "4. If a party matches Known Parties (even with city, e.g. 'Apex Utilities Noida'), return that Known Party's exact name. "
            "If a custom/new buyer party is spoken that is NOT in Known Parties, STILL extract party_name (and party_city/party_state if spoken) — never drop it.\n"
            "5. Ignore conversational filler words ('please', 'bhai', 'kar do', 'bhej do', 'lagana hai').\n"
            "6. If pack_size or container_type is omitted, leave null so catalogue defaults apply. "
            "If rate is NOT spoken, leave rate=null and use_default_rate=false, apply_default_rate=false. "
            "ONLY set use_default_rate=true or apply_default_rate=true when the user explicitly asks for 'standard rate', 'default rate', or 'normal rate'.\n"
            "7. Intents (choose carefully — NEVER turn a question or confirmation into a blank/new order):\n"
            "   - 'confirm_order': user confirms, approves, finalizes, or saves the Current Draft "
            "(e.g. 'haan confirm karna hai order', 'haan confirm kar do', 'yes confirm', 'order final kar do', 'theek hai save kar do', 'bilkul sahi hai', 'ok done', 'हाँ कन्फर्म करो'). "
            "NEVER wipe Current Draft and NEVER classify a confirmation as 'new_order'!\n"
            "   - 'catalogue_inquiry': user asks what items/chemicals/products are available, asks for item names, stock, or catalogue "
            "(e.g. 'mere paas kaun-kaun se items available hain?', 'mujhe naam batao kaun-kaun se items available hain', 'catalogue dikhao', "
            "'kya kya chemicals hain?', 'Hindion ke kaun se variants available hain?', 'kya Polyelectrolyte available hai?'). "
            "NEVER modify Current Draft or create an order for this intent! "
            "Set catalogue_scope='all' and items=[] when the user asks for all available items — EVEN IF they mention examples like "
            "'jaise Hindion ka ho gaya, antiscalant ka ho gaya'. "
            "ONLY set catalogue_scope='filtered' and put the specific product(s) in `items` when they ask strictly about one chemical or family (e.g. 'Hindion ke kaun se items hain?' or 'kya Polyelectrolyte available hai?').\n"
            "   - 'rate_inquiry': user asks a price/rate question (e.g. 'Polyelectrolyte ka rate kya hai?', 'Antiscalant kitne ka hai?', 'Hindion-7002 ka price batao'). Put the inquired product(s) in `items` and NEVER modify Current Draft.\n"
            "   - 'general_inquiry': greetings ('hello', 'namaste'), help/capability questions ('tum kya kar sakte ho?'), registered party list questions ('kaun-kaun si parties hain?'), or any general non-order question. NEVER modify Current Draft; provide concise, grounded `spoken_reply` (Hinglish) and `spoken_reply_hi` (Devanagari Hindi) and 2-3 short Hinglish `thinking_steps` ('Samjha: ...', 'Action: ...', 'Jawaab: ...').\n"
            "   - 'remove_item': user asks to remove/delete items from Current Draft (e.g. 'Polyelectrolyte hata do', 'Antiscalant remove kar do', 'Hindion-7002 delete karo', 'Polyelectrolyte nahi chahiye'). Put exact product names in `remove_items`.\n"
            "   - 'patch_draft': single-field edits, ambiguity clarifications, applying standard rate, or adding items to Current Draft.\n"
            "   - 'reset': clear/new empty order.\n"
            "   - 'new_order': ONLY when the user explicitly places a fresh order or dictates items to bill.\n"
            "8. For 'new_order', 'patch_draft', 'remove_item', 'confirm_order', 'rate_inquiry', 'catalogue_inquiry', and 'reset', leave spoken_reply, spoken_reply_hi, and thinking_steps empty/null so deterministic server templates generate exact numbers and catalogue details. Only populate them for 'general_inquiry'.\n"
            f"{input_line}"
        )

    def _generate_with_fallback(
        self,
        client: genai.Client,
        contents: Any,
        response_schema: type[BaseModel],
    ) -> Any:
        """Call Gemini across FALLBACK_MODELS on transient availability/quota errors."""
        last_model_exc: Exception | None = None
        for model_name in self.FALLBACK_MODELS:
            try:
                return client.models.generate_content(
                    model=model_name,
                    contents=contents,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        response_schema=response_schema,
                        temperature=0.0,
                    ),
                )
            except Exception as exc:
                last_model_exc = exc
                err_str = str(exc)
                if any(
                    code in err_str
                    for code in ("404", "NOT_FOUND", "503", "UNAVAILABLE", "429", "RESOURCE_EXHAUSTED")
                ):
                    logger.warning(
                        "Gemini model %s unavailable (%s); trying next candidate.",
                        model_name,
                        err_str[:120],
                    )
                    continue
                raise

        if last_model_exc is not None:
            raise last_model_exc
        raise RuntimeError("No Gemini models configured in FALLBACK_MODELS.")

    def parse_audio(
        self,
        audio_bytes: bytes,
        mime_type: str,
        current_draft: InvoiceDraft | None = None,
    ) -> VoiceResponse:
        """Transcribe and parse raw voice audio natively using Gemini multimodal input."""
        global _last_gemini_error
        api_key = get_gemini_api_key()
        if not api_key:
            raise RuntimeError("Gemini API key is not configured.")

        clean_mime = (mime_type or "audio/webm").split(";")[0].strip() or "audio/webm"
        catalogue = load_catalogue()
        parties = load_parties()

        try:
            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(timeout=self.AUDIO_TIMEOUT_MS),
            )
            prompt = self._build_prompt(
                catalogue,
                parties,
                current_draft,
                is_audio=True,
            )
            audio_part = types.Part.from_bytes(data=audio_bytes, mime_type=clean_mime)
            response = self._generate_with_fallback(
                client,
                [prompt, audio_part],
                _GeminiParsedAudioOrder,
            )
            parsed = _GeminiParsedAudioOrder.model_validate_json(response.text)
            clear_last_gemini_error()
            clean_transcript = (parsed.transcript or "").strip() or None
            return self._apply_parsed_order(parsed, current_draft, transcript=clean_transcript)
        except Exception as exc:
            sanitized = _sanitize_error(exc, api_key)
            _last_gemini_error = sanitized
            logger.exception("Gemini audio parser failed (%s).", sanitized)
            raise

    def _parse_with_gemini(
        self,
        api_key: str,
        transcript: str,
        current_draft: InvoiceDraft | None,
    ) -> VoiceResponse:
        catalogue = load_catalogue()
        parties = load_parties()

        client = genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(timeout=self.TIMEOUT_MS),
        )

        prompt = self._build_prompt(
            catalogue,
            parties,
            current_draft,
            transcript=transcript,
            is_audio=False,
        )
        response = self._generate_with_fallback(client, prompt, _GeminiParsedOrder)
        parsed = _GeminiParsedOrder.model_validate_json(response.text)
        return self._apply_parsed_order(
            parsed,
            current_draft,
            source_transcript=transcript,
        )

    @staticmethod
    def _resolve_catalogue_entry(
        raw_name: str,
        catalogue: list[dict[str, Any]],
    ) -> tuple[dict[str, Any] | None, bool, list[str]]:
        cleaned = raw_name.strip().lower()
        if not cleaned:
            return None, False, []
        for c in catalogue:
            if c["name"].lower() == cleaned:
                return c, False, []
        if cleaned in ("hindion", "indian"):
            by_name = {c["name"]: c for c in catalogue}
            return by_name["Hindion-7002"], True, ["Hindion-7002", "Hindion-7020"]
        return _match_chemical(raw_name, catalogue)

    def _apply_parsed_order(
        self,
        parsed: _GeminiParsedOrder,
        current_draft: InvoiceDraft | None,
        *,
        transcript: str | None = None,
        source_transcript: str | None = None,
    ) -> VoiceResponse:
        catalogue = load_catalogue()
        catalogue_by_name = {c["name"].lower(): c for c in catalogue}
        cat_by_exact = {c["name"]: c for c in catalogue}
        cat_by_id = {c["id"]: c for c in catalogue}
        parties = load_parties()
        raw_text = (source_transcript or transcript or "").strip().lower()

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

        # 0. Safety Guard: if Gemini misclassified an obvious confirmation or catalogue/party/help question
        # as an order/patch, reroute safely so we never wipe or fabricate an order!
        effective_intent: IntentType = parsed.intent
        guard_cat_filtered = parsed.catalogue_scope == "filtered"
        guard_cat_items: list[dict[str, Any]] | None = None
        party_spoken_in_text = bool(
            parsed.party_name and parsed.party_name.strip().lower() in raw_text
        )
        has_active_draft = bool(current_draft and current_draft.items)
        if (
            raw_text
            and effective_intent in ("new_order", "patch_draft")
            and not party_spoken_in_text
            and parsed.discount_percent is None
            and not parsed.apply_default_rate
        ):
            if detect_confirm_order(raw_text, catalogue, has_active_draft=has_active_draft):
                effective_intent = "confirm_order"
            elif not _has_explicit_order_transaction_markers(raw_text):
                is_cat_q, det_filtered, det_items = detect_catalogue_inquiry(raw_text, catalogue)
                if is_cat_q:
                    effective_intent = "catalogue_inquiry"
                    guard_cat_filtered = det_filtered
                    guard_cat_items = det_items
                elif detect_party_inquiry(raw_text) or detect_general_help(raw_text):
                    effective_intent = "general_inquiry"

        # 0.5. Order Confirmation intent (validates & auto-saves active draft to history).
        if effective_intent == "confirm_order":
            return build_confirm_order_response(
                current_draft,
                engine_mode="gemini",
                transcript=transcript,
            )

        # 0a. Non-destructive Catalogue / Available Items Inquiry (never mutates current_draft).
        if effective_intent == "catalogue_inquiry":
            unchanged_draft = current_draft.model_copy(deep=True) if current_draft else InvoiceDraft()
            is_filtered = guard_cat_filtered
            if raw_text and (
                any(cue in raw_text for cue in _EXAMPLE_CUES)
                or any(cue in raw_text for cue in _ALL_CATALOGUE_CUES)
            ):
                is_filtered = False

            inquired_cats: list[dict[str, Any]] = []
            if is_filtered:
                if guard_cat_items is not None:
                    inquired_cats = list(guard_cat_items)
                else:
                    seen: set[str] = set()
                    for item_data in parsed.items:
                        cat, is_ambig, cands = self._resolve_catalogue_entry(
                            item_data.product_name,
                            catalogue,
                        )
                        if cat is None:
                            continue
                        if (is_ambig or item_data.is_ambiguous) and (cands or item_data.candidates):
                            for cand_name in (cands or item_data.candidates):
                                c_item = cat_by_exact.get(cand_name)
                                if c_item and c_item["name"] not in seen:
                                    inquired_cats.append(c_item)
                                    seen.add(c_item["name"])
                        elif cat["name"] not in seen:
                            inquired_cats.append(cat)
                            seen.add(cat["name"])
                    if not inquired_cats and raw_text:
                        _, det_filtered, det_items = detect_catalogue_inquiry(raw_text, catalogue)
                        if det_filtered:
                            inquired_cats = det_items
                        else:
                            is_filtered = False

            reply_en, reply_hi = build_catalogue_inquiry_replies(
                inquired_cats if is_filtered else None,
                is_filtered=is_filtered,
            )
            return finalize_voice_response(
                unchanged_draft,
                changed_fields=[],
                ambiguities=_existing_ambiguities(unchanged_draft),
                engine_mode="gemini",
                spoken_reply=reply_en,
                spoken_reply_hi=reply_hi,
                transcript=transcript,
                is_edit=False,
                intent="catalogue_inquiry",
                inquired_names=[c["name"] for c in inquired_cats] if is_filtered else [],
                is_filtered_catalogue=is_filtered,
            )

        # 0b. Non-destructive General / Party / Help Inquiry (never mutates current_draft).
        if effective_intent == "general_inquiry":
            unchanged_draft = current_draft.model_copy(deep=True) if current_draft else InvoiceDraft()
            is_party_q = bool(raw_text and detect_party_inquiry(raw_text))
            if is_party_q:
                reply_en, reply_hi = build_party_inquiry_replies(parties)
                custom_steps = None
            else:
                default_en, default_hi = build_general_help_replies()
                reply_en = (parsed.spoken_reply or "").strip() or default_en
                reply_hi = (parsed.spoken_reply_hi or "").strip() or default_hi
                custom_steps = [s.strip() for s in parsed.thinking_steps if s and s.strip()] or None
            return finalize_voice_response(
                unchanged_draft,
                changed_fields=[],
                ambiguities=_existing_ambiguities(unchanged_draft),
                engine_mode="gemini",
                spoken_reply=reply_en,
                spoken_reply_hi=reply_hi,
                transcript=transcript,
                is_edit=False,
                intent="general_inquiry",
                thinking_steps=custom_steps,
                is_party_inquiry=is_party_q,
            )

        # 1. Non-destructive Rate Inquiry (never mutates current_draft).
        if effective_intent == "rate_inquiry":
            unchanged_draft = current_draft.model_copy(deep=True) if current_draft else InvoiceDraft()
            inquired_cats: list[dict[str, Any]] = []
            seen: set[str] = set()
            for item_data in parsed.items:
                cat, is_ambig, cands = self._resolve_catalogue_entry(item_data.product_name, catalogue)
                if cat is None:
                    continue
                if (is_ambig or item_data.is_ambiguous) and (cands or item_data.candidates):
                    for cand_name in (cands or item_data.candidates):
                        c_item = cat_by_exact.get(cand_name)
                        if c_item and c_item["name"] not in seen:
                            inquired_cats.append(c_item)
                            seen.add(c_item["name"])
                elif cat["name"] not in seen:
                    inquired_cats.append(cat)
                    seen.add(cat["name"])
            if not inquired_cats and raw_text:
                cat, is_ambig, cands = _match_chemical(raw_text, catalogue)
                if cat is not None:
                    if is_ambig and cands:
                        inquired_cats.extend(cat_by_exact[c] for c in cands if c in cat_by_exact)
                    else:
                        inquired_cats.append(cat)

            reply_en, reply_hi = build_rate_inquiry_replies(inquired_cats)
            return finalize_voice_response(
                unchanged_draft,
                changed_fields=[],
                ambiguities=_existing_ambiguities(unchanged_draft),
                engine_mode="gemini",
                spoken_reply=reply_en,
                spoken_reply_hi=reply_hi,
                transcript=transcript,
                is_edit=False,
                intent="rate_inquiry",
                inquired_names=[c["name"] for c in inquired_cats],
            )

        # 2. Voice Item Removal.
        removed_names: list[str] = []
        if parsed.intent == "remove_item" or (parsed.intent == "patch_draft" and parsed.remove_items):
            draft = current_draft.model_copy(deep=True) if current_draft else InvoiceDraft()
            is_edit = True
            targets = list(parsed.remove_items)
            if not targets and parsed.intent == "remove_item":
                targets = [it.product_name for it in parsed.items if it.product_name]

            not_found_names: list[str] = []
            for raw_target in targets:
                cat, is_ambig, cands = self._resolve_catalogue_entry(raw_target, catalogue)
                if cat is not None:
                    target_names = set(cands) if (is_ambig and cands) else {cat["name"]}
                    label = " / ".join(cands) if (is_ambig and cands) else cat["name"]
                else:
                    target_names = {raw_target.strip()}
                    label = raw_target.strip()

                matched_indices = [
                    i
                    for i, existing in enumerate(draft.items)
                    if existing.product_name in target_names
                    or existing.product_name.lower() in {n.lower() for n in target_names}
                    or (existing.is_ambiguous and bool(target_names & set(existing.candidates)))
                ]
                if matched_indices:
                    for idx_rem in sorted(matched_indices, reverse=True):
                        popped = draft.items.pop(idx_rem)
                        if popped.product_name not in removed_names:
                            removed_names.append(popped.product_name)
                elif label and label not in not_found_names:
                    not_found_names.append(label)

            if parsed.intent == "remove_item":
                recalc_preview = calculate_invoice(draft)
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
                    for idx, item in enumerate(draft.items)
                    if item.is_ambiguous
                ]
                return finalize_voice_response(
                    draft,
                    changed_fields=["items"] if removed_names else [],
                    ambiguities=rem_ambiguities,
                    engine_mode="gemini",
                    spoken_reply=reply_en,
                    spoken_reply_hi=reply_hi,
                    transcript=transcript,
                    is_edit=bool(removed_names),
                    intent="remove_item",
                    removed_names=removed_names,
                )
        elif effective_intent == "reset":
            draft = InvoiceDraft()
            is_edit = False
        elif effective_intent == "new_order" or current_draft is None:
            # Safety guard: NEVER wipe an existing active order when Gemini returned new_order
            # with NO items, NO party, and NO discount!
            has_new_payload = bool(
                parsed.items or parsed.party_name or parsed.discount_percent is not None
            )
            if current_draft is not None and current_draft.items and not has_new_payload:
                unchanged_draft = current_draft.model_copy(deep=True)
                return finalize_voice_response(
                    unchanged_draft,
                    changed_fields=[],
                    ambiguities=_existing_ambiguities(unchanged_draft),
                    engine_mode="gemini",
                    spoken_reply=(
                        "Aapka active bill safe hai. Kripya batayein — kya order confirm karna hai, "
                        "koi edit karna hai, ya kuch aur poochhna hai?"
                    ),
                    spoken_reply_hi=(
                        "आपका एक्टिव बिल सुरक्षित है। कृपया बताएं — क्या ऑर्डर कन्फर्म करना है, "
                        "कुछ बदलना है, या कुछ और पूछना है?"
                    ),
                    transcript=transcript,
                    is_edit=False,
                    intent="general_inquiry",
                    thinking_steps=[
                        "Samjha: Input mein naya order ya clear edit nahi mila.",
                        "Action: Aapka active bill bilkul safe rakha gaya (koi item delete nahi hua).",
                        "Jawaab: Pooch rahe hain ki kya active order confirm ya edit karna hai.",
                    ],
                )
            preserved_number = (
                current_draft.invoice_number
                if current_draft is not None and current_draft.invoice_number
                else InvoiceDraft().invoice_number
            )
            draft = InvoiceDraft(invoice_number=preserved_number)
            is_edit = False
        else:
            draft = current_draft.model_copy(deep=True)
            is_edit = bool(current_draft.items)

        changed_fields: list[str] = ["items"] if removed_names else []
        resolved_party = _resolve_party(
            parsed.party_name,
            parsed.party_city,
            parsed.party_state,
            parsed.party_state_code,
            parties,
        )
        if resolved_party is not None:
            draft.party = resolved_party
            changed_fields.append("party")

        if parsed.discount_percent is not None:
            draft.discount_percent = min(100.0, max(0.0, float(parsed.discount_percent)))
            changed_fields.append("discount_percent")

        # Apply standard catalogue rates on demand when no specific items were listed.
        if parsed.apply_default_rate and not parsed.items and draft.items:
            missing_indices = [
                i
                for i, existing in enumerate(draft.items)
                if existing.rate is None or existing.rate <= 0
            ]
            target_indices = missing_indices or list(range(len(draft.items)))
            for idx_rate in target_indices:
                existing = draft.items[idx_rate]
                cat = cat_by_exact.get(existing.product_name) or cat_by_id.get(existing.product_id or "")
                if cat and cat.get("default_rate") is not None:
                    draft.items[idx_rate] = existing.model_copy(
                        update={"rate": float(cat["default_rate"])}
                    )
                    changed_fields.append(f"items[{idx_rate}].rate")

        container_words_re = "|".join(sorted(_CONTAINER_MAP.keys(), key=len, reverse=True))
        has_container_in_text = bool(
            raw_text and re.search(rf"\b\d+\s*({container_words_re})\b", raw_text)
        )
        weight_matches_in_text = [
            float(m.group(1))
            for m in re.finditer(
                r"\b(\d+(?:\.\d+)?)\s*(kgs?|kilos?|kilograms?|l|ltr|litre|liter|litres|liters)\b",
                raw_text,
            )
        ] if raw_text else []

        for item_data in parsed.items:
            cat = catalogue_by_name.get(item_data.product_name.strip().lower())
            is_ambig_resolved = item_data.is_ambiguous
            cands_resolved = list(item_data.candidates)
            if not cat:
                cat, fallback_ambig, fallback_cands = self._resolve_catalogue_entry(
                    item_data.product_name,
                    catalogue,
                )
                if fallback_ambig:
                    is_ambig_resolved = True
                    cands_resolved = fallback_cands
            if not cat:
                continue

            cat_pack = float(cat["pack_size"])
            resolved_qty = item_data.quantity
            resolved_pack = item_data.pack_size
            weight_only_mode = False

            if item_data.total_weight is not None and item_data.total_weight > 0:
                if resolved_qty is None or (
                    not has_container_in_text and resolved_qty == int(item_data.total_weight)
                ):
                    resolved_qty, resolved_pack = resolve_weight_vs_containers(
                        float(item_data.total_weight),
                        cat_pack,
                    )
                    weight_only_mode = True
            elif not has_container_in_text and weight_matches_in_text:
                for w_val in weight_matches_in_text:
                    misplaced_as_qty = resolved_qty is not None and resolved_qty == int(w_val) and w_val != 1
                    misplaced_as_single_pack = (
                        (resolved_qty is None or resolved_qty == 1)
                        and resolved_pack is not None
                        and float(resolved_pack) == w_val
                        and w_val != cat_pack
                    )
                    if misplaced_as_qty or misplaced_as_single_pack:
                        resolved_qty, resolved_pack = resolve_weight_vs_containers(w_val, cat_pack)
                        weight_only_mode = True
                        break

            resolved_rate = float(item_data.rate) if item_data.rate is not None else None
            if (
                resolved_rate is None
                and (item_data.use_default_rate or parsed.apply_default_rate)
                and cat.get("default_rate") is not None
            ):
                resolved_rate = float(cat["default_rate"])

            existing_idx = next(
                (
                    i
                    for i, it in enumerate(draft.items)
                    if it.product_name == cat["name"]
                    or (it.is_ambiguous and cat["name"] in it.candidates)
                ),
                None,
            )
            if is_edit and existing_idx is not None:
                existing = draft.items[existing_idx]
                updates: dict[str, Any] = {}
                if existing.is_ambiguous and not is_ambig_resolved:
                    updates["product_id"] = cat["id"]
                    updates["product_name"] = cat["name"]
                    updates["hsn_code"] = cat["hsn_code"]
                    updates["is_ambiguous"] = False
                    updates["candidates"] = []
                    changed_fields.append(f"items[{existing_idx}].product_name")
                if resolved_rate is not None:
                    updates["rate"] = resolved_rate
                    changed_fields.append(f"items[{existing_idx}].rate")
                if resolved_qty is not None:
                    updates["quantity"] = int(resolved_qty)
                    changed_fields.append(f"items[{existing_idx}].quantity")
                if resolved_pack is not None:
                    updates["pack_size"] = float(resolved_pack)
                    changed_fields.append(f"items[{existing_idx}].pack_size")
                elif weight_only_mode:
                    updates["pack_size"] = cat_pack
                    changed_fields.append(f"items[{existing_idx}].pack_size")
                if updates:
                    draft.items[existing_idx] = existing.model_copy(update=updates)
            else:
                new_item = OrderItem(
                    product_id=cat["id"],
                    product_name=cat["name"],
                    hsn_code=cat["hsn_code"],
                    quantity=resolved_qty if resolved_qty is not None else 1,
                    container_type=item_data.container_type or cat["container_type"],
                    pack_size=float(resolved_pack or cat_pack),
                    unit=item_data.unit or cat["unit"],
                    rate=resolved_rate,
                    gst_rate=float(cat["gst_rate"]),
                    is_ambiguous=is_ambig_resolved,
                    candidates=cands_resolved,
                )
                draft.items.append(new_item)
                changed_fields.append(f"items[{len(draft.items) - 1}]")

        ambiguities = [
            {
                "field": f"items[{idx}].product_name",
                "selected": item.product_name,
                "candidates": item.candidates,
                "message": f"Did you mean {' or '.join(item.candidates)}?",
            }
            for idx, item in enumerate(draft.items)
            if item.is_ambiguous
        ]

        is_pure_reset = effective_intent == "reset" and not draft.items and draft.party is None
        resolved_intent: IntentType = (
            "reset"
            if is_pure_reset
            else ("patch_draft" if is_edit else "new_order")
        )
        return finalize_voice_response(
            draft,
            changed_fields=changed_fields,
            ambiguities=ambiguities,
            engine_mode="gemini",
            spoken_reply=(
                "Draft clear kar diya hai. Naya order bol sakte hain ya available items pooch sakte hain."
                if is_pure_reset
                else parsed.spoken_reply
            ),
            spoken_reply_hi=(
                "ड्राफ्ट क्लियर कर दिया है। नया ऑर्डर बोल सकते हैं या उपलब्ध आइटम पूछ सकते हैं।"
                if is_pure_reset
                else parsed.spoken_reply_hi
            ),
            transcript=transcript,
            is_edit=is_edit,
            intent=resolved_intent,
        )
