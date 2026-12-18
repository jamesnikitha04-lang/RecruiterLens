"""Intelligent natural-language query understanding and SQL execution for RecruiterLens."""

import re
import sqlite3
from pathlib import Path

DB_PATH = Path("data/processed/placements.db")

BRANCH_ALIASES = {
    "CIVIL": ["civil", "cv"],
    "CSE": ["cse", "computer science"],
    "ECE": ["ece", "ec", "electronics and communication"],
    "ISE": ["ise", "information science"],
    "MECHANICAL": ["mechanical", "mech"],
    "MBA": ["mba"],
    "MCA": ["mca"],
    "AI": ["aiml", "ai", "artificial intelligence"],
    "DS": ["ds", "data science"],
    "CSBS": ["csbs"],
    "CSDS": ["csds"],
    "BCA": ["bca"],
}

YEAR_ALIASES = {
    "2022-23": ["2022-23", "2022-2023", "2022"],
    "2023-24": ["2023-24", "2023-2024", "2023"],
    "2024-25": ["2024-25", "2024-2025", "2024"],
    "2025-26": ["2025-26", "2025-2026", "2025", "2026"],
}

WORD_NUMBERS = {
    "one": 1, "once": 1, "two": 2, "twice": 2, "three": 3,
    "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
    "nine": 9, "ten": 10,
}


def _parse_number(token: str) -> int | None:
    token = token.lower().strip()
    if token.isdigit():
        return int(token)
    return WORD_NUMBERS.get(token)


def extract_intent(query: str) -> dict:
    """Extract structured intent, branches, years, offer/year thresholds, and company."""
    q_lower = query.lower()

    # 1. Extract all mentioned branches
    branches: list[str] = []
    for canonical, aliases in BRANCH_ALIASES.items():
        if any(re.search(rf"\b{re.escape(a)}\b", q_lower) for a in aliases):
            branches.append(canonical)

    # 2. Extract all mentioned academic years
    years: list[str] = []
    for canonical, aliases in YEAR_ALIASES.items():
        if any(re.search(rf"\b{re.escape(a)}\b", q_lower) for a in aliases):
            years.append(canonical)

    # 3. Extract offer-count condition (e.g., "more than 5", "more than five students")
    min_offers: int | None = None
    m_offers = re.search(
        r"(?:more than|greater than|over|above|at least|>=|>)\s+(\w+)\s+(?:offers?|students?|hires?|people)?",
        q_lower,
    )
    if m_offers and "year" not in q_lower[m_offers.start():m_offers.end() + 10]:
        val = _parse_number(m_offers.group(1))
        if val is not None:
            min_offers = val + 1 if any(k in m_offers.group(0) for k in ("more than", "greater than", "over", "above", ">")) else val

    # 4. Extract repeat-recruiter year threshold
    min_years: int | None = None
    if re.search(r"\b(more than once|repeated|repeatedly|multiple years|more than one year)\b", q_lower):
        min_years = 2
    else:
        m_years = re.search(r"(?:more than|at least)\s+(\w+)\s+years?", q_lower)
        if m_years:
            val = _parse_number(m_years.group(1))
            if val is not None:
                min_years = val + 1 if "more than" in m_years.group(0) else val

    # 5. Match known company name from SQLite
    company: str | None = None
    if DB_PATH.exists():
        with sqlite3.connect(DB_PATH) as conn:
            names = [r[0] for r in conn.execute("SELECT DISTINCT company_name FROM placements").fetchall()]
        for name in sorted(names, key=len, reverse=True):
            if name.lower() in q_lower:
                company = name
                break

    # 6. Classify intent
    if len(branches) >= 2 and re.search(r"\b(both|and|all)\b", q_lower) and "compare" not in q_lower:
        intent = "cross_branch"
    elif len(branches) >= 2 and "compare" in q_lower:
        intent = "branch_comparison"
    elif min_years is not None:
        intent = "repeat_recruiter"
    elif company:
        intent = "company_history"
    elif branches and years:
        intent = "year_hiring"
    elif branches:
        intent = "branch_search"
    elif years:
        intent = "year_hiring"
    else:
        intent = "general"

    return {
        "intent": intent,
        "branches": branches,
        "years": years,
        "min_offers": min_offers,
        "min_years": min_years,
        "company": company,
    }


def execute_intent(intent_obj: dict, query: str, limit: int = 60) -> list[dict]:
    """Execute structured SQLite query based on extracted intent."""
    if not DB_PATH.exists():
        return []

    intent = intent_obj["intent"]
    branches = intent_obj["branches"]
    years = intent_obj["years"]
    min_offers = intent_obj["min_offers"]
    min_years = intent_obj["min_years"]
    company = intent_obj["company"]

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row

        if intent == "cross_branch" and len(branches) >= 2:
            placeholders = ",".join("?" for _ in branches)
            sql = f"""
                SELECT p.company_name, p.department, p.academic_year, p.offer_count
                FROM placements p
                WHERE p.department IN ({placeholders})
                  AND p.company_name IN (
                      SELECT company_name FROM placements
                      WHERE department IN ({placeholders})
                      GROUP BY company_name
                      HAVING COUNT(DISTINCT department) = ?
                  )
                ORDER BY p.company_name, p.academic_year DESC
                LIMIT ?
            """
            params = [*branches, *branches, len(branches), limit]
            return [dict(r) for r in conn.execute(sql, params).fetchall()]

        if intent == "repeat_recruiter":
            req_years = min_years or 2
            where_parts = []
            params: list = []
            if branches:
                b_ph = ",".join("?" for _ in branches)
                where_parts.append(f"department IN ({b_ph})")
                params.extend(branches)
            where_sql = f"WHERE {' AND '.join(where_parts)}" if where_parts else ""
            sql = f"""
                SELECT p.company_name, p.department, p.academic_year, p.offer_count
                FROM placements p
                {where_sql}
                GROUP BY p.company_name, p.department, p.academic_year, p.offer_count
                HAVING p.company_name IN (
                    SELECT company_name FROM placements {where_sql}
                    GROUP BY company_name
                    HAVING COUNT(DISTINCT academic_year) >= ?
                )
                ORDER BY p.company_name, p.academic_year DESC
                LIMIT ?
            """
            full_params = [*params, *params, req_years, limit]
            return [dict(r) for r in conn.execute(sql, full_params).fetchall()]

        # General / branch_search / year_hiring / company_history / branch_comparison
        clauses = []
        params = []
        if branches:
            b_ph = ",".join("?" for _ in branches)
            clauses.append(f"department IN ({b_ph})")
            params.extend(branches)
        if years:
            y_ph = ",".join("?" for _ in years)
            clauses.append(f"academic_year IN ({y_ph})")
            params.extend(years)
        if company:
            clauses.append("company_name = ?")
            params.append(company)
        if min_offers is not None:
            clauses.append("offer_count >= ?")
            params.append(min_offers)

        if not clauses:
            words = [w for w in re.findall(r"[a-zA-Z0-9]+", query) if len(w) > 2]
            if words:
                like_clauses = ["LOWER(company_name) LIKE ?" for _ in words]
                clauses.append(f"({' OR '.join(like_clauses)})")
                params.extend([f"%{w.lower()}%" for w in words])

        where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        sql = f"""
            SELECT company_name, department, academic_year, offer_count
            FROM placements
            {where_sql}
            ORDER BY offer_count DESC, academic_year DESC
            LIMIT ?
        """
        params.append(limit)
        return [dict(r) for r in conn.execute(sql, params).fetchall()]
