"""Phase 6: Plain-Python input and output guardrails for RecruiterLens."""

import re

DISCLAIMER = (
    "RecruiterLens provides information based on historical MIT Mysore placement data. "
    "Past hiring records do not guarantee future recruitment drives."
)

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


def check_output(answer: str) -> str:
    """Sanitize LLM output and ensure the historical disclaimer is present."""
    # Redact any accidental USN-like pattern (e.g., 4MH21CS001)
    sanitized = re.sub(r"\b\d[A-Z]{2}\d{2}[A-Z]{2,3}\d{3}\b", "[REDACTED]", answer)
    if DISCLAIMER not in sanitized:
        sanitized = f"{sanitized.rstrip()}\n\n{DISCLAIMER}"
    return sanitized
