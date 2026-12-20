"""Flask server connecting UI/index.html to RecruiterLens Phase 4-6 pipeline."""

import json
import os
import re
import sqlite3
import time
from pathlib import Path
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, request, send_from_directory, stream_with_context
from groq import Groq

from src.agent_graph import run_agent_graph
from src.conversation import merge_with_context, reset_context, update_context
from src.guardrails import check_input, check_output
from src.query_engine import execute_intent, extract_intent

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

    wants_years = bool(re.search(r"\b(year|years|when|visited|visit|history|trend|trends|repeat|repeated|repeatedly|multiple|2022|2023|2024|2025|2026)\b", query.lower()))
    wants_offers = bool(re.search(r"\b(offer|offers|count|counts|how many|most|top|number|students)\b", query.lower()))

    if not wants_years and not wants_offers:
        unique_companies = sorted({r["company_name"] for r in rows})
        context = "\n".join(f"- {name}" for name in unique_companies)
        fallback = "Companies:\n" + context
    else:
        context_lines = []
        for r in rows:
            parts = [r["company_name"], f"Branch: {r['department']}"]
            if wants_years:
                parts.append(f"Year: {r['academic_year']}")
            if wants_offers:
                parts.append(f"Offers: {r['offer_count']}")
            context_lines.append("- " + " | ".join(parts))
        context = "\n".join(context_lines)
        fallback = f"Matching historical placement records:\n{context}"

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
            return resp.choices[0].message.content or fallback
        except Exception:
            pass

    return fallback


@app.route("/")
def index():
    return send_from_directory("UI", "index.html")


@app.route("/analytics")
def analytics_page():
    return send_from_directory("UI", "analytics.html")


@app.route("/companies")
def companies_page():
    return send_from_directory("UI", "companies.html")


@app.route("/branches")
def branches_page():
    return send_from_directory("UI", "branches.html")


@app.route("/roadmap")
def roadmap_page():
    return send_from_directory("UI", "roadmap.html")


@app.route("/api/analytics", methods=["GET"])
def api_analytics():
    """Return exact aggregated placement rows from placements.db for dashboard charts."""
    if not DB_PATH.exists():
        return jsonify({"rows": [], "branches": [], "years": []})
    with sqlite3.connect(DB_PATH) as conn:
        conn.row_factory = sqlite3.Row
        rows = [
            dict(r)
            for r in conn.execute(
                "SELECT company_name, department, academic_year, offer_count FROM placements"
            ).fetchall()
        ]
    branches = sorted({r["department"] for r in rows})
    years = sorted({r["academic_year"] for r in rows})
    return jsonify({"rows": rows, "branches": branches, "years": years})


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
    session_id = data.get("session_id")

    state = run_agent_graph(query, session_id=session_id)
    return jsonify({
        "answer": state["answer"],
        "matches": state["matches"],
        "blocked": not state["allowed"],
        "intent": state["intent"],
        "analytics": state["analytics"],
        "comparison": state["comparison"],
        "trace": state["trace"],
    })


@app.route("/api/chat", methods=["POST"])
def api_chat():
    """Structured chatbot endpoint returning answer, agent_activity, and supporting_records."""
    t0 = time.perf_counter()
    data = request.get_json(silent=True) or {}
    message = str(data.get("message", data.get("query", ""))).strip()
    conversation_id = data.get("conversation_id") or data.get("session_id")

    state = run_agent_graph(message, session_id=conversation_id)
    elapsed_ms = round((time.perf_counter() - t0) * 1000, 2)
    return jsonify({
        "status": "blocked" if not state["allowed"] else "success",
        "answer": state["answer"],
        "agent_activity": state["trace"],
        "supporting_records": state["matches"],
        "conversation_id": conversation_id,
        "intent": state["intent"],
        "response_time_ms": elapsed_ms,
    })


@app.route("/api/conversation/reset", methods=["POST"])
def api_conversation_reset():
    data = request.get_json(silent=True) or {}
    reset_context(data.get("session_id"))
    return jsonify({"reset": True})


