# Awaaz ChemAI

Live App : https://awaaz-chemai.vercel.app/

> **Aapki Awaaz, Hamara Kaam** — Voice-first Hinglish GST billing & chemical box/drum dispatch stickers for Indian B2B water-treatment chemical SMBs.
> Built for the **Scaler x Wispr Flow "Build for Bharat" Hackathon** (*Theme: Livelihoods and Small Business*).
> Voice-First Development Workflow: Built using Wispr Flow for hands-free voice dictation while drafting architectural specs, iterating on prompts in Gemini, and driving slice-by-slice engineering inside Antigravity IDE.

---

## Overview

Small Indian chemical distributors and water-treatment suppliers routinely juggle multi-item Hinglish phone/WhatsApp orders (e.g., *"Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, 2 drum Hindion-7002 25kg rate 210, 5% discount"*), GST state-code splits, and manual box/drum dispatch labels.

**Awaaz ChemAI** turns natural Hinglish voice or text commands into:
1. A **GST-compliant A4 Tax Invoice PDF** (with exact `CGST + SGST` or `IGST` calculation), and
2. A **2-column A4 Dispatch Stickers Sheet PDF** (`BOX 1/N`, `DRUM 1/N`) with Code 128 barcodes, batch/lot tags, and destination details.

---

## System Architecture

```mermaid
flowchart TB
    subgraph Client["Frontend (Browser — Stitch UI + Vanilla JS)"]
        direction LR
        Mic["Mic / Spacebar / Text<br/>(MediaRecorder or Web Speech API)"]
        UI["Live Invoice & Sticker Flipper<br/>(Tap-to-Edit, Row Delete, History Drawer)"]
        AudioOut["Indian Hindi Voice Output<br/>(/api/tts -> speechSynthesis fallback)"]
    end

    subgraph Docker["Single Zero-Key Docker Container (FastAPI :8000)"]
        API["FastAPI REST API<br/>(/voice/audio, /voice/process, /recalculate, /export, /invoices, /tts)"]

        subgraph NLU["Dual-Mode NLU Layer (Strategy Pattern)"]
            Factory{"GEMINI_API_KEY<br/>Configured?"}
            Gemini["GeminiOrderParser<br/>(Multimodal Audio & Text JSON)"]
            Local["LocalHinglishParser<br/>(Hindi Numbers + RapidFuzz + Weight/Pack Guard)"]
        end

        subgraph Core["Deterministic Core (Zero LLM Math)"]
            Billing["BillingEngine<br/>(Decimal Math: CGST/SGST vs IGST)"]
            Stickers["StickerEngine<br/>(Per-Box/Drum Labels & Barcodes)"]
        end

        subgraph Services["Exports, TTS & Persistence"]
            PDF["ReportLab PDF Engine<br/>(A4 GST Invoice + 2-Col Barcode Stickers)"]
            TTS["edge-tts (Zero-Key)<br/>(hi-IN-SwaraNeural Audio)"]
            DB[("SQLite History DB<br/>(data/invoices.db)")]
            Master[("Master Data JSON<br/>(Catalogue + Parties)")]
        end
    end

    Mic -->|"Audio Blob / Hinglish Text"| API
    API --> Factory
    Factory -->|"Yes"| Gemini
    Factory -->|"No / API Fallback"| Local
    Gemini -.->|"Timeout / Error Fallback"| Local
    Master -.-> NLU

    Gemini --> Billing
    Local --> Billing
    Billing --> Stickers

    Stickers -->|"Structured Draft + Replies"| API
    API -->|"JSON State"| UI
    API -->|"Devanagari Hindi Text"| TTS
    TTS -->|"MP3 Stream"| AudioOut

    UI -->|"Export PDF / Save / Filter"| API
    API --> PDF
    PDF -->|"Auto-Save on Export"| DB
    API <-->|"Search / Reload / Next ID"| DB
    PDF -->|"A4 PDF Downloads"| UI
```

---

## Key Features

