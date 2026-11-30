# Awaaz ChemAI — Build Log

### Slice 1: Core Foundation, Master Data & Deterministic Billing/Stickers — PASS
- **Timestamp:** 2026-11-28 20:33 IST
- **Files Created / Modified:**
  - `requirements.txt` (~9 lines)
  - `.env.example` (~1 line)
  - `app/__init__.py`, `app/models/__init__.py`, `app/services/__init__.py`, `tests/__init__.py` (package markers)
  - `app/config.py` (~50 lines)
  - `app/data/catalogue.json` (~95 lines)
  - `app/data/parties.json` (~45 lines)
  - `app/models/schemas.py` (~90 lines)
  - `app/services/billing.py` (~135 lines)
  - `app/services/stickers.py` (~40 lines)
  - `tests/test_slice1.py` (~160 lines)
- **Verification & Test Results:** `pytest -v tests/test_slice1.py` — 7 passed, 0 failed in 0.13s. Verified missing-`.env` and placeholder-key safety, 6 catalogue items & 5 parties, exact Sharma RO Plant GST math (`₹31,948.50` initial and `₹32,509.00` post-edit to rate `220`), Noida inter-state `IGST` (`₹4,873.50`, grand total `₹31,948.50`), missing-rate resilience, and 6-sticker generation (`BOX 1/4`–`4/4`, `DRUM 1/2`–`2/2`).
- **Errors Encountered & Fixes Applied:** None
- **Deviations / Decisions Taken:** None beyond finalized `SPEC.md` rules (`billing.py` performs all arithmetic in Python `Decimal` with `ROUND_HALF_UP` to 2 decimals and outputs quantized `float` values on Pydantic models; `parties.json` includes sample 15-character GSTINs matching `06`/`09`/`07`/`08` state prefixes).
- **Ready for Next Slice:** Yes — ready for Slice 2 (Hinglish & Gemini order parsers and FastAPI routes).

### Slice 2: Hinglish & Gemini Parsers + FastAPI Endpoints — PASS
- **Timestamp:** 2026-11-28 20:51 IST
- **Files Created / Modified:**
  - `app/services/parser_base.py` (~115 lines)
  - `app/services/parser_local.py` (~535 lines)
  - `app/services/parser_gemini.py` (~180 lines)
  - `app/services/parser_factory.py` (~15 lines)
  - `app/api/__init__.py` (package marker)
  - `app/api/routes.py` (~65 lines)
  - `app/main.py` (~25 lines)
  - `tests/test_slice2.py` (~185 lines)
- **Verification & Test Results:** `pytest -v` — 16 passed, 0 failed in 2.24s (7 Slice 1 + 9 Slice 2 tests). Verified zero-key `/api/health` (`engine_mode="local_fallback"`, `"Local Hinglish Mode (Key not set)"`), `/api/master-data`, full Hinglish order (`₹31,948.50`, 6 stickers), Hindi number words (`char`, `pachis`, `paanch`, `atharah`, `do so das`, `ek so assi`), single-field rate & discount edits (`₹32,509.00`), missing rate detection (`items[0].rate`), `Hindion` ambiguity detection (`["Hindion-7002", "Hindion-7020"]`) + follow-up resolution, `/api/invoice/recalculate`, and mocked Gemini error fallback to `local_fallback`.
- **Errors Encountered & Fixes Applied:** Initial `pytest -v` failed 5 Slice 2 tests (`assert 3 == 2` items) -> `rapidfuzz.fuzz.token_set_ratio` / `WRatio` matched the `"ro"` token in `"Sharma RO Plant"` against `"ro antiscalant"` alias, adding a ghost `Antiscalant` item at index 0 -> replaced with word-boundary alias check + `fuzz.ratio` / `fuzz.token_sort_ratio` / n-gram scoring (`>= 72.0`) and tightened party/chemical clause separation in `app/services/parser_local.py`; re-ran `pytest -v` and all 16 tests passed.
- **Deviations / Decisions Taken:** Installed `rapidfuzz==3.14.6` locally; `GeminiOrderParser` uses `google-genai==3.6.1` (`gemini-2.5-flash`) with `HttpOptions(timeout=8000)` (8s in ms) and automatic per-request fallback to `LocalHinglishParser`.
- **Ready for Next Slice:** Yes — ready for Slice 3 (ReportLab A4 GST Tax Invoice PDF & A4 2-column Dispatch Stickers PDF + export guard).


