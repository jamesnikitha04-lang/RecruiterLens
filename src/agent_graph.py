"""LangGraph multi-agent orchestration for RecruiterLens."""

import os
from typing import Any, TypedDict
from groq import Groq
from langgraph.graph import END, StateGraph

from src.conversation import merge_with_context, update_context
from src.guardrails import check_input, check_output, sanitize_records
from src.query_engine import execute_intent, extract_intent


class AgentState(TypedDict):
    query: str
    session_id: str | None
    allowed: bool
    refusal: str | None
    intent: dict[str, Any]
    matches: list[dict[str, Any]]
    analytics: dict[str, Any]
    comparison: dict[str, Any]
    answer: str
    trace: list[dict[str, str]]


SYSTEM_PROMPT = (
    "You are RecruiterLens, an assistant that helps MIT Mysore students discover "
    "campus placement companies using only historical placement records.\n"
    "Rules:\n"
    "1. Answer ONLY using the placement records provided in the Context.\n"
    "2. NEVER invent company names, branches, recruitment years, or offer counts.\n"
    "3. NEVER include individual student names, USNs, or personal details.\n"
    "4. NEVER predict or guarantee future placement drives.\n"
    "5. If the user asks for company names or a list of companies without asking for years or offers, "
    "list ONLY the unique company names and do NOT include the years visited or offer counts.\n"
    "6. If Context is empty, say 'No hiring record for this branch.' (for a branch query) "
    "or 'No matching placement records found.'."
)


def _wants_years(query: str) -> bool:
    import re
    q = query.lower()
    return bool(re.search(r"\b(year|years|when|visited|visit|history|trend|trends|repeat|repeated|repeatedly|multiple|2022|2023|2024|2025|2026)\b", q))


def _wants_offers(query: str) -> bool:
    import re
    q = query.lower()
    return bool(re.search(r"\b(offer|offers|count|counts|how many|most|top|number|students)\b", q))


def _format_fallback(query: str, rows: list[dict]) -> str:
    include_years = _wants_years(query)
    include_offers = _wants_offers(query)
    if not include_years and not include_offers:
        unique_companies = sorted({r["company_name"] for r in rows})
        return "Companies:\n" + "\n".join(f"- {name}" for name in unique_companies)

    lines = []
    for r in rows:
        parts = [r["company_name"], f"Branch: {r['department']}"]
        if include_years:
            parts.append(f"Year: {r['academic_year']}")
        if include_offers:
            parts.append(f"Offers: {r['offer_count']}")
        lines.append("- " + " | ".join(parts))
    return "Matching historical placement records:\n" + "\n".join(lines)


def _llm_generate(query: str, rows: list[dict], dept: str | None) -> str:
    """Reuse existing Groq LLM configuration with 1 retry on transient error."""
    if not rows:
        return "No hiring record for this branch" if dept else "No matching placement records found."

    include_years = _wants_years(query)
    include_offers = _wants_offers(query)
    if not include_years and not include_offers:
        context = "\n".join(f"- {name}" for name in sorted({r["company_name"] for r in rows}))
    else:
        context_lines = [
            f"- {r['company_name']} | Branch: {r['department']} | Year: {r['academic_year']} | Offers: {r['offer_count']}"
            for r in rows
        ]
        context = "\n".join(context_lines)

    api_key = os.getenv("GROQ_API_KEY", "")
    model = os.getenv("GROQ_MODEL", "llama-3.1-8b-instant")
    temperature = float(os.getenv("GROQ_TEMPERATURE", "0.1"))
    max_tokens = int(os.getenv("GROQ_MAX_TOKENS", "512"))

    if api_key and api_key != "your_groq_api_key_here":
        client = Groq(api_key=api_key)
        for _ in range(2):
            try:
                resp = client.chat.completions.create(
                    model=model,
                    temperature=temperature,
                    max_tokens=max_tokens,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": f"Context:\n{context}\n\nQuestion: {query}"},
                    ],
                )
                if resp.choices and resp.choices[0].message.content:
                    return resp.choices[0].message.content
            except Exception:
                continue

    return _format_fallback(query, rows)


def supervisor_node(state: AgentState) -> dict:
    trace = list(state.get("trace", []))
    trace.append({"agent": "Supervisor Agent", "status": "completed", "detail": "Initialized LangGraph workflow."})
    return {"trace": trace}