- **Dual-Mode NLP Engine (Gemini Multimodal + Zero-Key Local Hinglish Fallback):**
  - **Gemini Mode** (when `GEMINI_API_KEY` is configured): Native multimodal audio transcription & structured order extraction via `POST /api/voice/audio` (`MediaRecorder` -> `google-genai`), plus structured text parsing with automatic model fallback and per-request resilience.
  - **Zero-Key Local Hinglish Mode** (default when no key is set, or automatic fallback on API errors): Deterministic Regex + Hindi number-word + RapidFuzz parser (`LocalHinglishParser`) + browser Web Speech API (`hi-IN` / `en-IN` continuous capture) so the entire workflow works out of the box with zero API keys.
- **Indian Hindi Neural TTS (`edge-tts`):** Natural Devanagari Hindi spoken read-back (`hi-IN-SwaraNeural` via `POST /api/tts`) with automatic browser `speechSynthesis` (`hi-IN`/`en-IN`) fallback if offline.
- **Deterministic `Decimal` GST & Discount Math:** Never delegates financial math to an LLM. Uses Python `Decimal` (`ROUND_HALF_UP` to 2 decimal places) and automatically selects **CGST 9% + SGST 9%** for intra-state Haryana (`06`) buyers vs. **IGST 18%** for inter-state buyers.
- **Weight-vs-Container Disambiguation & Ambiguity Handling:** Distinguishes weight-only commands (`"50 kg"` -> `2 × 25 kg` containers) from container counts (`"4 dabbe 25kg"`), handles phonetic/near-miss product codes (`"Hindion"` / `"Indian 7002"` -> `Hindion-7002` vs. `Hindion-7020`), and surfaces inline amber ambiguity choices.
- **Conversational Voice Edits, Deletion & Rate Inquiry:** Supports single-field rate/discount edits (`"Hindion-7002 ka rate 220 kar do"`), voice item removal (`"Polyelectrolyte hata do"`), non-destructive catalogue rate inquiries (`"Polyelectrolyte ka rate kya hai?"`), and on-demand standard rate application (`"standard rate laga do"`), plus inline tap-to-edit in the UI.
- **ReportLab A4 Invoice & Barcode Stickers PDFs:** Generates print-ready A4 GST Tax Invoices and 2-column Dispatch Sticker Sheets with Code 128 barcodes (`₹` via `DejaVuSans` in Docker, `Rs.` fallback when unavailable), guarded by an HTTP `400` check if any item has a missing/zero rate.
- **SQLite Invoice History & Filter Drawer:** Auto-saves exported/shared bills to `data/invoices.db`, generates sequential invoice numbers (`INV-YYYY-001`, `002`, ...), and supports instant search, date-range filtering, reload, PDF re-export, and deletion.

---

## Quickstart

### 1. Zero-Key Docker Startup (Recommended for Judges)

No `.env` file or API keys are required. Build and run directly on port `8000`:

```bash
docker compose up --build
```

