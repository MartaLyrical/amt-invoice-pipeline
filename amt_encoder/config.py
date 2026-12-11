"""Central configuration. Everything business-specific lives here, not in prompts."""
from pathlib import Path
import os

ROOT = Path(__file__).resolve().parent.parent
INVOICE_DIR = Path(os.getenv("AMT_INVOICE_DIR", ROOT / "data" / "invoices"))
CATALOG_PATH = Path(os.getenv("AMT_CATALOG_PATH", ROOT / "data" / "catalog" / "Master_item_catalog.xlsx"))
OUTPUT_DIR = Path(os.getenv("AMT_OUTPUT_DIR", ROOT / "output"))
CACHE_DIR = Path(os.getenv("AMT_CACHE_DIR", ROOT / "cache" / "llm"))
FIXTURE_DIR = ROOT / "tests" / "fixtures" / "extraction"
LOGO_PATH = ROOT / "assets" / "amt-logo.png"

# --- Routing gate -----------------------------------------------------------
TARGET_ENTITY = "Advanced Maritime Transports - Transitarios Limitada"
# Observed on every invoice correctly billed to the target entity. Used as a
# corroborating signal only - the brief defines the gate by company name.
TARGET_NIF = "5417289012"

TAB_OWN = "OUTLAYS"          # billed to AMT Transitarios
TAB_CLIENT = "OUTLAYSP"      # billed to anyone else. It is re-billable outlays
FALLBACK_ITEM = "O00999"     # only valid for OUTLAYSP

# --- LLM ----------------------------------------------------------------------
LLM_PROVIDER = os.getenv("AMT_LLM_PROVIDER", "claude")          #sample api 
CLAUDE_MODEL = os.getenv("AMT_CLAUDE_MODEL", "claude-haiku-5-5")
LLM_MAX_TOKENS = 4000

CONFIDENCE_LEVELS = ["LOW", "MEDIUM", "HIGH"]
