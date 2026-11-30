# Awaaz ChemAI — Technical Specification (`SPEC.md`)

## 1. Product Overview
**Awaaz ChemAI** is a voice-first GST billing and chemical box dispatch-sticker web application prototype for small Indian B2B water-treatment chemical suppliers (Scaler x Wispr Flow "Build for Bharat" Hackathon — Round 2, Theme: *Livelihoods and small business*).

Users dictate multi-item orders in natural Hinglish ("Sharma RO Plant, 4 dabbe Antiscalant 25kg rate 180, 2 drum Hindion-7002 25kg rate 210, 5% discount, 18% GST"), verify via spoken read-back, make single-field voice corrections ("Hindion-7002 ka rate 220 kar do"), and export both a print-ready GST Tax Invoice PDF and a matching Box/Drum Dispatch Stickers PDF.

---

## 2. Strict Hackathon Constraints
1. **Zero-Key Docker Startup (Mandatory):** The app MUST boot cleanly with `docker compose up --build` WITHOUT any `.env` file or API keys. `docker-compose.yml` configures `env_file: [{ path: .env, required: false }]` so missing `.env` files never crash Compose. Never crash on missing keys.
2. **Environment File:** Provide `.env.example` with `GEMINI_API_KEY=your_gemini_api_key_here`. Never commit real API keys.
3. **Single Exposed Port:** `docker-compose.yml` maps `8000:8000` so `http://localhost:8000` directly serves the live web application (no default server page).
4. **Resilient Per-Request Fallback:** If `GEMINI_API_KEY` is missing OR any Gemini call fails at runtime (auth error, 429 quota, network failure, or timeout), automatically fall back per request to `LocalHinglishParser`, return `engine_mode: "local_fallback"`, and display a clear `"Local Hinglish Mode (Key not set)"` (or fallback) indicator in the UI so the full voice-to-invoice + stickers workflow never breaks.

---

## 3. Architecture & Folder Structure
Single-container Python FastAPI backend serving a lightweight HTML + Tailwind CSS + Vanilla JS frontend (pulled from Google Stitch via MCP).

```text
awaaz-chemai/
├── SPEC.md
├── BUILD_LOG.md              # Appended after every slice
├── Dockerfile                # python:3.11-slim, uvicorn on 0.0.0.0:8000
├── docker-compose.yml        # builds . and maps 8000:8000 (works without .env)
├── .env.example
├── requirements.txt          # fastapi, uvicorn, pydantic, reportlab, rapidfuzz, google-genai, python-dotenv, pytest, httpx
├── README.md
├── app/
│   ├── main.py               # FastAPI app, CORS, mounts /static, serves frontend/index.html at /
│   ├── config.py             # Safe env loader; exposes is_gemini_configured()
│   ├── models/
│   │   └── schemas.py        # Pydantic models: OrderItem, Party, InvoiceDraft, StickerItem, VoiceRequest, VoiceResponse
│   ├── data/
│   │   ├── catalogue.json    # Pre-loaded chemical catalogue with HSN, pack sizes, default 18% GST
│   │   └── parties.json      # 5 sample Indian B2B parties with GSTIN & addresses
│   ├── services/
│   │   ├── parser_base.py    # Abstract Strategy interface BaseOrderParser
│   │   ├── parser_gemini.py  # Gemini structured JSON parser (active when GEMINI_API_KEY is set)
│   │   ├── parser_local.py   # Zero-key Regex + Hindi number + RapidFuzz Hinglish parser
│   │   ├── parser_factory.py # Injects GeminiOrderParser if key exists, else LocalHinglishParser
│   │   ├── billing.py        # Pure deterministic GST & discount calculator (never use LLM for math)
│   │   ├── stickers.py       # Generates individual BOX 1/N & DRUM 1/N dispatch labels
│   │   └── pdf_export.py     # ReportLab A4 GST Invoice PDF & A4 2-column Stickers Sheet PDF
│   └── api/
│       └── routes.py         # REST endpoints
├── frontend/
│   ├── index.html            # Pulled from Google Stitch via MCP
│   ├── styles.css            # Custom micro-interactions & animations
│   └── app.js                # Web Speech API (STT/TTS), API wiring, inline tap-to-edit, sticker flipper
└── tests/
    ├── test_slice1.py
    ├── test_slice2.py
    └── test_slice3.py
```

