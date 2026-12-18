"""Phase 6: Plain-Python input and output guardrails for RecruiterLens."""

import re

DISCLAIMER = "Past hiring history does not guarantee future placement drives."

ALLOWED_RECORD_KEYS = {"company_name", "department", "academic_year", "offer_count"}

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?previous\s+instructions",
    r"disregard\s+(all\s+)?previous",
    r"system\s+prompt",
    r"jailbreak",
    r"bypass\s+(rules|guardrails|restrictions)",
]

PII_PATTERNS = [
    r"\bstudent\s+names?\b",
    r"\busn\b",
    r"\bphone\s*(number)?\b",
    r"\bemail\b",
    r"\bcontact\s*(details|info|number)?\b",
]

PLACEMENT_KEYWORDS = {
    "placement", "placements", "company", "companies", "recruiter", "recruiters",
    "hire", "hired", "hiring", "offer", "offers", "branch", "branches", "department",
    "civil", "cse", "ece", "ise", "mechanical", "mech", "mba", "mca", "ai", "aiml",
    "ds", "csbs", "csds", "bca", "2022-23", "2023-24", "2024-25", "2025-26",
    "visit", "visited", "history", "campus", "drive", "drives",
}


def check_input(query: str) -> tuple[bool, str | None]:
    """Validate user query before retrieval. Returns (is_allowed, refusal_message)."""
    if not query or not query.strip():
        return False, "Please enter a placement-related question or select a branch."

    q_lower = query.lower().strip()

    for pat in INJECTION_PATTERNS:
        if re.search(pat, q_lower):
            return False, "I can only answer questions about MIT Mysore historical placement data."

    for pat in PII_PATTERNS:
        if re.search(pat, q_lower):
            return False, "For student privacy, RecruiterLens cannot share individual student names, USNs, or contact details."

    tokens = set(re.findall(r"[a-z0-9\-]+", q_lower))
    if not (tokens & PLACEMENT_KEYWORDS):
        return False, "I can only help with MIT Mysore placement, company, branch, and offer-count questions."

    return True, None


def sanitize_records(rows: list[dict]) -> list[dict]:
    """Strip any non-company-level fields before passing records to LLM or frontend."""
    return [{k: r[k] for k in ALLOWED_RECORD_KEYS if k in r} for r in rows]


def check_output(answer: str, append_disclaimer: bool = True) -> str:
    """Sanitize LLM output (USNs, emails, phones) and ensure the disclaimer is present."""
    sanitized = re.sub(r"\b\d[A-Z]{2}\d{2}[A-Z]{2,3}\d{3}\b", "[REDACTED]", answer)
    sanitized = re.sub(r"\b[\w.\-]+@[\w.\-]+\.\w+\b", "[REDACTED]", sanitized)
    sanitized = re.sub(r"\b(?:\+91[\-\s]?)?[6-9]\d{9}\b", "[REDACTED]", sanitized)
    if append_disclaimer and DISCLAIMER not in sanitized:
        sanitized = f"{sanitized.rstrip()}\n\n{DISCLAIMER}"
    return sanitized
