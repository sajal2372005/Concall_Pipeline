import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any
from curl_cffi.requests import AsyncSession
from config import TRANSCRIPT_KEYWORDS, AUDIO_ONLY_KEYWORDS

logger = logging.getLogger(__name__)

NSE_HOME = "https://www.nseindia.com"
NSE_ANN_API = "https://www.nseindia.com/api/corporate-announcements"

NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/companies-listing/corporate-filings-announcements",
}


class NSEClient:
    def __init__(self) -> None:
        self._client = AsyncSession(impersonate="chrome", headers=NSE_HEADERS, timeout=20.0)
        self._cookies_initialized = False

    async def _init_session(self) -> None:
        try:
            resp = await self._client.get(NSE_HOME)
            resp.raise_for_status()
            self._cookies_initialized = True
            await asyncio.sleep(1.0)
        except Exception as exc:
            logger.warning("NSE session warm-up failed: %s", exc)

    async def fetch_concalls(self, symbol: str, days_back: int = 90) -> list[dict[str, Any]]:
        if not self._cookies_initialized:
            await self._init_session()

        to_date = datetime.now()
        from_date = to_date - timedelta(days=days_back)

        params = {
            "index": "equities",
            "symbol": symbol,
            "from_date": from_date.strftime("%d-%m-%Y"),
            "to_date": to_date.strftime("%d-%m-%Y"),
        }

        for attempt in range(3):
            try:
                resp = await self._client.get(NSE_ANN_API, params=params)
                if resp.status_code in (401, 403):
                    await self._init_session()
                    await asyncio.sleep(2 ** attempt)
                    continue
                resp.raise_for_status()
                items = resp.json()
                return self._filter_filings(items, symbol)
            except Exception as exc:
                logger.warning("NSE fetch error for %s (attempt %d): %s", symbol, attempt + 1, exc)
                await asyncio.sleep(2 ** attempt)

        return []

    def _filter_filings(self, items: list[dict[str, Any]], symbol: str) -> list[dict[str, Any]]:
        matched = []
        for item in items:
            desc = (item.get("desc") or "").lower()
            att_text = (item.get("attchmntText") or "").lower()
            combined = f"{desc} {att_text}"

            if not any(kw in combined for kw in TRANSCRIPT_KEYWORDS):
                continue

            pdf_url = item.get("attchmntFile") or ""
            is_audio_only = any(kw in combined for kw in AUDIO_ONLY_KEYWORDS) and "transcript" not in combined

            if not pdf_url.lower().endswith(".pdf") and not is_audio_only:
                continue

            matched.append(
                {
                    "source": "NSE",
                    "nse_symbol": symbol,
                    "subject": item.get("attchmntText") or item.get("desc") or "Concall Filing",
                    "filing_date": item.get("an_dt") or "",
                    "pdf_url": pdf_url,
                    "is_audio_only": is_audio_only,
                }
            )
        return matched

    async def download_pdf(self, url: str) -> bytes:
        resp = await self._client.get(url)
        resp.raise_for_status()
        return resp.content

    async def close(self) -> None:
        await self._client.close()