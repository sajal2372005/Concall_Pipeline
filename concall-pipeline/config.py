import os
from pathlib import Path
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
PDF_DIR = DATA_DIR / "pdfs"
OUTPUT_DIR = DATA_DIR / "outputs"
DB_PATH = DATA_DIR / "concalls.db"

for d in (DATA_DIR, PDF_DIR, OUTPUT_DIR):
    d.mkdir(parents=True, exist_ok=True)

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
POLL_INTERVAL_SECONDS = int(os.getenv("POLL_INTERVAL_SECONDS", "300"))
BACKFILL_DAYS = int(os.getenv("BACKFILL_DAYS", "90"))
HOST = os.getenv("HOST", "0.0.0.0")
PORT = int(os.getenv("PORT", "8000"))

# 6 NSE/BSE-listed companies across IT, Banking, Auto, Pharma, and Energy/Conglomerate
TARGET_COMPANIES = [
    {"name": "Tata Consultancy Services Ltd", "nse_symbol": "TCS", "bse_code": "532540", "sector": "IT"},
    {"name": "Infosys Ltd", "nse_symbol": "INFY", "bse_code": "500209", "sector": "IT"},
    {"name": "HDFC Bank Ltd", "nse_symbol": "HDFCBANK", "bse_code": "500180", "sector": "Banking"},
    {"name": "Tata Motors Ltd", "nse_symbol": "TATAMOTORS", "bse_code": "500570", "sector": "Auto"},
    {"name": "Sun Pharmaceutical Industries Ltd", "nse_symbol": "SUNPHARMA", "bse_code": "524715", "sector": "Pharma"},
    {"name": "Reliance Industries Ltd", "nse_symbol": "RELIANCE", "bse_code": "500325", "sector": "Energy/Conglomerate"},
]

# Keywords used to identify concall transcripts among corporate announcements
TRANSCRIPT_KEYWORDS = [
    "transcript",
    "earnings call",
    "conference call",
    "concall",
    "analyst",
    "investor meet",
]

AUDIO_ONLY_KEYWORDS = [
    "audio recording",
    "video recording",
    "recording of",
]