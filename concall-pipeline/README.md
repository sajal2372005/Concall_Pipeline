# Concall Intelligence Pipeline

A real-time, end-to-end Python pipeline that monitors NSE and BSE corporate announcements for quarterly earnings conference call ("concall") transcripts, extracts clean text from raw PDFs, generates faithful, schema-validated AI summaries using Google Gemini, and streams them live to a web dashboard and downstream WebSocket subscribers.

---

## Architecture

```text
[ 1. WATCH & INGEST ] ──▶ [ 2. EXTRACT ] ──▶ [ 3. SUMMARIZE ] ──▶ [ 4. SERVE & STREAM ]
  NSE & BSE scrapers       PyMuPDF layout     Gemini Map-Reduce     FastAPI + SQLite +
  (curl_cffi + SHA-256     text extraction    + Pydantic JSON       WebSocket broadcast
   cross-exchange dedup)   & noise stripping  + Markdown renderer   + Live Research UI
```

### Modular Breakdown
* **`ingest/`** — Async NSE & BSE clients (`curl_cffi` with Chrome TLS impersonation) and a continuous background watcher (`ConcallWatcher`) with exponential backoff, polite rate limiting, audio-only filing detection, and dual-layer deduplication.
* **`extract/`** — Layout-aware PDF parser (`PyMuPDF`) that preserves multi-column reading order (`sort=True`), strips repeated page headers/footers and page numbers, flags scanned/image-only PDFs, and filters out short 1-page intimation notices.
* **`summarize/`** — Grounded Gemini summarizer (`google-genai`) with Pydantic-enforced Structured Outputs, automatic **Map-Reduce chunking** for long 15–40+ page transcripts, and a deterministic Markdown renderer.
* **`serve/`** — FastAPI server providing a REST API (`/api/summaries`), on-demand backfill endpoint (`POST /api/backfill`), a live WebSocket stream (`/ws/summaries`), and an editorial research dashboard (`/`).

---

## Target Companies Covered

Six NSE/BSE-listed companies across five sectors:

| Company | NSE Symbol | BSE Scrip Code | Sector |
| :--- | :--- | :--- | :--- |
| Tata Consultancy Services Ltd | `TCS` | `532540` | IT |
| Infosys Ltd | `INFY` | `500209` | IT |
| HDFC Bank Ltd | `HDFCBANK` | `500180` | Banking |
| Tata Motors Ltd | `TATAMOTORS` | `500570` | Auto |
| Sun Pharmaceutical Industries Ltd | `SUNPHARMA` | `524715` | Pharma |
| Reliance Industries Ltd | `RELIANCE` | `500325` | Energy / Conglomerate |

---

## Quick Start (One Command)

### Prerequisites
* Python 3.10+ (or Docker)
* A free Google Gemini API key from [Google AI Studio](https://aistudio.google.com)

### 1. Configure Environment
```bash
cp .env.example .env
```
Edit `.env` and set your `GEMINI_API_KEY` (and optionally adjust `GEMINI_MODEL`, `POLL_INTERVAL_SECONDS`, or `BACKFILL_DAYS`).

### 2. Run Locally
```bash
pip install -r requirements.txt
python main.py
```

### Or Run with Docker
```bash
docker compose up --build
```

Once running:
* **Live UI:** `http://localhost:8000`
* **REST API:** `GET http://localhost:8000/api/summaries`
* **On-Demand Backfill:** `POST http://localhost:8000/api/backfill?days=90`
* **WebSocket Stream:** `ws://localhost:8000/ws/summaries`

On startup, the watcher automatically runs a backfill pass for the latest quarter (`BACKFILL_DAYS=90`), then continuously polls NSE and BSE every `POLL_INTERVAL_SECONDS` (default 300s) for new filings.

---

## Sample Outputs

Sample artifacts (raw downloaded PDFs, validated `.json` files, and rendered `.md` summaries) for processed companies are stored in:
* `data/pdfs/` — Cached raw exchange PDFs
* `data/outputs/` — Generated `<SYMBOL>_<QUARTER>_<HASH>.json` and `.md` pairs

---

## Key Design Decisions & Trade-offs

1. **Bypassing Exchange WAFs (`curl_cffi` vs `httpx`/`requests`)**
   * Standard Python HTTP clients received `403 Forbidden` from BSE/NSE's Akamai edge protection despite valid browser headers. Switching to `curl_cffi` (`AsyncSession(impersonate="chrome")`) replicates a real browser TLS/HTTP2 fingerprint without the overhead of headless Playwright/Selenium.
2. **Cross-Exchange Deduplication (URL Key + PDF SHA-256)**
   * Companies file the exact same transcript PDF on both NSE and BSE under different URLs and timestamps. Hashing the downloaded PDF bytes (SHA-256) and storing both keys in SQLite guarantees a transcript is only summarized and broadcast once.
3. **Long-Context & Anti-Hallucination Strategy**
   * Concall transcripts frequently span 15–40+ pages. Rather than blindly stuffing everything into a single prompt, transcripts exceeding ~35,000 characters are split on paragraph boundaries and processed via **Map-Reduce**: each chunk is distilled into strictly grounded factual notes at low temperature (`0.1`), then synthesized into the final Pydantic-validated JSON schema.
   * System instructions explicitly forbid inventing metrics or guidance; missing sections return empty lists.
4. **Schema Improvement**
   * Added a `management_tone` field (`Bullish`, `Cautiously Optimistic`, `Neutral`, or `Defensive`) to the base schema to give analysts an immediate sentiment read alongside the 20-second TL;DR.
5. **Single-Process Async Architecture**
   * Running the polling watcher as an `asyncio` background task inside FastAPI's `lifespan` context keeps deployment to one command (`python main.py`) with zero external broker setup (no Redis/Celery required for the prototype).

---

## Known Limitations & Rough Edges

* **Non-Transcript Filings Slipping Through:** Some investor presentations or press releases filed under *"Analyst / Institutional Investor Meet"* exceed the 1,500-character length filter and get summarized even when they aren't full Q&A transcripts (showing `Not specified` for quarter). Requiring `"transcript"` in the subject or a higher page/speaker-turn threshold would tighten precision.
* **Scanned / Image-Only PDFs:** The extractor detects scanned PDFs (`num_pages >= 3` and `< 300` chars) and skips them cleanly, but does not yet run an OCR pass (`pytesseract` / Vision LLM) on them.
* **Polling Latency:** Because NSE and BSE do not offer push webhooks, detection is polling-based (every 5 minutes by default) to stay respectful of exchange rate limits.
* **XBRL Metadata Parsing:** Currently relies on exchange JSON announcement metadata + LLM extraction for quarter/date rather than parsing the companion XBRL XML attachment directly.

---

## What I'd Do With More Time

* **Strict Transcript Classifier:** Add a lightweight pre-check (or XBRL category parser) to distinguish actual earnings transcripts from investor meet schedules and slide decks before invoking the LLM.
* **OCR Fallback:** Integrate `pytesseract` or Gemini's native PDF/multimodal ingestion for scanned transcripts.
* **Horizontal Scaling:** Decouple ingestion, summarization, and WebSocket fan-out using **Redis Pub/Sub** (or Kafka) and **PostgreSQL** so multiple workers can process filings concurrently during peak earnings weeks.
* **Speaker Diarization & Citations:** Attach exact page numbers or speaker quotes to every extracted claim in the JSON schema so analysts can click a metric and jump straight to the source page in the PDF.
