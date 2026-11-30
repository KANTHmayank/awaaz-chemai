"""FastAPI REST endpoints for Awaaz ChemAI."""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Any

import edge_tts
from fastapi import APIRouter, File, Form, HTTPException, Response, UploadFile
from pydantic import BaseModel

from app.config import SUPPLIER_PROFILE, is_gemini_configured
from app.models.schemas import InvoiceDraft, TTSRequest, VoiceRequest, VoiceResponse
from app.services.billing import calculate_invoice
from app.services.history_db import (
    delete_invoice,
    get_invoice,
    get_next_invoice_number,
    list_invoices,
    save_invoice,
)
from app.services.parser_base import SAMPLE_COMMANDS, load_catalogue, load_parties
from app.services.parser_factory import get_order_parser
from app.services.parser_gemini import GeminiOrderParser, get_last_gemini_error
from app.services.pdf_export import (
    ExportValidationError,
    generate_invoice_pdf,
    generate_stickers_pdf,
)
from app.services.stickers import generate_stickers

logger = logging.getLogger("uvicorn.error")
router = APIRouter(prefix="/api", tags=["awaaz-chemai"])


class DraftRequest(BaseModel):
    """Wrapper payload matching /api/invoice/recalculate."""

    invoice_draft: InvoiceDraft


def _extract_draft(payload: DraftRequest | InvoiceDraft) -> InvoiceDraft:
    if isinstance(payload, DraftRequest):
        return payload.invoice_draft
    return payload


