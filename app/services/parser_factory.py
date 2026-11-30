"""Factory selecting GeminiOrderParser when configured, else LocalHinglishParser."""

from __future__ import annotations

from app.config import is_gemini_configured
from app.services.parser_base import BaseOrderParser
from app.services.parser_gemini import GeminiOrderParser
from app.services.parser_local import LocalHinglishParser


def get_order_parser() -> BaseOrderParser:
    """Return GeminiOrderParser if GEMINI_API_KEY is set, otherwise LocalHinglishParser."""
    if is_gemini_configured():
        return GeminiOrderParser()
    return LocalHinglishParser()