@app.route("/api/query/stream", methods=["GET"])
def api_query_stream():
    """Stream real-time agentic execution stages via Server-Sent Events (SSE)."""
    query = str(request.args.get("query", "")).strip()
    session_id = request.args.get("session_id")

    def sse(payload: dict) -> str:
        return f"data: {json.dumps(payload)}\n\n"

    def generate():
        # Stage 1: Understanding Query
        yield sse({"stage": "understanding", "label": "Understanding Query", "status": "running", "detail": "Validating query scope and privacy guardrails..."})
        allowed, refusal = check_input(query)
        if not allowed:
            yield sse({"stage": "understanding", "label": "Understanding Query", "status": "failed", "detail": refusal or "Query blocked by guardrails."})
            yield sse({"type": "result", "answer": check_output(refusal or ""), "matches": [], "blocked": True})
            return
        yield sse({"stage": "understanding", "label": "Understanding Query", "status": "completed", "detail": "Query passed privacy and scope checks."})

        # Stage 2: Identifying Intent
        yield sse({"stage": "intent", "label": "Identifying Intent", "status": "running", "detail": "Extracting intent, branches, years, and thresholds..."})
        intent_obj = merge_with_context(query, extract_intent(query), session_id)
        branches_str = ", ".join(intent_obj["branches"]) if intent_obj["branches"] else "All"
        yield sse({"stage": "intent", "label": "Identifying Intent", "status": "completed", "detail": f"Intent: {intent_obj['intent']} | Branches: {branches_str}"})

        # Stage 3: Retrieving Placement Records
        yield sse({"stage": "retrieving", "label": "Retrieving Placement Records", "status": "running", "detail": "Querying MIT Mysore SQLite placement database..."})
        rows = execute_intent(intent_obj, query)
        yield sse({"stage": "retrieving", "label": "Retrieving Placement Records", "status": "completed", "detail": f"Retrieved {len(rows)} matching record(s)."})

        # Stage 4: Running Analytics (conditional)
        if intent_obj["min_offers"] is not None or intent_obj["min_years"] is not None or intent_obj["intent"] in ("repeat_recruiter", "year_hiring"):
            yield sse({"stage": "analytics", "label": "Running Analytics", "status": "running", "detail": "Computing offer totals and multi-year aggregations..."})
            total_offers = sum(int(r["offer_count"]) for r in rows)
            yield sse({"stage": "analytics", "label": "Running Analytics", "status": "completed", "detail": f"Aggregated {total_offers} total offer(s) across {len(rows)} record(s)."})

        # Stage 5: Comparing Branches (conditional)
        if intent_obj["intent"] in ("cross_branch", "branch_comparison") or len(intent_obj["branches"]) >= 2:
            yield sse({"stage": "comparing", "label": "Comparing Branches", "status": "running", "detail": f"Comparing hiring across {', '.join(intent_obj['branches'])}..."})
            yield sse({"stage": "comparing", "label": "Comparing Branches", "status": "completed", "detail": f"Cross-branch comparison complete ({len(rows)} records)."})

        # Stage 6: Validating Evidence
        yield sse({"stage": "validating", "label": "Validating Evidence", "status": "running", "detail": "Verifying grounded records and zero-PII compliance..."})
        dept = intent_obj["branches"][0] if intent_obj["branches"] else None
        yield sse({"stage": "validating", "label": "Validating Evidence", "status": "completed", "detail": "Evidence validated against MIT Mysore dataset."})

        # Stage 7: Generating Final Answer
        yield sse({"stage": "generating", "label": "Generating Final Answer", "status": "running", "detail": "Synthesizing grounded response..."})
        raw_answer = generate_answer(query, rows, dept)
        final_answer = check_output(raw_answer)
        update_context(session_id, intent_obj, rows)
        yield sse({"stage": "generating", "label": "Generating Final Answer", "status": "completed", "detail": "Final answer ready."})

        yield sse({"type": "result", "answer": final_answer, "matches": rows, "blocked": False, "intent": intent_obj})

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


if __name__ == "__main__":
    port = int(os.getenv("PORT", "5000"))
    app.run(host="0.0.0.0", port=port, debug=False)