def _safe_pdf_filename(prefix: str, invoice_number: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", (invoice_number or "draft").strip()).strip("-")
    return f"{prefix}-{cleaned or 'draft'}.pdf"


def _auto_save_exported_draft(draft: InvoiceDraft) -> None:
    """Persist exported invoice drafts to SQLite history without blocking downloads."""
    try:
        recalculated = calculate_invoice(draft)
        stickers = generate_stickers(recalculated)
        save_invoice(recalculated, sticker_count=len(stickers))
    except Exception as exc:
        logger.warning(
            "Failed to auto-save exported invoice %s: %r",
            draft.invoice_number,
            exc,
        )


@router.get("/health")
def health_check() -> dict[str, Any]:
    """Report server status and active NLP engine mode."""
    configured = is_gemini_configured()
    last_error = get_last_gemini_error() if configured else None
    return {
        "status": "ok",
        "engine_mode": "gemini" if configured else "local_fallback",
        "key_configured": configured,
        "message": (
            "Gemini Structured Mode active"
            if configured
            else "Local Hinglish Mode (Key not set)"
        ),
        "last_error": last_error,
    }


async def _synthesize_edge_tts(text: str, voice: str) -> bytes:
    communicate = edge_tts.Communicate(text=text, voice=voice)
    chunks: list[bytes] = []
    async for chunk in communicate.stream():
        if chunk.get("type") == "audio" and chunk.get("data"):
            chunks.append(chunk["data"])
    return b"".join(chunks)


@router.post("/tts")
async def text_to_speech(payload: TTSRequest) -> Response:
    """Synthesize natural Indian Hindi speech audio via edge-tts."""
    cleaned = payload.text.strip()
    if not cleaned:
        raise HTTPException(status_code=400, detail="TTS text cannot be empty.")

    try:
        audio_bytes = await asyncio.wait_for(
            _synthesize_edge_tts(cleaned, payload.voice),
            timeout=7.0,
        )
    except Exception as exc:
        logger.warning("edge-tts synthesis failed (%r); client will use browser fallback.", exc)
        raise HTTPException(
            status_code=503,
            detail="Indian neural TTS unavailable offline; using browser speech synthesis fallback.",
        ) from exc

    if not audio_bytes:
        raise HTTPException(
            status_code=503,
            detail="Indian neural TTS returned empty audio; using browser speech synthesis fallback.",
        )

    return Response(content=audio_bytes, media_type="audio/mpeg")


@router.get("/master-data")
def get_master_data() -> dict[str, Any]:
    """Return supplier profile, chemical catalogue, sample parties, and sample commands."""
    return {
        "supplier": SUPPLIER_PROFILE,
        "catalogue": load_catalogue(),
        "parties": load_parties(),
        "sample_commands": SAMPLE_COMMANDS,
    }


@router.post("/voice/process", response_model=VoiceResponse)
def process_voice_order(payload: VoiceRequest) -> VoiceResponse:
    """Parse Hinglish transcript and return deterministically billed invoice & stickers."""
    parser = get_order_parser()
    return parser.parse(payload.transcript, payload.current_draft)


@router.post("/voice/audio", response_model=VoiceResponse)
async def process_voice_audio(
    audio: UploadFile = File(...),
    current_draft: str | None = Form(default=None),
) -> VoiceResponse:
    """Transcribe and parse raw browser audio natively via Gemini multimodal input."""
    if not is_gemini_configured():
        raise HTTPException(
            status_code=503,
            detail="Gemini API key not configured; use Web Speech API fallback.",
        )

    audio_bytes = await audio.read()
    if not audio_bytes:
        raise HTTPException(status_code=400, detail="Audio file cannot be empty.")

    parsed_draft: InvoiceDraft | None = None
    if current_draft and current_draft.strip() and current_draft.strip().lower() != "null":
        try:
            parsed_draft = InvoiceDraft.model_validate_json(current_draft)
        except Exception as exc:
            raise HTTPException(status_code=400, detail="Invalid current_draft JSON.") from exc

    mime_type = (audio.content_type or "audio/webm").split(";")[0].strip() or "audio/webm"
    try:
        return GeminiOrderParser().parse_audio(audio_bytes, mime_type, parsed_draft)
    except Exception as exc:
        detail = get_last_gemini_error() or f"{type(exc).__name__}: {exc}"
        raise HTTPException(
            status_code=503,
            detail=f"Gemini audio STT failed ({detail}); please retry or type below.",
        ) from exc


@router.post("/invoice/recalculate")
def recalculate_invoice(payload: DraftRequest) -> dict[str, Any]:
    """Recalculate GST totals and dispatch stickers after inline edits."""
    recalculated = calculate_invoice(payload.invoice_draft)
    stickers = generate_stickers(recalculated)
    return {
        "invoice": recalculated,
        "stickers": stickers,
    }


@router.post("/export/invoice-pdf")
def export_invoice_pdf(payload: DraftRequest | InvoiceDraft) -> Response:
    """Export a print-ready A4 GST Tax Invoice PDF stream."""
    draft = _extract_draft(payload)
    try:
        pdf_bytes = generate_invoice_pdf(draft)
    except ExportValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _auto_save_exported_draft(draft)
    filename = _safe_pdf_filename("invoice", draft.invoice_number)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/export/stickers-pdf")
def export_stickers_pdf(payload: DraftRequest | InvoiceDraft) -> Response:
    """Export an A4 2-column Dispatch Stickers Sheet PDF stream with barcodes."""
    draft = _extract_draft(payload)
    try:
        pdf_bytes = generate_stickers_pdf(draft)
    except ExportValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    _auto_save_exported_draft(draft)
    filename = _safe_pdf_filename("stickers", draft.invoice_number)
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/invoices/save")
def save_invoice_endpoint(payload: DraftRequest | InvoiceDraft) -> dict[str, Any]:
    """Persist or update the active InvoiceDraft in SQLite history."""
    draft = _extract_draft(payload)
    if not draft.items:
        raise HTTPException(
            status_code=400,
            detail="Cannot save invoice: no items in draft.",
        )

    recalculated = calculate_invoice(draft)
    stickers = generate_stickers(recalculated)
    summary = save_invoice(recalculated, sticker_count=len(stickers))
    return {"status": "saved", **summary}


@router.get("/invoices")
def list_invoices_endpoint(
    q: str | None = None,
    party: str | None = None,
    date_from: str | None = None,
    date_to: str | None = None,
) -> dict[str, Any]:
    """List saved invoices with optional search and date range filters."""
    invoices = list_invoices(q=q, party=party, date_from=date_from, date_to=date_to)
    return {
        "count": len(invoices),
        "invoices": invoices,
    }


@router.get("/invoices/next-number")
def next_invoice_number_endpoint() -> dict[str, str]:
    """Return the next sequential invoice number for fresh bills."""
    return {"invoice_number": get_next_invoice_number()}


@router.get("/invoices/{invoice_number}")
def get_invoice_endpoint(invoice_number: str) -> dict[str, Any]:
    """Load a full saved InvoiceDraft and generated stickers for the workspace."""
    record = get_invoice(invoice_number)
    if record is None:
        raise HTTPException(
            status_code=404,
            detail=f"Invoice {invoice_number} not found.",
        )
    return record


@router.delete("/invoices/{invoice_number}")
def delete_invoice_endpoint(invoice_number: str) -> dict[str, str]:
    """Delete a saved invoice record by invoice number."""
    deleted = delete_invoice(invoice_number)
    if not deleted:
        raise HTTPException(
            status_code=404,
            detail=f"Invoice {invoice_number} not found.",
        )
    return {"status": "deleted", "invoice_number": invoice_number}