def query_understanding_node(state: AgentState) -> dict:
    query = state["query"]
    allowed, refusal = check_input(query)
    trace = list(state.get("trace", []))
    if not allowed:
        trace.append({"agent": "Query Understanding Agent", "status": "failed", "detail": refusal or "Blocked by guardrails."})
        return {
            "allowed": False,
            "refusal": refusal,
            "answer": check_output(refusal or ""),
            "matches": [],
            "trace": trace,
        }
    intent_obj = extract_intent(query)
    intent_obj = merge_with_context(query, intent_obj, state.get("session_id"))
    trace.append({"agent": "Query Understanding Agent", "status": "completed", "detail": f"Intent: {intent_obj['intent']}"})
    return {"allowed": True, "refusal": None, "intent": intent_obj, "trace": trace}


def retrieval_node(state: AgentState) -> dict:
    trace = list(state.get("trace", []))
    try:
        rows = sanitize_records(execute_intent(state["intent"], state["query"]))
        trace.append({"agent": "Retrieval Agent", "status": "completed", "detail": f"Retrieved {len(rows)} record(s)."})
        return {"matches": rows, "trace": trace}
    except Exception as exc:
        trace.append({"agent": "Retrieval Agent", "status": "failed", "detail": f"Database access error: {exc}"})
        return {"matches": [], "answer": "System error: unable to access placement database.", "trace": trace}


def comparison_node(state: AgentState) -> dict:
    branches = state["intent"].get("branches", [])
    rows = state.get("matches", [])
    common_companies = sorted({r["company_name"] for r in rows})
    trace = list(state.get("trace", []))
    trace.append({"agent": "Comparison Agent", "status": "completed", "detail": f"Compared {', '.join(branches)} ({len(common_companies)} companies)."})
    return {"comparison": {"branches": branches, "companies": common_companies}, "trace": trace}


def analytics_node(state: AgentState) -> dict:
    rows = state.get("matches", [])
    total_offers = sum(int(r["offer_count"]) for r in rows)
    distinct_companies = len({r["company_name"] for r in rows})
    trace = list(state.get("trace", []))
    trace.append({"agent": "Analytics Agent", "status": "completed", "detail": f"Total offers: {total_offers} across {distinct_companies} companies."})
    return {"analytics": {"total_offers": total_offers, "distinct_companies": distinct_companies}, "trace": trace}


def validation_node(state: AgentState) -> dict:
    trace = list(state.get("trace", []))
    if state.get("answer", "").startswith("System error:"):
        trace.append({"agent": "Validation Agent", "status": "failed", "detail": "Retrieval/database error propagated."})
        return {"answer": state["answer"], "trace": trace}
    rows = sanitize_records(state.get("matches", []))
    branches = state["intent"].get("branches", [])
    dept = branches[0] if branches else None
    raw_answer = _llm_generate(state["query"], rows, dept)
    final_answer = check_output(raw_answer, append_disclaimer=bool(rows))
    update_context(state.get("session_id"), state["intent"], rows)
    trace.append({"agent": "Validation Agent", "status": "completed", "detail": "Validated grounded evidence and privacy guardrails."})
    return {"answer": final_answer, "matches": rows, "trace": trace}


def _route_after_understanding(state: AgentState) -> str:
    return "retrieval" if state.get("allowed") else END


def _route_after_retrieval(state: AgentState) -> str:
    intent_obj = state.get("intent", {})
    if intent_obj.get("intent") in ("cross_branch", "branch_comparison") or len(intent_obj.get("branches", [])) >= 2:
        return "comparison"
    return "analytics"


def build_graph():
    graph = StateGraph(AgentState)
    graph.add_node("supervisor", supervisor_node)
    graph.add_node("query_understanding", query_understanding_node)
    graph.add_node("retrieval", retrieval_node)
    graph.add_node("comparison", comparison_node)
    graph.add_node("analytics", analytics_node)
    graph.add_node("validation", validation_node)

    graph.set_entry_point("supervisor")
    graph.add_edge("supervisor", "query_understanding")
    graph.add_conditional_edges("query_understanding", _route_after_understanding, {"retrieval": "retrieval", END: END})
    graph.add_conditional_edges("retrieval", _route_after_retrieval, {"comparison": "comparison", "analytics": "analytics"})
    graph.add_edge("comparison", "analytics")
    graph.add_edge("analytics", "validation")
    graph.add_edge("validation", END)
    return graph.compile()


recruiter_graph = build_graph()


def run_agent_graph(query: str, session_id: str | None = None) -> AgentState:
    """Execute the compiled LangGraph workflow for a student query."""
    initial_state: AgentState = {
        "query": query,
        "session_id": session_id,
        "allowed": False,
        "refusal": None,
        "intent": {},
        "matches": [],
        "analytics": {},
        "comparison": {},
        "answer": "",
        "trace": [],
    }
    return recruiter_graph.invoke(initial_state)