### Slice 3: ReportLab PDF Export & Zero-Key Docker Packaging — PASS
- **Timestamp:** 2026-11-28 23:10 IST
- **Files Created / Modified:**
  - `app/services/pdf_export.py` (~599 lines)
  - `app/api/routes.py` (~119 lines)
  - `tests/test_slice3.py` (~131 lines)
  - `requirements.txt` (~9 lines)
  - `Dockerfile` (~16 lines)
  - `docker-compose.yml` (~7 lines)
- **Verification & Test Results:**
  - `pytest -v` — 21 passed, 0 failed in 2.53s (7 Slice 1 + 9 Slice 2 + 5 Slice 3 tests). Verified intra-state (`CGST_SGST`) and inter-state (`IGST`) A4 Invoice PDFs, 2-column A4 Dispatch Stickers PDFs (including >8 label pagination), HTTP 400 export guard for empty items and missing/zero rates, and currency rendering guard.
  - Zero-key Docker verification (`dot_env_exists=False`, `GEMINI_API_KEY` unset): `docker compose up --build -d` built `python:3.11-slim` with `fonts-dejavu-core`, started `uvicorn app.main:app --host 0.0.0.0 --port 8000`, and served:
    - `GET http://localhost:8000/api/health` -> `200 OK` (`engine_mode="local_fallback"`, `key_configured=False`, `"Local Hinglish Mode (Key not set)"`)
    - `POST http://localhost:8000/api/voice/process` -> `200 OK` (`grand_total=31948.5`, `gst_mode="CGST_SGST"`)
    - `POST http://localhost:8000/api/export/invoice-pdf` -> `200 OK`, `application/pdf`, `%PDF-` header, `45,657` bytes (using `DejaVuSans` + `₹`)
    - `POST http://localhost:8000/api/export/stickers-pdf` -> `200 OK`, `application/pdf`, `%PDF-` header, `45,922` bytes (2-column cards with drawn Code 128 barcodes)
    - `POST http://localhost:8000/api/export/invoice-pdf` (zero-rate guard check) -> `400 Bad Request` (`"Cannot export PDF: missing or zero rate for Antiscalant."`)
- **Errors Encountered & Fixes Applied:** None in application code or Docker build; installed `reportlab==5.1.2` (`pillow==13.0.0`) locally and Docker Desktop (`29.9.3` / Compose `v5.7.1`) for container verification.
- **Deviations / Decisions Taken:**
  - Currency Rendering Guard registers `DejaVuSans` / `DejaVuSans-Bold` (`fonts-dejavu-core` in Docker) to render `₹` cleanly, and automatically falls back to `Helvetica` + `Rs. ` when DejaVu TTF fonts are absent locally on Windows.
  - `POST /api/export/invoice-pdf` and `POST /api/export/stickers-pdf` accept both `{"invoice_draft": InvoiceDraft}` (matching `/api/invoice/recalculate`) and bare `InvoiceDraft` JSON payloads.
  - `docker-compose.yml` passes `GEMINI_API_KEY=${GEMINI_API_KEY:-}` under `environment:` without `env_file: .env`, matching the zero-`.env` startup requirement.
- **Ready for Next Slice:** Yes — ready for Slice 4 (Google Stitch MCP frontend integration, Web Speech API STT/TTS, inline tap-to-edit, sticker flipper, and PDF download wiring).

### Slice 4: Stitch UI Pull, Frontend Wiring, Micro-Interactions & Zero-Key Docker Verification — PASS
- **Timestamp:** 2026-11-29 11:44 IST
- **Files Created / Modified:**
  - `frontend/index.html` (~467 lines) — pulled locked Stitch screen `66c0c58bbe3846aa86030de9257a1528` with semantic hooks, status pill, 4-demo Try Sample button, Reset button, inline Hinglish text fallback, ambiguity choice bar, inline-editable invoice cells, and sticker flipper
  - `frontend/styles.css` (~235 lines) — concentric emerald mic ripple rings, 5-bar CSS audio equalizer, `fadeSlideIn`, `cellFlash` (1.5s), `missingPulse`, sticker slide transitions, and tactile hover/active states
  - `frontend/app.js` (~1025 lines) — `/api/health` pill check, Web Speech API (`hi-IN` + `en-IN` fallback, Spacebar push-to-talk), TTS `speechSynthesis` with mute toggle, 4-demo Try Sample cycler, inline tap-to-edit (`/api/invoice/recalculate`), ambiguity pill click resolution, sticker switcher, PDF Blob downloads with HTTP 400 amber toast guard, WhatsApp share, and Reset
  - `app/main.py` (~38 lines) — mounted `/static` for `frontend/` and served `frontend/index.html` at `GET /`
  - `tests/test_slice4.py` (~112 lines) — verified `GET /` (`200 OK`, `text/html`, `"Awaaz ChemAI"`), `/static/styles.css`, `/static/app.js`, and all 4 Slice 4 demo & ambiguity resolution flows
  - `.dockerignore` (~10 lines) — prevents local `.env` or caches from being copied into the Docker build context
