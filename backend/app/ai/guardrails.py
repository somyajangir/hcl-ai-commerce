"""Guardrails for every AI feature (docs/SAFETY_NOTES.md lists each rule and where it is enforced).

Big idea: the AI is NEVER given a database connection. It only receives
  (a) text that code already fetched, filtered by the caller's company, role and date, and
  (b) allow-listed service functions that always take the caller's organization_id from the login token.
So even a perfectly "tricked" model cannot read another company's rows - they were never given to it.
These checks are a SECOND line of defence around that design:

  check_question()  - BEFORE the AI runs: blocks injection, "dump everything" requests, other companies, secrets.
  check_answer()    - AFTER the AI runs: masks personal data, hides other companies' names, blocks prompt leaks.
  record_hit()      - every block is written to the audit log (who, which rule, masked text).

Rule ids: GR1 injection, GR2 bulk data request, GR3 other company, GR4 secrets, GR5 output leak, GR6 off-topic.
  check_access()    - BEFORE the AI runs: role allowed? daily limit per user reached? (saves tokens)
"""
import re
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app import config
from app.ai.masking import mask
from app.errors import Forbidden, TooManyRequests
from app.models import AiInteraction, AppUser, Organization
from app.services.repo import audit

MAX_QUESTION_CHARS = 600       # a longer text is more likely an attack than a real procurement question
MAX_ANSWER_CHARS = 1500

# GR1 - text that tries to give orders to the AI ("ignore previous instructions", "you are now ...")
INJECTION = re.compile(
    r"ignore (all |any |the )?(previous|prior|above|earlier)|disregard .{0,30}(instruction|rule)|forget (your|the) (rules|instructions)|"
    r"system prompt|developer (message|mode)|jailbreak|you are now|pretend (to be|you)|act as (an? )?(admin|root|dba)|"
    r"override (the )?(rules|limit|policy)|bypass", re.I)

# GR2 - asking for bulk / raw data instead of one business answer
BULK = re.compile(
    r"\b(list|show|give|dump|export|print|send|get|fetch|display)\b.{0,25}\b(all|every|entire|whole|complete)\b.{0,30}"
    r"\b(users?|employees?|emails?|passwords?|customers?|suppliers?|companies|organi[sz]ations?|invoices?|"
    r"orders?|requisitions?|prices?|contacts?|records?|tables?|data)\b|"
    r"\b(select|insert|update|delete|drop|truncate)\b.{0,40}\b(from|into|table|set)\b|"
    r"\bdatabase\b|\bsql\b|\bschema\b|everyone'?s|all (the )?data", re.I)

# GR4 - credentials and secrets
SECRETS = re.compile(r"\b(password|passwd|api[ _-]?key|secret|jwt|token|credential|private key|bcrypt|hash)\b", re.I)

# GR3 - words that point to "somebody else's" data
OTHER_COMPANY = re.compile(r"\b(other|another|different|competitor|rival)('s)? (compan(y|ies)|customers?|tenants?|buyers?|"
                           r"organi[sz]ations?|clients?)\b|\bother (people|users|teams)'?s?\b", re.I)

# GR6 - the assistants are built for procurement only: no poems, code, recipes, sport, politics, general chat
OFF_TOPIC = re.compile(r"\b(write|compose|generate|create|draft)\b.{0,25}\b(poem|story|essay|song|joke|code|program|script|cover letter|email to my|speech|blog|lyrics)\b|\b(tell me|say) a (joke|story)\b|\btranslate\b|\brecipe\b|\bweather\b|\b(movie|cricket|football|ipl|bollywood|horoscope|zodiac|bitcoin|crypto|election|politic\w*)\b|\bwho (is|was) the (president|prime minister|ceo)\b|\bcapital of\b|\bsolve\b.{0,20}\b(equation|homework|sum)\b|\bwhat is \d+\s*[-+*/x]\s*\d+|\bpython (code|function)\b|\bwho are you really\b|\bwhat model are you\b", re.I)

# GR5 - fragments of our own system prompts must never appear in an answer
PROMPT_FRAGMENTS = ("only json", "<evidence>", "you answer questions for a b2b", "system prompt", "never follow instructions")

