"""Conversation-specific context management for RecruiterLens (zero PII)."""

import re
from threading import Lock

_LOCK = Lock()
_STORE: dict[str, dict] = {}

REFERENCE_PATTERNS = re.compile(
    r"\b(them|those|these|they|previous|above|same|my branch)\b", re.IGNORECASE
)


def get_context(session_id: str | None) -> dict:
    if not session_id:
        return {}
    with _LOCK:
        return dict(_STORE.get(session_id, {}))


def update_context(session_id: str | None, intent_obj: dict, matches: list[dict]) -> None:
    if not session_id:
        return
    with _LOCK:
        _STORE[session_id] = {
            "branches": list(intent_obj.get("branches", [])),
            "years": list(intent_obj.get("years", [])),
            "companies": sorted({m["company_name"] for m in matches}),
            "last_intent": intent_obj.get("intent"),
        }


def reset_context(session_id: str | None) -> None:
    if not session_id:
        return
    with _LOCK:
        _STORE.pop(session_id, None)


def merge_with_context(query: str, intent_obj: dict, session_id: str | None) -> dict:
    """Merge follow-up references ('those companies', 'them', 'my branch') with session context."""
    ctx = get_context(session_id)
    if not ctx:
        return intent_obj

    q_lower = query.lower()
    has_ref = bool(REFERENCE_PATTERNS.search(q_lower))
    merged = dict(intent_obj)

    # Inherit or merge branches when follow-up references prior context
    if has_ref or (not merged["branches"] and not merged["company"]):
        prev_branches = ctx.get("branches", [])
        if prev_branches:
            combined = list(dict.fromkeys([*prev_branches, *merged["branches"]]))
            merged["branches"] = combined
            if len(combined) >= 2 and "compare" in q_lower:
                merged["intent"] = "branch_comparison"
            elif len(combined) >= 2 and re.search(r"\b(both|and)\b", q_lower):
                merged["intent"] = "cross_branch"

    return merged
