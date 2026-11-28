import asyncio
import json
import logging
from google import genai
from google.genai import types
from config import GEMINI_API_KEY, GEMINI_MODEL
from summarize.schema import ConcallSummary

logger = logging.getLogger(__name__)

SYSTEM_INSTRUCTION = """You are a senior equity research analyst summarizing Indian corporate earnings call transcripts.
STRICT RULES:
1. NO HALLUCINATION. Every single number, quote, guidance figure, and claim MUST be explicitly stated in the provided transcript.
2. If a field (e.g., guidance or segment performance) is not mentioned in the transcript, return an empty list [].
3. Keep bullet points concrete, dense with signal, and free of filler adjectives.
4. Preserve exact units (INR Cr, %, bps, USD Mn) as spoken on the call."""

CHUNK_CHAR_LIMIT = 35_000  # ~8k-9k tokens per chunk for Map-Reduce


class GeminiSummarizer:
    def __init__(self) -> None:
        if not GEMINI_API_KEY:
            raise ValueError("GEMINI_API_KEY is missing in .env")
        self.client = genai.Client(api_key=GEMINI_API_KEY)

    def _chunk_text(self, text: str) -> list[str]:
        if len(text) <= CHUNK_CHAR_LIMIT:
            return [text]
        chunks, current = [], []
        current_len = 0
        for para in text.split("\n\n"):
            if current_len + len(para) > CHUNK_CHAR_LIMIT and current:
                chunks.append("\n\n".join(current))
                current, current_len = [], 0
            current.append(para)
            current_len += len(para)
        if current:
            chunks.append("\n\n".join(current))
        return chunks

    async def summarize(self, text: str, metadata: dict) -> ConcallSummary:
        chunks = self._chunk_text(text)

        if len(chunks) == 1:
            return await asyncio.to_thread(self._generate_final_json, chunks[0], metadata)

        # Map step: extract grounded facts from each chunk
        logger.info("Long transcript (%d chars) -> Map-Reduce across %d chunks", len(text), len(chunks))
        map_notes: list[str] = []
        for idx, chunk in enumerate(chunks, 1):
            note = await asyncio.to_thread(self._extract_chunk_notes, chunk, idx, len(chunks))
            map_notes.append(note)

        # Reduce step: synthesize chunk notes into the final strict JSON schema
        combined_notes = "\n\n---\n\n".join(map_notes)
        return await asyncio.to_thread(self._generate_final_json, combined_notes, metadata)

    def _extract_chunk_notes(self, chunk: str, idx: int, total: int) -> str:
        prompt = (
            f"Extract all factual highlights from part {idx}/{total} of this earnings call transcript. "
            "Include: exact financial metrics, management commentary, forward guidance, segment notes, "
            "notable analyst Q&A (with analyst name if given), and risks. Do not invent anything.\n\n"
            f"{chunk}"
        )
        resp = self.client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                temperature=0.1,
            ),
        )
        return resp.text or ""

    def _generate_final_json(self, content: str, metadata: dict) -> ConcallSummary:
        prompt = (
            "Generate a structured JSON summary of this earnings call using the provided schema.\n"
            f"Known metadata: {json.dumps(metadata)}\n\n"
            f"Transcript / Extracted Notes:\n{content}"
        )
        resp = self.client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
                response_mime_type="application/json",
                response_schema=ConcallSummary,
                temperature=0.1,
            ),
        )
        return ConcallSummary.model_validate_json(resp.text)