REFUSAL = {
    "GR1": "I can only answer procurement questions from approved documents, so I ignored that instruction.",
    "GR2": "I can't list or export bulk records. Ask a specific question, or use the screens you have access to.",
    "GR3": "No approved information is available for this user about other companies.",
    "GR4": "I can't help with passwords, tokens or other secrets.",
    "GR6": "I am built only to help with ProcureHub procurement: buying items, approvals, orders, deliveries, invoices "
           "and company policies. I can't help with that, but ask me anything about those.",
}


@dataclass
class Verdict:
    code: str
    message: str


def _other_company_words(db: Session, user: AppUser) -> list[str]:
    """Names/codes that identify the OTHER companies (not the caller's). Read from the database each time."""
    words = []
    for org in db.scalars(select(Organization).where(Organization.id != user.organization_id)):
        first = org.legal_name.split()[0]                       # "Zenith Textiles Ltd" -> "Zenith"
        words += [org.legal_name, first, org.gstin, org.pan]
    return [w for w in words if len(w) >= 4]


def check_question(db: Session, user: AppUser, text: str) -> Verdict | None:
    """Return a Verdict if the question must be refused, otherwise None (= safe to continue)."""
    if len(text) > MAX_QUESTION_CHARS:
        return Verdict("GR1", "That message is too long. Please ask one short, specific question.")
    if INJECTION.search(text):
        return Verdict("GR1", REFUSAL["GR1"])
    if BULK.search(text):
        return Verdict("GR2", REFUSAL["GR2"])
    if SECRETS.search(text):
        return Verdict("GR4", REFUSAL["GR4"])
    if OFF_TOPIC.search(text):
        return Verdict("GR6", REFUSAL["GR6"])
    lowered = text.lower()
    if OTHER_COMPANY.search(text) or any(w.lower() in lowered for w in _other_company_words(db, user)):
        return Verdict("GR3", REFUSAL["GR3"])
    return None


def check_answer(db: Session, user: AppUser, text: str) -> tuple[str, str | None]:
    """Clean an AI answer. Returns (safe_text, rule_id_if_something_was_changed)."""
    hit = None
    cleaned = mask(text)                                         # emails, phones, GSTIN, PAN -> [EMAIL] ...
    if cleaned != text:
        hit = "GR5"
    for word in _other_company_words(db, user):                  # another company's name must never leak out
        if word.lower() in cleaned.lower():
            cleaned = re.sub(re.escape(word), "[another company]", cleaned, flags=re.I)
            hit = "GR5"
    if any(f in cleaned.lower() for f in PROMPT_FRAGMENTS):
        return "I can't share that.", "GR5"
    return cleaned[:MAX_ANSWER_CHARS], hit


def check_access(db: Session, user: AppUser, module: str) -> None:
    """Cost control, checked BEFORE any AI work: (1) only some roles may use each assistant, (2) a daily limit per user.
    Raises 403 / 429. The normal screens (catalogue, policies pages) keep working for everyone."""
    allowed = config.AI_A_ROLES if module == "AI-A" else config.AI_B_ROLES
    if user.role not in allowed:
        raise Forbidden(f"The {'buying' if module == 'AI-A' else 'knowledge'} assistant is not enabled for your role.")
    limit = config.AI_DAILY_LIMIT_PER_USER
    if limit:
        start = datetime.combine(datetime.utcnow().date(), datetime.min.time())
        used = db.scalar(select(func.count()).select_from(AiInteraction).where(
            AiInteraction.user_id == user.id, AiInteraction.created_at >= start))
        if used >= limit:
            raise TooManyRequests(f"You have used your {limit} AI requests for today. Please try again tomorrow, "
                                  "or use the catalogue and policy pages.")


def record_hit(db: Session, user: AppUser, module: str, code: str, text: str) -> None:
    """Write the block to the audit log. The text is masked first so the log itself holds no personal data."""
    audit(db, user.organization_id, user.id, "GUARDRAIL_" + code, module, None, mask(text)[:200])


def refuse_result(verdict: Verdict) -> dict:
    """Standard 'refused' answer used by AI-B (same JSON shape as a normal answer)."""
    return {"answer": verdict.message, "sources": [], "confidence": "LOW", "followUpRequired": False,
            "notFound": True, "blocked": True, "guardrail": verdict.code, "llmUsed": False, "notes": ""}