- **Verification & Test Results:**
  - `pytest -v` — 23 passed, 0 failed in 6.48s (7 Slice 1 + 9 Slice 2 + 5 Slice 3 + 2 Slice 4 tests).
  - `node --check frontend/app.js` — exited with code 0.
  - Zero-key Docker verification (`--env-file` empty so `GEMINI_API_KEY` is unset, `.dockerignore` excluding `.env`): `docker compose up --build -d` rebuilt `awaaz-chemai-awaaz-chemai:latest`, started `awaaz-chemai-awaaz-chemai-1` on port `8000`, and served:
    - `GET http://localhost:8000/` -> `200 OK`, `text/html`, `29,612` bytes containing `Awaaz ChemAI`
    - `GET http://localhost:8000/static/app.js` & `/static/styles.css` -> `200 OK`
    - `GET http://localhost:8000/api/health` -> `200 OK` (`engine_mode="local_fallback"`, `key_configured=False`, `"Local Hinglish Mode (Key not set)"`)
    - `POST /api/voice/process` Demo 1 -> `grand_total=31948.5`, `6` stickers; Demo 2 -> `grand_total=32509.0`; Demo 3 -> `missing_fields=["items[0].rate"]`; Demo 4 -> `gst_mode="IGST"`, `ambiguities=["Hindion-7002", "Hindion-7020"]` resolved cleanly to `Hindion-7020`
    - `POST /api/export/invoice-pdf` (`45,652` bytes) & `POST /api/export/stickers-pdf` (`45,922` bytes) -> `200 OK`, `%PDF-` streams; Demo 3 missing-rate export -> `400 Bad Request` (`"Cannot export PDF: missing or zero rate for Antiscalant."`)
- **Errors Encountered & Fixes Applied:**
  - `docker` was not in the default PowerShell `PATH` -> resolved via `C:\Program Files\Docker\Docker\resources\bin\docker.exe`.
  - Local `.env` present in workspace caused Docker Compose `${GEMINI_API_KEY:-}` interpolation to pick up the local key even when `$env:GEMINI_API_KEY=""` -> added `.dockerignore` (excluding `.env` from build context) and verified zero-key container startup using an empty `--env-file` without touching the user's local `.env`.
  - Chrome DevTools remote debugging was not enabled on the host (`DevToolsActivePort` ENOENT), so automated Chrome UI clicking did not run; all HTML/CSS/JS endpoints, syntax, and end-to-end API flows were verified via `pytest`, `node --check`, and live HTTP checks against `http://localhost:8000`.
- **Deviations / Decisions Taken:**
  - Kept PDF export buttons clickable when rates are missing (paired with a `"Missing rate — tap or speak rate before PDF export"` hint) so clicking triggers the backend HTTP 400 export guard and surfaces the exact error message in an amber toast.
  - Kept `SAMPLE_COMMANDS` in `app/services/parser_base.py` at 3 items (preserving Slice 2 API contract test) while putting the full 4-demo cycle in `frontend/app.js`.
- **Ready for Next Slice:** Yes — Slice 4 complete (end-to-end prototype ready).