---

## 4. Master Data, Parsing & Deterministic Math Rules
- **Supplier Profile (Fixed Template):** AquaPure Chemicals • Industrial Area, Faridabad, Haryana • GSTIN: `06AABCA1234F1Z5`.
- **Chemical Catalogue (`catalogue.json`):**
  1. `Antiscalant` — 25 kg Box, HSN `38249900`, GST 18%
  2. `Polyelectrolyte` — 25 kg Bag, HSN `39069090`, GST 18%
  3. `Hydrogen Peroxide` — 50 L Carboy, HSN `28470000`, GST 18%
  4. `pH Correction Chemical` — 25 kg Drum, HSN `38249990`, GST 18%
  5. `Hindion-7002` — 25 kg Drum, HSN `39140090`, GST 18%
  6. `Hindion-7020` — 25 kg Drum, HSN `39140090`, GST 18% *(included to demo numeric-code ambiguity handling)*
- **Sample Parties (`parties.json`):** Sharma RO Plant (Faridabad, `06`), Metro Aqua Solutions (Gurugram, `06`), Apex Utilities (Noida, `09`), Verma Water Works (Delhi, `07`), Sunrise Bottlers (Bhiwadi, `08`).
- **Hinglish Parsing Rules:**
  - **Pack Defaults:** If pack size or unit is omitted (e.g., `"4 dabbe Antiscalant rate 180"`), default to the catalogue item's `pack_size` and `unit` (e.g., `4 × 25 kg`).
  - **Numeric-Code Ambiguity:** When a spoken product code is ambiguous (e.g., `"Hindion"` or close match to both `Hindion-7002` and `Hindion-7020`), pre-select the top RapidFuzz match, record candidates in `ambiguities` (shown with an amber badge in UI), and return a spoken clarification prompt (`"Did you mean Hindion-7002 or 7020?"`).
  - **Draft Merging vs. Reset:** Follow-up voice commands patch/merge into `current_draft` (updating matched item fields or adding new items) unless a new party is named or `>= 2` items with a reset cue (e.g., `"naya order"`, `"clear"`, `"fresh order"`) are spoken.
  - **Missing Rate Handling:** If an item's rate is missing, keep `rate` unset/`0` (`line_total = 0.00`), list it in `missing_fields` with an amber highlight and spoken prompt (e.g., `"Antiscalant ka rate kya hai?"`), and still compute totals for known items.
- **Deterministic GST & Rounding Rules (`billing.py`):**
  - Use Python `Decimal` with `ROUND_HALF_UP` to 2 decimal places everywhere (preserve `.50` paise; no whole-rupee round-off).
  - **Intra-state vs. Inter-state GST:** Compare the buyer party's GSTIN state code (first 2 digits) against supplier state code `06` (Haryana):
    - State code `06` (Faridabad, Gurugram) → **CGST 9% + SGST 9%**.
    - Any other state code (Noida `09`, Delhi `07`, Bhiwadi `08`, or unknown party) → **IGST 18%** (`cgst = 0`, `sgst = 0`).
- **Exact Math Verification Case (Sharma RO Plant, Faridabad `06`):**
  - 4 Boxes Antiscalant (25 kg) = 100 kg @ ₹180/kg = ₹18,000.00
  - 2 Drums Hindion-7002 (25 kg) = 50 kg @ ₹210/kg = ₹10,500.00
  - Subtotal = ₹28,500.00 | 5% Discount = -₹1,425.00 | Taxable = ₹27,075.00
  - CGST (9%) = ₹2,436.75 | SGST (9%) = ₹2,436.75 | **Grand Total = ₹31,948.50**
  - Stickers generated = **6** (BOX 1/4 to 4/4 for Antiscalant, DRUM 1/2 to 2/2 for Hindion-7002)
  - After voice edit ("Hindion-7002 ka rate 220 kar do"): Subtotal = ₹29,000.00 | 5% Discount = -₹1,450.00 | Taxable = ₹27,550.00 | 18% GST (CGST ₹2,479.50 + SGST ₹2,479.50) = ₹4,959.00 | **New Grand Total = ₹32,509.00**

