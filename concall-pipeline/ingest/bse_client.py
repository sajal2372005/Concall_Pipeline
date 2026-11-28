import asyncio
import logging
from datetime import datetime, timedelta
from typing import Any
from curl_cffi.requests import AsyncSession
from config import TRANSCRIPT_KEYWORDS, AUDIO_ONLY_KEYWORDS

logger = logging.getLogger(__name__)

BSE_ANN_API = "https://api.bseindia.com/BseIndiaAPI/api/AnnSubCategoryGetData/w"
BSE_PDF_BASE = "https://www.bseindia.com/xml-data/corpfiling/AttachLive/"

BSE_HEADERS = {
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.bseindia.com/",
    "Origin": "https://www.bseindia.com",
}


class BSEClient:
    def __init__(self) -> None:
        self._client = AsyncSession(
            impersonate="chrome",
            headers=BSE_HEADERS,
            timeout=20.0,
        )

    async def fetch_concalls(self, scrip_code: str, days_back: int = 90) -> list[dict[str, Any]]:
        to_date = datetime.now()
        from_date = to_date - timedelta(days=days_back)

        params = {
            "pageno": 1,
            "strCat": "-1",
            "strPrevDate": from_date.strftime("%Y%m%d"),
            "strScrip": scrip_code,
            "strSearch": "P",
            "strToDate": to_date.strftime("%Y%m%d"),
            "strType": "C",
            "subcategory": "-1",
        }

        for attempt in range(3):
            try:
                resp = await self._client.get(BSE_ANN_API, params=params)
                resp.raise_for_status()
                data = resp.json()
                items = data.get("Table", []) if isinstance(data, dict) else []
                return self._filter_filings(items, scrip_code)
            except Exception as exc:
                logger.warning("BSE fetch error for %s (attempt %d): %s", scrip_code, attempt + 1, exc)
                await asyncio.sleep(2 ** attempt)

        return []

    def _filter_filings(self, items: list[dict[str, Any]], scrip_code: str) -> list[dict[str, Any]]:
        matched = []
        for item in items:
            headline = (item.get("NEWSSUB") or "").lower()
            more = (item.get("MORE") or "").lower()
            combined = f"{headline} {more}"

            if not any(kw in combined for kw in TRANSCRIPT_KEYWORDS):
                continue

            attachment = item.get("ATTACHMENTNAME") or ""
            is_audio_only = any(kw in combined for kw in AUDIO_ONLY_KEYWORDS) and "transcript" not in combined

            if not attachment.lower().endswith(".pdf") and not is_audio_only:
                continue

            pdf_url = f"{BSE_PDF_BASE}{attachment}" if attachment else ""
            matched.append(
                {
                    "source": "BSE",
                    "scrip_code": scrip_code,
                    "subject": item.get("NEWSSUB") or "Concall Filing",
                    "filing_date": (item.get("NEWS_DT") or "")[:10],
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