### Slice 4.1: Voice STT/Indian Hindi TTS & Gemini Pickup Fixes — PASS
- **Timestamp:** 2026-11-29 12:53 IST
- **Files Created / Modified:**
  - `requirements.txt` (~10 lines) — added `edge-tts>=6.1.0`
  - `app/config.py` (~50 lines) — strips surrounding quotes and whitespace from `GEMINI_API_KEY`
  - `app/models/schemas.py` (~107 lines) — added `spoken_reply_hi` & `fallback_reason` to `VoiceResponse`, and added `TTSRequest`
  - `app/services/parser_base.py` (~192 lines) — added `_format_inr_hi` and `build_spoken_reply_hi` for natural Devanagari Hindi spoken replies while preserving Hinglish `spoken_reply`
  - `app/services/parser_gemini.py` (~316 lines) — configured `gemini-3.5-flash-lite` primary with automatic `gemini-3.6-flash` -> `gemini-3.5-flash` -> `gemini-3.8-flash` fallback on `404`/`503`/`429` and `12000ms` deadline, added custom/new party preservation & word-boundary/ratio party matching (`>= 82.0` so custom names like `"Gupta Water Works"` don't false-match `"Verma Water Works"`), ambiguity resolution on edits, Devanagari/Wispr Flow prompt rules, and sanitized runtime error logging (`get_last_gemini_error()` + `fallback_reason`)
  - `app/api/routes.py` (~163 lines) — added `POST /api/tts` (`edge-tts`, `hi-IN-SwaraNeural`, `7.0s` timeout, clean `HTTP 503` offline fallback) and `last_error` in `GET /api/health`
  - `frontend/index.html` (~471 lines) — fixed `Discount ( 0% ):` inline spacing, added `hi-IN` / `en-IN` STT language toggle, inline SVG favicon (eliminating `/favicon.ico` 404), centered sticker barcode text, and clean export footer stacking
  - `frontend/app.js` (~1310 lines) — reliable Mic Start/Stop toggle, 400ms `keyup` delay on Spacebar push-to-talk, live interim preview + fallback, visible `SpeechRecognition` error surfacing in UI/toast, `/api/tts` neural playback with strict `hi-IN` / `en-IN` `speechSynthesis` fallback (never defaulting silently to `en-US`), synced summary banner on inline edits, and transcript revert on `no-speech`
  - `tests/test_slice4_1.py` (~143 lines) — verified quote stripping, Devanagari `spoken_reply_hi`, `/api/tts` success & `503` offline fallback, custom party & ambiguity handling in Gemini, and sanitized `fallback_reason`
- **Verification & Test Results:**
  - `pytest -v` — **28 passed, 0 failed** in 30.31s (Slices 1–4 + 5 Slice 4.1 tests).
  - **Zero-Key Docker Mode** (`--env-file` empty): `GET /api/health` → `200 OK` (`key_configured=False`, `"Local Hinglish Mode (Key not set)"`), `POST /api/tts` → `200 OK`, `audio/mpeg`, `21,312` bytes.
  - **Standard `.env` Docker Mode** (`docker compose up --build -d`): `GET /api/health` → `200 OK` (`key_configured=True`, `"Gemini Structured Mode active"`). Live `POST /api/voice/process` succeeded via `gemini-3.5-flash-lite` (`engine_mode="gemini"`, `fallback_reason=None`) for both Sharma RO Plant (`grand_total=31948.5`) and custom free-form Hinglish party `"Gupta Water Works Bhiwadi"` (`party="Gupta Water Works"`, `grand_total=16372.5`).
  - **Live Chrome DevTools Verification:** Confirmed `0` JS/console errors, `0` `/favicon.ico` 404s, non-overlapping `Discount ( 0% ):` spacing, centered barcode label, synced banner on inline Discount edit (`₹30,267.00` ↔ `₹31,948.50`), `POST /api/tts` `200` audio playback, clean `no-speech` transcript revert, and all 4 Try Sample demos + Reset.
- **Errors Encountered & Fixes Applied:**
  - `POST /api/tts` initially timed out at `4.5s` on cold container startup -> bumped timeout to `7.0s` (`200 OK`, `21,312` bytes MP3 verified).
  - Live Gemini diagnostics surfaced `404 NOT_FOUND` on `gemini-2.5-flash`, `400 INVALID_ARGUMENT` (`Minimum allowed deadline is 10s`) on `8000ms` timeout, `503 UNAVAILABLE` high-demand on `gemini-3.8-flash`, and a `token_set_ratio` false match (`"Gupta Water Works"` -> `"Verma Water Works"`) -> switched to `gemini-3.5-flash-lite` -> `gemini-3.6-flash` fallback chain with `12000ms` deadline and tightened `_resolve_party` (`fuzz.ratio` / `token_sort_ratio >= 82.0`); re-verified live `engine_mode="gemini"` on both cases.
  - Chrome QA spotted missing `/favicon.ico` (404), stale `"Listening..."` header after `no-speech`, stale summary banner after inline discount edit, and left-aligned barcode serial -> all 4 fixed and re-verified in Chrome.
- **Deviations / Decisions Taken:** None beyond Slice 4.1 requirements.
- **Ready for Next Slice:** Yes — Slice 4.1 complete; prototype verified end-to-end in Chrome and Docker.

### Slice 4.2: Multimodal Gemini Audio STT, Continuous Capture & Spacebar Scroll Fix — PASS
- **Timestamp:** 2026-11-29 13:48 IST
- **Files Created / Modified:**
  - `requirements.txt` (~11 lines) — added `python-multipart>=0.0.9`
  - `app/models/schemas.py` (~108 lines) — added `transcript: str | None = None` to `VoiceResponse`
  - `app/services/parser_base.py` (~194 lines) — forwarded `transcript` through `finalize_voice_response`
  - `app/services/parser_gemini.py` (~419 lines) — added `_GeminiParsedAudioOrder`, shared `_build_prompt` & `_generate_with_fallback` helpers (`gemini-3.5-flash-lite` -> `gemini-3.6-flash` -> `gemini-3.5-flash` -> `gemini-3.8-flash`), and `parse_audio(audio_bytes, mime_type, current_draft)` with `AUDIO_TIMEOUT_MS = 30000` using `types.Part.from_bytes` to return both clean verbatim `transcript` and catalogue-grounded order JSON
  - `app/services/parser_local.py` (~655 lines) — added `_match_hindion_variant` and `_extract_hindion_code_candidates` using `rapidfuzz.fuzz.ratio` against `7002`/`7020` so near-miss codes (`7200`, `70020`, `702`, `Hindi on 7002`) map cleanly or trigger `["Hindion-7002", "Hindion-7020"]` ambiguity without dropping items or leaking codes into `quantity`
  - `app/api/routes.py` (~197 lines) — added `POST /api/voice/audio` (`multipart/form-data`: `audio` + `current_draft` JSON string) with HTTP `503` zero-key guard and HTTP `400` empty-audio / malformed-draft guards
  - `frontend/app.js` (~1576 lines) — fixed `keydown` (including `e.repeat`) & `keyup` Spacebar `e.preventDefault()` outside editable fields so holding Spacebar never scrolls the page; switched Web Speech API fallback to `continuous = true` + `interimResults = true` with pause-resilient buffer accumulation until explicit release/stop; added `MediaRecorder` (`audio/webm` with fallback) capture when `key_configured === true` posting to `POST /api/voice/audio` -> rendering `transcript`, updating invoice/stickers, and playing `/api/tts`
  - `tests/test_slice4_2.py` (~135 lines) — verified zero-key `503` guard, `400` validation guards, mocked Gemini multimodal `POST /api/voice/audio`, and local parser near-miss `Hindion 7200` / `70020` / `702` / `Hindi on 7002` handling
- **Verification & Test Results:**
  - `node --check frontend/app.js` — exited with code 0.
  - `pytest -v` — **32 passed, 0 failed** in 29.31s (Slices 1–4.1 + 4 Slice 4.2 tests).
  - **Zero-Key Docker Mode** (`--env-file` empty): `GET /api/health` → `200 OK` (`key_configured=False`, `engine_mode="local_fallback"`), `POST /api/voice/audio` → `503` (`"Gemini API key not configured; use Web Speech API fallback."`), `POST /api/voice/process` (`"Sharma RO Plant, 2 drum Hindion 7200 25kg rate 210"`) → `200 OK` with `["Hindion-7002", "Hindion-7020"]` ambiguity choice, and `/static/app.js` verified serving `continuous = true` + `/api/voice/audio`.
  - **Standard `.env` Docker Mode** (`docker compose up --build -d`): `GET /api/health` → `200 OK` (`key_configured=True`, `engine_mode="gemini"`, `last_error=None`). Live `POST /api/voice/audio` using spoken MP3 audio from `POST /api/tts` succeeded via `gemini-3.5-flash-lite` (`200 OK` in `23.30s`, `engine_mode="gemini"`, `party="Sharma RO Plant"`, `item="Hindion-7020"`, `grand_total=12390.0`).
- **Errors Encountered & Fixes Applied:**
  - Initial live `POST /api/voice/audio` test timed out at `12000ms` (`ReadTimeout: The read operation timed out`) -> added `AUDIO_TIMEOUT_MS = 30000` for multimodal audio in `GeminiOrderParser.parse_audio`; rebuilt Docker and verified `200 OK` via `gemini-3.5-flash-lite`.
- **Deviations / Decisions Taken:** None beyond Slice 4.2 requirements.
- **Ready for Next Slice:** Yes — Slice 4.2 complete; all 32 tests and both Docker modes verified.

### Slice 4.3: Weight/Pack Disambiguation, Voice Item Removal & Catalogue Rate Lookup — PASS
- **Timestamp:** 2026-11-29 14:27 IST
- **Files Created / Modified:**
  - `app/data/catalogue.json` — added `default_rate` (`Antiscalant: 180`, `Polyelectrolyte: 240`, `Hydrogen Peroxide: 65`, `pH Correction Chemical: 95`, `Hindion-7002: 210`, `Hindion-7020: 225`) and `"indian"` / `"indian 7002"` / `"indian 7020"` phonetic aliases
  - `app/services/parser_base.py` — added `resolve_weight_vs_containers`, `build_rate_inquiry_replies`, `build_item_removal_replies`, and standard-rate hints inside missing-rate Hinglish & Devanagari Hindi spoken prompts
  - `app/services/parser_local.py` — distinguished weight-only orders (`50 kg` -> `2 x 25 kg`, `30 kg` -> `1 x 30 kg`) from explicit container counts (`4 dabbe 25 kg`), added `\bindian\b` phonetic matching, added voice item removal (`"hata do"`, `"remove kar do"`, `"delete karo"`, `"nahi chahiye"`), added non-destructive rate inquiry (`"ka rate kya hai?"`, `"kitne ka hai?"`, `"ka price batao"`), and added on-demand standard rate application (`"standard rate laga do"`, `"default rate pe add karo"`)
  - `app/services/parser_gemini.py` — added `total_weight`, `use_default_rate`, `apply_default_rate`, `remove_items`, and `remove_item` / `rate_inquiry` intents to structured Gemini schemas & prompts plus deterministic weight-vs-container guards
  - `frontend/index.html` & `frontend/app.js` — added a subtle `×` remove button per invoice row (`invoice-row-remove-btn`) wired to `POST /api/invoice/recalculate` (`recalculateDraft`), with clean empty-state & ambiguity syncing
  - `tests/test_slice4_3.py` — added 6 verification tests covering weight-vs-container math, `"Indian 7002"` phonetic matching, voice item removal, non-destructive rate inquiries, standard-rate application, missing-rate hints, and UI row-delete markup
- **Verification & Test Results:**
  - `node --check frontend/app.js` — exited with code 0.
  - `pytest -v` — **38 passed, 0 failed** in 21.54s (32 existing tests across Slices 1–4.2 + 6 Slice 4.3 tests).
  - **Standard `.env` Docker Mode** (`docker compose up --build -d`): `GET /api/health` → `200 OK` (`engine_mode="gemini"`, `key_configured=True`, `last_error=None`), `GET /api/master-data` verified all 6 `default_rate` entries, `GET /` & `/static/app.js` verified row-remove UI hooks, and live Gemini `POST /api/voice/process` verified `"Sharma RO Plant, Indian 7002 50 kg rate 210"` → `Hindion-7002` (`2 × 25 kg = 50 kg`, `2` stickers), non-destructive `"Polyelectrolyte ka rate kya hai?"` (`₹240/kg`), `"2 drum Polyelectrolyte default rate pe add karo"` (`grand_total=26550.0`), and `"Polyelectrolyte hata do"` (`grand_total=12390.0`, `2` stickers).
  - **Zero-Key Docker Mode** (`awaaz-chemai-awaaz-chemai:latest` with `GEMINI_API_KEY=""`): `GET /api/health` → `200 OK` (`engine_mode="local_fallback"`, `key_configured=False`), and `POST /api/voice/process` verified `"Indian 7002 50 kg"` (`2 × 25 kg`), non-destructive rate inquiry (`₹240`), missing-rate standard-rate hint (`₹240`), `"standard rate laga do"` (`grand_total=14160.0`), and `"Polyelectrolyte hata do"` (`[]` items, `[]` stickers).
- **Errors Encountered & Fixes Applied:** Initial `docker compose up --build -d` failed credential lookup because `C:\Program Files\Docker\Docker\resources\bin` was not on `PATH` (`docker-credential-desktop` missing); prepended Docker's bin directory to `PATH` and rebuilt cleanly.
- **Deviations / Decisions Taken:** None beyond Slice 4.3 requirements.
- **Ready for Next Slice:** Yes — Slice 4.3 complete; all 38 tests and both Docker modes verified.

### Slice 4.4: Branded Launch Intro & Multi-Stage Processing Animations — PASS
- **Timestamp:** 2026-11-29 14:55 IST
- **Files Created / Modified:**
  - `frontend/index.html` — added `#launch-splash` light-glass intro overlay (`#splash-logo-badge`, `#splash-title`, `#splash-tagline` *"Aapki Awaaz, Hamara Kaam"*), `#header-logo-anchor` / `#header-logo-icon` glide target, `#main-workspace` entrance wrapper, `#processing-stepper` 3-stage progress strip, `#speaking-badge` inside `#ai-reply-banner`, and `#invoice-card` / `#stickers-card` shimmer targets
  - `frontend/styles.css` — added `#launch-splash` `#F8FAFC` radial emerald light-glass styling, `splashIconSpinIn` + `splashPulseGlow` + `splashTitleRise` + `splashTaglineReveal`/`taglineShimmer` keyframes, glide/fade transitions, `.proc-spinner` / `.proc-wave` / `.proc-step-dot` styles, `.card-processing-shimmer.is-processing::after` sweep overlay, `.speaking-wave` emerald soundwave bars, and `@media (prefers-reduced-motion: reduce)` fallbacks
  - `frontend/app.js` — added `initLaunchSplash()` (~1.45s hold + smooth `getBoundingClientRect()` glide to top-left header logo + click-anywhere/`Escape` immediate skip + `prefers-reduced-motion` immediate dismissal), `startProcessingFeedback()` / `stopProcessingFeedback()` (`PROCESSING_STAGES` at `0s` / `1.5s` / `3.5s`, duplicate mic/submit/sample tap guards, immediate timer cleanup on response or `resetAll`), and `setSpeakingUi()` synced tightly to `/api/tts` `Audio` playback and `SpeechSynthesisUtterance` fallback events
- **Verification & Test Results:**
  - `node --check frontend/app.js` — exited with code 0.
  - `pytest -v` — **38 passed, 0 failed** in 27.56s (all existing Slices 1–4.3 tests unchanged and passing).
  - **Docker Rebuild & Live Chrome Verification** (`docker compose up --build -d` at `http://localhost:8000/`):
    - Initial load showed `#launch-splash` (`"Awaaz ChemAI"`, `"Aapki Awaaz, Hamara Kaam"`), auto-exited at `1.57s` (`is-exiting`) and hid (`hidden`) at `~2.05s` post-`DOMContentLoaded`; reload + click dismissed `#launch-splash` immediately (`~265ms`).
    - Triggered `Try Sample (1/4)`: `#processing-stepper` cycled through all 3 stages (`"Order samajh rahe hain..."` -> `"GST aur box stickers calculate ho rahe hain..."` -> `"Hindi voice response taiyaar ho raha hai..."`) and cleared immediately when `Sharma RO Plant` (`₹31,948.50`, `6 Labels Ready`) rendered.
    - `POST /api/tts` returned `200`; `#speaking-badge` (`"Speaking..."`) appeared during playback and hid cleanly on audio end.
    - Browser console errors: **0**; uncaught page errors: **0**; HTTP 4xx/5xx requests: **0**.
- **Errors Encountered & Fixes Applied:** None.
- **Deviations / Decisions Taken:** None beyond Slice 4.4 requirements.
- **Ready for Next Slice:** Yes — Slice 4.4 complete; prototype UI/UX polish verified end-to-end.

### Slice 4.5: SQLite Invoice History & Filter Drawer — PASS
- **Timestamp:** 2026-11-29 16:12 IST
- **Files Created / Modified:**
  - `app/services/history_db.py` — built-in `sqlite3` persistence targeting `data/invoices.db` (overridable via `DB_PATH`, auto-creating parent directory), `invoices` table + indexes, `init_db`, idempotent UPSERT `save_invoice`, case-insensitive/date-range `list_invoices`, `get_invoice` (returning `InvoiceDraft` + `stickers` + `metadata`), `delete_invoice`, and sequential `get_next_invoice_number` (`INV-YYYY-001`, `002`, ...)
  - `app/main.py` — added FastAPI `lifespan` calling `init_db()` on startup
  - `app/api/routes.py` — added `POST /api/invoices/save` (non-empty items guard), `GET /api/invoices` (`q`, `party`, `date_from`, `date_to`), `GET /api/invoices/next-number`, `GET /api/invoices/{invoice_number}`, `DELETE /api/invoices/{invoice_number}`, and auto-save hooks on `POST /api/export/invoice-pdf` and `POST /api/export/stickers-pdf`
  - `app/services/parser_local.py` & `app/services/parser_gemini.py` — preserved pre-assigned sequential `current_draft.invoice_number` when starting a new order after Reset
  - `frontend/index.html`, `frontend/styles.css`, `frontend/app.js` — added header `"History (N)"` button (`#history-btn`), right-side slide-over drawer (`#history-drawer`) with debounced search (`q`), `From`/`To` date filters, Clear button, invoice cards (`Load`, `PDF`, `×`), WhatsApp auto-save (`POST /api/invoices/save`), PDF download history refresh, and sequential `/api/invoices/next-number` fetch on startup & `Reset`
  - `.dockerignore` — added `data/` to keep local databases out of Docker image builds
  - `tests/conftest.py` & `tests/test_slice4_5.py` — isolated default test `DB_PATH` and added 6 verification tests covering save/upsert, company/invoice/date-range filters, PDF/stickers auto-save & export guard, reload/delete roundtrip, sequential numbering across parsers, and UI markup/JS hooks
- **Verification & Test Results:**
  - `node --check frontend/app.js` — exited with code 0.
  - `pytest -v` — **44 passed, 0 failed** in 43.62s (38 existing tests across Slices 1–4.4 + 6 Slice 4.5 tests).
  - **Standard `.env` Docker Mode** (`docker compose up --build -d`): `GET /api/health` -> `200 OK` (`engine_mode="gemini"`, `key_configured=True`), `GET /api/invoices/next-number` -> `INV-2026-001`, `POST /api/voice/process` (`Sharma RO Plant`, `grand_total=31948.5`), `POST /api/export/invoice-pdf` -> `200 OK` (`45,657` bytes, `0.040s`) auto-saved invoice, `GET /api/invoices?q=Sharma` -> `count=1`, `GET /api/invoices/next-number` -> `INV-2026-002`, `GET /api/invoices/INV-2026-001` -> `6` stickers, `DELETE /api/invoices/INV-2026-001` -> `200 OK`.
  - **Zero-Key Docker Mode** (`GEMINI_API_KEY=""`): `GET /api/health` -> `200 OK` (`engine_mode="local_fallback"`, `key_configured=False`), `POST /api/voice/process` (`Apex Utilities Noida`, `grand_total=13275.0`), `POST /api/export/stickers-pdf` -> `200 OK` (`44,699` bytes) auto-saved invoice, `GET /api/invoices?q=Apex` -> `count=1`, `GET /api/invoices/next-number` -> `INV-2026-002`.
  - **Live Browser Verification** (`http://localhost:8000/`): Verified `History (0)` -> WhatsApp auto-save (`POST /api/invoices/save` `200`) -> `History (1)` -> drawer open/close (zero `aria-hidden` focus warnings) -> search (`Sharma` match, `Nomatch` empty state, `Clear`) -> `Reset` advancing to `#INV-2026-002` -> `Load` restoring `#INV-2026-001` (`₹31,948.50`) -> delete `×` restoring `History (0)`. Note: `POST /api/export/invoice-pdf` returned `200 OK` on uvicorn in Docker logs while the headless Chrome DevTools sandbox closed the attachment fetch with `net::ERR_CONNECTION_RESET`.
- **Errors Encountered & Fixes Applied:**
  - Live Chrome QA flagged `Blocked aria-hidden on an element because its descendant retained focus` on `#history-close-btn` when closing the drawer -> updated `closeHistoryDrawer()` in `frontend/app.js` to restore focus to `#history-btn` before setting `aria-hidden="true"`, and delayed `URL.revokeObjectURL()` by `1000ms` for Blob downloads; re-ran `node --check`, `pytest -v` (44 passed), Docker rebuild, and browser QA confirming the warning was eliminated.
- **Deviations / Decisions Taken:** Added `tests/conftest.py` session `DB_PATH` isolation so existing Slice 3/4 PDF export tests never pollute `data/invoices.db`.
- **Ready for Next Slice:** Yes — Slice 4.5 complete and verified across pytest, Docker, and live browser flows.
