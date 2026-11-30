"""Safe application configuration for Awaaz ChemAI."""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "app" / "data"
ENV_PATH = BASE_DIR / ".env"

# Load .env safely if present; never crash when missing.
if ENV_PATH.is_file():
    load_dotenv(dotenv_path=ENV_PATH, override=False)

_PLACEHOLDER_KEYS = {
    "",
    "your_gemini_api_key_here",
    "changeme",
    "none",
    "null",
}

SUPPLIER_STATE_CODE = "06"

SUPPLIER_PROFILE: dict[str, str] = {
    "name": "AquaPure Chemicals",
    "address": "Industrial Area, Faridabad, Haryana",
    "state": "Haryana",
    "state_code": SUPPLIER_STATE_CODE,
    "gstin": "06AABCA1234F1Z5",
}


def get_gemini_api_key() -> str | None:
    """Return a configured Gemini API key, or None if missing/placeholder."""
    raw = os.getenv("GEMINI_API_KEY")
    if raw is None:
        return None
    cleaned = raw.strip().strip('"').strip("'").strip()
    if cleaned.lower() in _PLACEHOLDER_KEYS:
        return None
    return cleaned


def is_gemini_configured() -> bool:
    """Return True only when a non-placeholder GEMINI_API_KEY is present."""
    return get_gemini_api_key() is not None