Open **[http://localhost:8000](http://localhost:8000)** in Chrome/Edge.
- The status pill will display **`Local Hinglish Mode (Key not set)`**.
- Click **Try Sample (1/4)** to cycle through the 4 built-in Hinglish demos (order creation, single-field rate edit, missing-rate guard, and inter-state IGST + Hindion code ambiguity) without needing a microphone.

### 2. Optional: Enable Gemini Multimodal Mode

To enable native Gemini audio STT and LLM-assisted parsing:

```bash
cp .env.example .env
# Edit .env and set GEMINI_API_KEY=<your_key>
docker compose up --build
```

When `GEMINI_API_KEY` is present, `GET /api/health` reports `engine_mode: "gemini"` and holding the mic button uses `MediaRecorder` -> `POST /api/voice/audio`. If the key is missing, invalid, or rate-limited, requests automatically fall back to `LocalHinglishParser`.

### 3. Local Python Setup (Without Docker)

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate | Linux/macOS: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

---

## Tech Stack

| Layer | Technology |
| :--- | :--- |
| **Backend** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2 |
| **NLP & Voice** | `google-genai` (Gemini Multimodal + Structured JSON), `rapidfuzz` + Regex (`LocalHinglishParser`), `edge-tts` (`hi-IN-SwaraNeural`), Browser Web Speech API |
| **Billing & PDFs** | Python `Decimal` (`ROUND_HALF_UP`), ReportLab (`Code128` barcodes, A4 layouts, `DejaVuSans`) |
| **Persistence** | SQLite (`sqlite3`, `data/invoices.db`) |
| **Frontend** | HTML5, Tailwind CSS (CDN), Vanilla JavaScript |
| **Container & Tests** | Docker (`python:3.11-slim`), Docker Compose, `pytest`, `httpx` |

---

## API Endpoints

| Method | Endpoint | Description |
| :--- | :--- | :--- |
| `GET` | `/` | Serves the Awaaz ChemAI web application (`frontend/index.html`) |
| `GET` | `/api/health` | Reports server health, active `engine_mode` (`gemini` \| `local_fallback`), and key status |
| `GET` | `/api/master-data` | Returns fixed supplier profile, chemical catalogue, sample parties, and sample commands |
| `POST` | `/api/voice/process` | Parses Hinglish transcript against `current_draft` and returns updated invoice, stickers, and replies |
| `POST` | `/api/voice/audio` | Accepts `multipart/form-data` audio + `current_draft` for native Gemini multimodal STT + parsing |
| `POST` | `/api/tts` | Synthesizes natural Indian Hindi audio (`audio/mpeg`) via `edge-tts` (`503` fallback if offline) |
| `POST` | `/api/invoice/recalculate` | Recalculates deterministic GST totals and stickers after inline UI edits |
| `POST` | `/api/export/invoice-pdf` | Generates print-ready A4 GST Tax Invoice PDF (`400` if empty or missing/zero rates) & auto-saves |
| `POST` | `/api/export/stickers-pdf` | Generates A4 2-column Dispatch Stickers PDF with barcodes (`400` if empty or missing/zero rates) & auto-saves |
| `POST` | `/api/invoices/save` | Saves or updates the active invoice draft in SQLite history |
| `GET` | `/api/invoices` | Lists saved invoices with optional `q`, `party`, `date_from`, and `date_to` query filters |
| `GET` | `/api/invoices/next-number` | Returns the next sequential invoice number (`INV-YYYY-NNN`) |
| `GET` | `/api/invoices/{invoice_number}` | Loads a saved `InvoiceDraft` and its generated dispatch stickers |
| `DELETE` | `/api/invoices/{invoice_number}` | Deletes a saved invoice record from SQLite history |

---

## Running Tests

Run the full automated test suite (billing math, Hinglish & Gemini parsers, PDF exports, frontend routes, TTS, audio validation, and SQLite history):

```bash
pytest -v
```

---

## Project Structure

```text
awaaz-chemai/
├── app/
│   ├── api/routes.py             # FastAPI REST endpoints
│   ├── data/                     # Pre-loaded chemical catalogue & B2B sample parties
│   ├── models/schemas.py         # Pydantic data models
│   ├── services/
│   │   ├── billing.py            # Deterministic Decimal CGST/SGST & IGST math
│   │   ├── history_db.py         # SQLite invoice persistence & sequential numbering
│   │   ├── parser_base.py        # Shared parser interface, Hindi replies & weight helpers
│   │   ├── parser_factory.py     # Selects Gemini or LocalHinglishParser
│   │   ├── parser_gemini.py      # Gemini structured & multimodal audio parser
│   │   ├── parser_local.py       # Zero-key Hinglish Regex + RapidFuzz parser
│   │   ├── pdf_export.py         # ReportLab A4 GST Invoice & Barcode Stickers PDFs
│   │   └── stickers.py           # Box/Drum 1/N dispatch label generator
│   ├── config.py                 # Safe .env loader & supplier profile
│   └── main.py                   # FastAPI entrypoint & static frontend mount
├── frontend/                     # Single-page UI (HTML, CSS, Vanilla JS)
├── tests/                        # Pytest suite across all slices
├── Dockerfile
├── docker-compose.yml
├── .env.example
├── requirements.txt
├── SPEC.md
└── BUILD_LOG.md
```