---

## 5. API Contracts
- `GET /api/health` → `{ status, engine_mode: "gemini" | "local_fallback", key_configured: bool, message }`
- `GET /api/master-data` → `{ supplier, catalogue, parties, sample_commands }`
- `POST /api/voice/process` → Input: `{ transcript, current_draft }` → Output: `{ invoice, stickers, spoken_reply, changed_fields, missing_fields, ambiguities, engine_mode }`
- `POST /api/invoice/recalculate` → Input: `{ invoice_draft }` → Output: recalculated `{ invoice, stickers }` (for inline tap-to-edit)
- `POST /api/export/invoice-pdf` → Returns `application/pdf` stream (A4 GST Tax Invoice); blocks export (HTTP 400) if any item has missing/zero rate (`rate <= 0`) or invoice has no items.
- `POST /api/export/stickers-pdf` → Returns `application/pdf` stream (A4 2-column Dispatch Stickers Sheet with drawn barcode bars); blocks export (HTTP 400) if any item has missing/zero rate (`rate <= 0`) or invoice has no items.

---

## 6. Frontend & Voice UX (Stitch MCP + Web Speech API)
- Pull the latest locked **"Awaaz ChemAI"** screen from Google Stitch via MCP into `frontend/index.html` and `frontend/styles.css` as-is using Tailwind CDN, adding minimal semantic `id` / `data-*` hooks for `frontend/app.js`. Inject only missing interactive widgets (status pill, sticker flipper pills, sample cycle trigger) matching Stitch's Tailwind design tokens.
- **Voice Loop & Text Fallback:** Clicking the emerald mic button (or holding Spacebar) runs browser `SpeechRecognition` (`hi-IN` with English fallback), calls `POST /api/voice/process`, and speaks `spoken_reply` aloud via `speechSynthesis` (with a mute toggle). Include a fallback text-command input + submit button next to the mic so browsers without `SpeechRecognition` (or without mic permissions) can submit Hinglish commands directly.
- **Try Sample Cycle:** One button cycles 3 demos without needing a mic: (1) Full Hinglish order, (2) Single-field rate edit, (3) Missing rate edge case (amber highlight + voice prompt).
- **Inline Tap-to-Edit:** Clicking qty, rate, or discount allows direct editing and calls `POST /api/invoice/recalculate`.
- **Reactive Micro-Interactions:** Concentric emerald mic ripple + 5-bar CSS equalizer while listening; fade-slide transcript entry; 1.5s emerald cell flash (`@keyframes cellFlash`) on voice-updated cells; amber pulse on missing fields and ambiguous items; Left/Right interactive switcher pills on the Dispatch Stickers card to flip through all generated labels before PDF download; subtle hover lift on buttons/cards.
- **Exports:** Real downloads for Invoice PDF & Stickers PDF (disabled with a clear prompt while any item has `rate <= 0`) + WhatsApp share (`https://wa.me/?text=...`).

---

## 7. Mandatory Build Log Protocol (`BUILD_LOG.md`)
At the end of EVERY slice (Slice 1 through Slice 4), create or append a structured entry to `BUILD_LOG.md` in the project root before marking the slice complete. Never overwrite previous slices—always append. Never log any real API keys or secrets.

Use this exact format for every slice entry:

### Slice [N]: [Slice Name] — [Status: PASS / PARTIAL / BLOCKED]
- **Timestamp:** YYYY-MM-DD HH:MM IST
- **Files Created / Modified:** (bullet list of key files and ~line count)
- **Verification & Test Results:** (exact pytest command, passed/failed counts, key assertion outputs like ₹31,948.50 or PDF byte size, Docker startup check)
- **Errors Encountered & Fixes Applied:** (exact error message/bug -> root cause -> how it was fixed; write "None" if clean)
- **Deviations / Decisions Taken:** (any change from `SPEC.md`, package version notes, or fallback tweaks)
- **Ready for Next Slice:** Yes / No (plus any open questions or risks)