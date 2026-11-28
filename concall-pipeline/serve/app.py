import asyncio
import json
import logging
from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse
from config import OUTPUT_DIR
from database import init_db, list_summaries, save_filing
from extract.pdf_parser import extract_transcript_text
from ingest.watcher import ConcallWatcher
from summarize.llm_client import GeminiSummarizer
from summarize.renderer import render_markdown

logger = logging.getLogger(__name__)


class ConnectionManager:
    def __init__(self) -> None:
        self.active: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        await ws.accept()
        self.active.append(ws)

    def disconnect(self, ws: WebSocket) -> None:
        if ws in self.active:
            self.active.remove(ws)

    async def broadcast(self, payload: dict) -> None:
        dead = []
        for ws in self.active:
            try:
                await ws.send_json(payload)
            except Exception:
                dead.append(ws)
        for ws in dead:
            self.disconnect(ws)


manager = ConnectionManager()
summarizer = GeminiSummarizer()
watcher: ConcallWatcher | None = None


async def process_transcript(payload: dict) -> None:
    """Stages 2 -> 3 -> 4 pipeline callback triggered by the real-time watcher."""
    symbol = payload["nse_symbol"]
    logger.info("Extracting PDF for %s...", symbol)
    text, meta = await asyncio.to_thread(extract_transcript_text, payload["pdf_path"])

    if meta["is_likely_scanned"]:
        logger.warning("Skipping %s: PDF appears to be scanned/image-only.", symbol)
        return
    if meta["is_too_short_for_transcript"]:
        logger.info("Skipping %s: PDF too short (%d chars), likely a 1-page intimation.", symbol, meta["char_count"])
        return

    logger.info("Summarizing %s (%d pages, %d chars) with Gemini...", symbol, meta["num_pages"], meta["char_count"])
    summary = await summarizer.summarize(
        text,
        metadata={
            "company": payload["company"],
            "scrip_code": payload["scrip_code"],
            "nse_symbol": symbol,
            "call_date": payload["filing_date"],
            "source": payload["source"],
            "source_url": payload["source_url"],
        },
    )

    summary_dict = summary.model_dump()
    summary_md = render_markdown(summary)

    # Save JSON and Markdown files to data/outputs/
    stem = f"{symbol}_{summary.quarter.replace(' ', '_')}_{payload['pdf_hash'][:6]}"
    (OUTPUT_DIR / f"{stem}.json").write_text(json.dumps(summary_dict, indent=2), encoding="utf-8")
    (OUTPUT_DIR / f"{stem}.md").write_text(summary_md, encoding="utf-8")

    # Persist to SQLite
    save_filing(
        dedup_key=payload["dedup_key"],
        pdf_hash=payload["pdf_hash"],
        pdf_path=payload["pdf_path"],
        company=payload["company"],
        nse_symbol=symbol,
        scrip_code=payload["scrip_code"],
        source=payload["source"],
        source_url=payload["source_url"],
        filing_date=payload["filing_date"],
        subject=payload["subject"],
        status="completed",
        summary_json=summary_dict,
        summary_md=summary_md,
    )

    # Broadcast real-time event to all WebSocket subscribers
    await manager.broadcast({
        "event": "new_summary",
        "company": payload["company"],
        "nse_symbol": symbol,
        "filing_date": payload["filing_date"],
        "summary_json": summary_dict,
        "summary_md": summary_md,
    })
    logger.info("Published and streamed summary for %s (%s)", symbol, summary.quarter)


@asynccontextmanager
async def lifespan(app: FastAPI):
    global watcher
    init_db()
    watcher = ConcallWatcher(on_new_transcript=process_transcript)
    task = asyncio.create_task(watcher.run_forever())
    yield
    await watcher.stop()
    task.cancel()


app = FastAPI(title="Finosauras Concall Intelligence Pipeline", lifespan=lifespan)


@app.get("/", response_class=HTMLResponse)
async def index():
    html_path = Path(__file__).parent / "static" / "index.html"
    return HTMLResponse(html_path.read_text(encoding="utf-8"))


@app.get("/api/summaries")
async def get_summaries():
    return {"items": list_summaries()}


@app.post("/api/backfill")
async def trigger_backfill(days: int = 90):
    if watcher:
        asyncio.create_task(watcher.poll_once(days_back=days))
    return {"status": "backfill_started", "days": days}


@app.websocket("/ws/summaries")
async def ws_summaries(ws: WebSocket):
    await manager.connect(ws)
    try:
        while True:
            await ws.receive_text()  # Keep connection alive
    except WebSocketDisconnect:
        manager.disconnect(ws)