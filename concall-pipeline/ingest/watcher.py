import asyncio
import hashlib
import logging
from typing import Awaitable, Callable
from config import TARGET_COMPANIES, PDF_DIR, POLL_INTERVAL_SECONDS, BACKFILL_DAYS
from database import is_already_processed, save_filing
from ingest.nse_client import NSEClient
from ingest.bse_client import BSEClient

logger = logging.getLogger(__name__)


class ConcallWatcher:
    def __init__(
        self,
        on_new_transcript: Callable[[dict], Awaitable[None]],
    ) -> None:
        self.nse = NSEClient()
        self.bse = BSEClient()
        self.on_new_transcript = on_new_transcript
        self._running = False

    async def run_forever(self) -> None:
        self._running = True
        logger.info("Starting real-time Concall Watcher (poll interval: %ss)", POLL_INTERVAL_SECONDS)

        # Initial backfill pass for the latest quarter
        await self.poll_once(days_back=BACKFILL_DAYS)

        while self._running:
            await asyncio.sleep(POLL_INTERVAL_SECONDS)
            await self.poll_once(days_back=3)

    async def poll_once(self, days_back: int = 3) -> None:
        logger.info("Polling NSE & BSE for concall filings (last %d days)...", days_back)

        for company in TARGET_COMPANIES:
            nse_filings = await self.nse.fetch_concalls(company["nse_symbol"], days_back=days_back)
            await asyncio.sleep(0.8)  # Be respectful to NSE rate limits
            bse_filings = await self.bse.fetch_concalls(company["bse_code"], days_back=days_back)
            await asyncio.sleep(0.5)

            # Process latest filings first (limit to 2 per company during backfill to avoid API spam)
            combined = (nse_filings + bse_filings)[:2] if days_back > 7 else (nse_filings + bse_filings)

            for filing in combined:
                await self._handle_filing(company, filing)

    async def _handle_filing(self, company: dict, filing: dict) -> None:
        dedup_key = f"{company['nse_symbol']}_{filing['source']}_{filing['pdf_url']}"
        if is_already_processed(dedup_key):
            return

        if filing["is_audio_only"]:
            logger.info("Audio-only filing detected for %s: %s", company["nse_symbol"], filing["subject"])
            save_filing(
                dedup_key=dedup_key,
                company=company["name"],
                nse_symbol=company["nse_symbol"],
                scrip_code=company["bse_code"],
                source=filing["source"],
                source_url=filing["pdf_url"],
                filing_date=filing["filing_date"],
                subject=filing["subject"],
                status="audio_only",
            )
            return

        try:
            client = self.nse if filing["source"] == "NSE" else self.bse
            pdf_bytes = await client.download_pdf(filing["pdf_url"])
        except Exception as exc:
            logger.error("Failed to download PDF %s: %s", filing["pdf_url"], exc)
            return

        pdf_hash = hashlib.sha256(pdf_bytes).hexdigest()
        if is_already_processed(dedup_key, pdf_hash=pdf_hash):
            logger.info("Duplicate transcript skipped via SHA-256 for %s", company["nse_symbol"])
            return

        filename = f"{company['nse_symbol']}_{pdf_hash[:10]}.pdf"
        pdf_path = PDF_DIR / filename
        pdf_path.write_bytes(pdf_bytes)
        logger.info("Downloaded new transcript: %s (%s)", filename, filing["source"])

        payload = {
            "dedup_key": dedup_key,
            "pdf_hash": pdf_hash,
            "pdf_path": str(pdf_path),
            "company": company["name"],
            "nse_symbol": company["nse_symbol"],
            "scrip_code": company["bse_code"],
            "source": filing["source"],
            "source_url": filing["pdf_url"],
            "filing_date": filing["filing_date"],
            "subject": filing["subject"],
        }
        await self.on_new_transcript(payload)

    async def stop(self) -> None:
        self._running = False
        await self.nse.close()
        await self.bse.close()