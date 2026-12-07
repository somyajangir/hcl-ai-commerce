"""All settings in one place. Values come from environment variables (or a .env file)."""
import os
from datetime import date
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv

# Project root = two folders above backend/app
ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")  # reads .env if it exists; harmless if not


def _default_db_url() -> str:
    # No DATABASE_URL set -> use a local SQLite file so the app starts with zero setup.
    return "sqlite:///" + str(ROOT / "backend" / "procurehub.db").replace("\\", "/")


DATABASE_URL = os.getenv("DATABASE_URL") or _default_db_url()
JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me-please-use-a-long-random-value")
JWT_ALGORITHM = "HS256"
JWT_EXPIRE_MINUTES = 60

# The demo data only makes sense on this date (design decision D5).
BUSINESS_DATE = date.fromisoformat(os.getenv("BUSINESS_DATE", "2026-11-25"))

GST_RATE = Decimal("0.18")            # 18% GST (a setting, not hard-coded in the logic)
PRICE_TOLERANCE_PCT = Decimal("1.0")  # invoice price may be at most 1% above PO price
LOW_STOCK_BELOW = 20                  # PS PH-B4: stock under 20 units is shown as "Low stock"

# AI-C agent hard limits (guardrail G3) - see ai/agents.py
AGENT_DRAFT_CAP = Decimal("100000")   # a requisition drafted by an agent may not exceed INR 1,00,000
AGENT_MAX_STEPS = 6                   # tool calls allowed in one run
REMINDER_AFTER_HOURS = 24             # approver reminder
ESCALATE_AFTER_HOURS = 48             # approver time limit; beyond it an escalation is proposed

# LLM settings. LLM_PROVIDER=none means "offline rule-based mode".
LLM_PROVIDER = os.getenv("LLM_PROVIDER", "none").lower()
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "")
LLM_TIMEOUT_SECONDS = 15

# Who may use the AI assistants, and how much (protects the token budget when many users sign in).
# Roles are comma-separated in the environment. A user outside the list gets a clear 403 and the normal screens still work.
AI_A_ROLES = tuple(os.getenv("AI_A_ROLES", "BUYER").upper().split(","))
AI_B_ROLES = tuple(os.getenv("AI_B_ROLES", "BUYER,APPROVER,FINANCE").upper().split(","))
AI_DAILY_LIMIT_PER_USER = int(os.getenv("AI_DAILY_LIMIT_PER_USER", "40"))   # AI requests per user per day (0 = no limit)

SEED_DIR = ROOT / "db" / "seeds"
