"""Flask server connecting UI/index.html to RecruiterLens Phase 4-6 pipeline."""

import os
import sqlite3
from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, jsonify, request, send_from_directory
from groq import Groq

import re
from src.guardrails import check_input, check_output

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
    "2022-23": ["2022-23", "2022-2023"],
    "2023-24": ["2023-24", "2023-2024"],
    "2024-25": ["2024-25", "2024-2025"],
    "2025-26": ["2025-26", "2025-2026"],
}


def extract_filters(query: str) -> tuple[str | None, str | None]:
    q_lower = query.lower()
    detected_dept = None
    for canonical, aliases in BRANCH_ALIASES.items():
        if any(re.search(rf"\b{re.escape(a)}\b", q_lower) for a in aliases):
            detected_dept = canonical
            break
    detected_year = next(
        (canonical for canonical, aliases in YEAR_ALIASES.items() if any(a in q_lower for a in aliases)),
        None,
    )
    return detected_dept, detected_year

load_dotenv()

app = Flask(__name__, static_folder="UI")
app.secret_key = os.getenv("FLASK_SECRET_KEY", "dev-secret-key")

DB_PATH = Path("data/processed/placements.db")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GROQ_MODEL = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
GROQ_TEMPERATURE = float(os.getenv("GROQ_TEMPERATURE", "0.1"))
GROQ_MAX_TOKENS = int(os.getenv("GROQ_MAX_TOKENS", "512"))

SYSTEM_PROMPT = (
    "You are RecruiterLens, an assistant that helps MIT Mysore students discover "
    "campus placement companies using only historical placement records.\n"
    "Rules:\n"
    "1. Answer ONLY using the placement records provided in the Context.\n"
    "2. NEVER invent company names, branches, recruitment years, or offer counts.\n"
    "3. NEVER include individual student names, USNs, or personal details.\n"
    "4. NEVER predict or guarantee future placement drives.\n"
    "5. If Context is empty, say 'No hiring record for this branch.' (for a branch query) "
    "or 'No matching placement records found.'."
)


def query_sqlite(query: str, limit: int = 15) -> tuple[list[dict], str | None]:
    """Query placements.db using extracted branch/year filters or company keyword."""
    dept, year = extract_filters(query)
    if not DB_PATH.exists():
        return [], dept

    clauses = []
    params: list = []
    if dept:
        clauses.append("department = ?")
        params.append(dept)
    if year:
        clauses.append("academic_year = ?")
        params.append(year)

    if not clauses:
        # Match company name tokens if no branch/year was specified
        words = [w for w in query.split() if len(w) > 2]
        if words:
            like_clauses = ["LOWER(company_name) LIKE ?" for _ in words]
            clauses.append(f"({' OR '.join(like_clauses)})")
            params.extend([f"%{w.lower()}%" for w in words])

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    effective_limit = limit if year else 60
    sql = (
        f"SELECT company_name, department, academic_year, offer_count "
        f"FROM placements {where_sql} "
        f"ORDER BY offer_count DESC, academic_year DESC LIMIT ?"
    )
    params.append(effective_limit)

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    return rows, dept


def generate_answer(query: str, rows: list[dict], dept: str | None) -> str:
    """Generate a grounded answer using Groq free tier, with deterministic fallback."""
    if not rows:
        return "No hiring record for this branch." if dept else "No matching placement records found."

    context_lines = [
        f"- {r['company_name']} | Branch: {r['department']} | Year: {r['academic_year']} | Offers: {r['offer_count']}"
        for r in rows
    ]
    context = "\n".join(context_lines)

    if GROQ_API_KEY and GROQ_API_KEY != "your_groq_api_key_here":
        try:
            client = Groq(api_key=GROQ_API_KEY)
            resp = client.chat.completions.create(
                model=GROQ_MODEL,
                temperature=GROQ_TEMPERATURE,
                max_tokens=GROQ_MAX_TOKENS,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {query}"},
                ],
            )
            return resp.choices[0].message.content or context
        except Exception:
            pass

    return f"Matching historical placement records:\n{context}"


@app.route("/")
def index():
    return send_from_directory("UI", "index.html")


@app.route("/api/companies", methods=["GET"])
def api_companies():
    """Return aggregated company records from placements.db for the UI cards/table."""
    if not DB_PATH.exists():
        return jsonify([])

    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = conn.execute(
            "SELECT company_name, department, academic_year, offer_count FROM placements"
        ).fetchall()

    dept_ui_map = {"MECHANICAL": "ME", "CIVIL": "CE"}
    companies: dict[str, dict] = {}
    for r in rows:
        name = r["company_name"]
        dept = dept_ui_map.get(r["department"], r["department"])
        year = r["academic_year"]
        offers = int(r["offer_count"])

        if name not in companies:
            companies[name] = {
                "id": re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-"),
                "name": name,
                "sector": "Campus Recruiter",
                "years": set(),
                "yearOffers": {},
                "branches": {},
                "summary": f"Historical MIT Mysore campus recruiter.",
            }
        c = companies[name]
        c["years"].add(year)
        c["yearOffers"][year] = c["yearOffers"].get(year, 0) + offers
        c["branches"][dept] = c["branches"].get(dept, 0) + offers

    result = []
    for c in sorted(companies.values(), key=lambda x: sum(x["branches"].values()), reverse=True):
        c["years"] = sorted(c["years"])
        result.append(c)
    return jsonify(result)


@app.route("/api/query", methods=["POST"])
def api_query():
    data = request.get_json(silent=True) or {}
    query = str(data.get("query", "")).strip()

    allowed, refusal = check_input(query)
    if not allowed:
        return jsonify({"answer": check_output(refusal or ""), "matches": [], "blocked": True})

    rows, dept = query_sqlite(query)
    raw_answer = generate_answer(query, rows, dept)
    final_answer = check_output(raw_answer)
    return jsonify({"answer": final_answer, "matches": rows, "blocked": False})


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
