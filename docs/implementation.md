# RecruiterLens Implementation Plan

This implementation plan translates [architecture.md](file:///c:/Users/SKC/recruiterlens/docs/architecture.md) and [#PROBLEM STATEMENT RecruiterLens - 1.md](file:///c:/Users/SKC/recruiterlens/docs/%23PROBLEM%20STATEMENT%20RecruiterLens%20-%201.md) into 10 sequential phases using **only free tools, models, and hosting**.

## Free-Tier Stack & Limits

| Component | Free Tool / Model | Key Limits & Constraints |
|---|---|---|
| **Runtime** | Python 3.11 | Local & Render free tier compatible |
| **Data Processing** | `pandas`, `openpyxl`, `sqlite3` | Local processing; zero API cost |
| **Embeddings** | `fastembed` (`BAAI/bge-small-en-v1.5`, ONNX) | CPU-only, lightweight; no PyTorch or `sentence-transformers` |
| **Vector DB** | `chromadb` (local persistent) | Stored on local disk; no paid cloud vector DB |
| **LLM** | Groq Free Tier (e.g., `llama-3.1-8b-instant`) | Rate-limited (RPM/TPM/RPD); keep prompts concise and grounded |
| **Backend** | `flask` | Lightweight Python web server |
| **Frontend** | HTML, CSS, JavaScript + Google Stitch | Static assets served by Flask; no paid UI frameworks |
| **Hosting** | Render Free Web Service | 512 MB RAM, spins down on inactivity; keep memory footprint small |

---

## Phase 0: Setup

- **Goal:** Initialize the repository, Python 3.11 virtual environment, dependencies, and secret management.
- **Tasks:**
  - Verify folder structure (`data/`, `data/clean/`, `docs/`, `src/`, `templates/`, `static/`).
  - Create Python 3.11 virtual environment and `requirements.txt` with free-tier packages (`flask`, `pandas`, `openpyxl`, `fastembed`, `chromadb`, `groq`, `python-dotenv`, `gunicorn`).
  - Create `.env` for `GROQ_API_KEY` and add `.env`, `.venv/`, and `__pycache__/` to `.gitignore`.
  - Initialize Git repository and push initial commit to GitHub.
- **Exit Criteria:** Virtual environment activates cleanly, all dependencies install without PyTorch, and `.env` is excluded from Git tracking.

---

## Phase 1: Load and Clean the Data

- **Goal:** Ingest all four MIT Mysore placement Excel workbooks (`2022-23` to `2025-26`), strip PII, normalize fields, and persist clean structured data.
- **Tasks:**
  - Load `Placements-Summary-2022-23.xlsx` (`Placements 2022-23` sheet) and `2023-24`, `2024-25`, `2025-26` (`Placements` sheets) using `openpyxl` + `pandas`, skipping title rows (headers in Row 3).
  - Tag each record with `Academic Year` (`2022-23`, `2023-24`, `2024-25`, `2025-26`).
  - **Strip PII:** Immediately drop `Student Name` and `Sl. No.` columns.
  - Normalize `Department` aliases (e.g., `CIVIL`/`Civil`/`Civil Engineering`/`CV` → `CIVIL`, `CSE`/`Computer Science and Engineering` → `CSE`, `ECE`/`EC`/`Electronics and Communication Engineering` → `ECE`, `ISE`/`Information Science and Engineering`/`Information and Science Engineering` → `ISE`, `Mechanical`/`MECHANICAL`/`Mechanical Engineering`/`Mech` → `MECHANICAL`, `MBA`/`MBA - 26`/`MBA 26` → `MBA`, `MCA`/`MCA - 26`/`MCA-26` → `MCA`).
  - Normalize `Company Name` casing, whitespace, and punctuation variants; handle blank company cells.
  - Aggregate `Offer Count` per `(Company Name, Department, Academic Year)` and save to `data/clean/` (CSV + SQLite).
- **Exit Criteria:** `data/clean/` contains normalized, aggregated records with zero student names/USNs, and SQLite/CSV counts match the raw workbook totals.

---

## Phase 2: Chunking

- **Goal:** Convert aggregated placement records into concise, self-contained text chunks optimized for semantic retrieval and Groq free-tier token limits.
- **Strategy:**
  - **Primary (Per-Company Multi-Year Summary):** One chunk per company summarizing all branches, years, and offer counts (e.g., `"Company: Tech Mahindra | Branches: CIVIL, CSE, ECE | Years: 2022-23 (CSE: 5, ECE: 4, CIVIL: 4), 2024-25 (CSE: 4) | Total Offers: 17"`), with metadata (`company`, `departments`, `years`, `total_offers`, `chunk_type: "company_summary"`).
  - **Secondary (Atomic `(Company, Branch, Year)` Row):** One chunk per `(company_name, department, academic_year)` row for fine-grained metadata filtering (`chunk_type: "atomic"`).
- **Tasks:**
  - Read `data/processed/placements_clean.csv`.
  - Generate both `company_summary` and `atomic` chunks with metadata.
  - Save all chunks to `data/processed/chunks.json`.
- **Exit Criteria:** `data/processed/chunks.json` is generated from `data/processed/placements_clean.csv` with zero PII.

---

## Phase 3: Embeddings and Vector Database

- **Goal:** Embed placement chunks using FastEmbed ONNX (`BAAI/bge-small-en-v1.5`) and persist them in a local `ChromaDB` collection inside `data/chroma/`.
- **Tasks:**
  - Initialize `fastembed.TextEmbedding(model_name="BAAI/bge-small-en-v1.5")` (CPU-only ONNX, no PyTorch).
  - Read chunks from `data/processed/chunks.json` and generate embeddings.
  - Store documents, embeddings, and metadata in a persistent local `ChromaDB` directory at `data/chroma/` (collection: `placements`).
- **Exit Criteria:** `data/chroma/` is populated, persists across restarts, and returns relevant documents for a test similarity query within Render's 512 MB RAM budget.

---

## Phase 4: Retrieval

- **Goal:** Implement free, local, zero-LLM retrieval over `data/chroma/` using metadata filters for exact facts and semantic search for open-ended queries.
- **Strategy:**
  - **Rule-Based Filter Extraction:** Parse branch aliases (`department`), academic years (`year`), and company names from the query.
  - **Filtered Fact Retrieval (`chunk_type == "atomic"`):** Use ChromaDB `where` metadata filters when a specific branch and/or year is detected.
  - **Semantic Company Discovery (`chunk_type == "company_summary"`):** Embed the query with `FastEmbed` (`BAAI/bge-small-en-v1.5`) and retrieve top-K company summaries, post-filtering for multi-branch or repeat-recruiter queries.
  - **No-Match Handling:** Return `"No hiring record for this branch."` for empty branch queries or `"No matching placement records found."` when nothing matches.
- **Tasks:**
  - Create `src/retrieve.py` with `retrieve(query, top_k=5)` returning matched documents, metadata, and similarity scores.
  - Test 3 representative placement questions and inspect the top 5 scores.
- **Exit Criteria:** Retrieval returns accurate company lists, years, and offer counts with metadata filters, and returns the exact no-match message when nothing matches.

---

## Phase 5: Generation with Groq

- **Goal:** Generate clear, grounded natural-language answers using the Groq free tier.
- **Tasks:**
  - Integrate `groq` Python SDK using `GROQ_API_KEY` from `.env` and a free-tier model (e.g., `llama-3.1-8b-instant`).
  - Construct a strict system prompt instructing the LLM to answer **only** from the retrieved placement context, cite exact years and offer counts, and never invent data.
  - Handle Groq rate limits gracefully (concise context, retry/fallback message if quota is hit).
- **Exit Criteria:** Given retrieved records, Groq returns accurate, readable answers grounded strictly in the provided context without hallucinating companies, years, or offer counts.

---

## Phase 6: Guardrails

- **Goal:** Enforce privacy, scope, accuracy, and disclaimer rules on all inputs and outputs using plain Python rules and the system prompt (no extra libraries or paid services).
- **Tasks:**
  - **Input Guardrail (`check_input` in `src/guardrails.py`):**
    - Reject empty queries.
    - Block prompt-injection attempts (e.g., `"ignore previous instructions"`, `"system prompt"`, `"bypass"`).
    - Block PII requests (e.g., `"student name"`, `"usn"`, `"contact"`, `"email"`, `"phone"`).
    - Decline off-topic questions unrelated to placements, companies, branches, offers, or years.
  - **No-Record Handling:** Return `"No hiring record for this branch."` when a branch has no hiring history.
  - **Output Guardrail (`check_output` in `src/guardrails.py`):**
    - Redact any USN-like patterns if ever present.
    - Ensure the footer disclaimer is always appended: *"RecruiterLens provides information based on historical MIT Mysore placement data. Past hiring records do not guarantee future recruitment drives."*
- **Exit Criteria:** Off-topic, PII, and prompt-injection queries are blocked before retrieval; empty branches return the exact required string; and all responses include the historical disclaimer.

---

## Phase 7: UI

- **Goal:** Connect `UI/index.html` (Google Stitch design) to a lightweight Python Flask server (`app.py`) that runs on Render and returns Phase 6 guarded answers end-to-end.
- **Tasks:**
  - Create `app.py` serving `UI/index.html` at `/` and exposing `POST /api/query` wired to `src/guardrails.py`, `data/processed/placements.db` / `src/retrieve.py`, and Groq free tier (`llama-3.1-8b-instant`).
  - Create `Procfile` (`web: gunicorn app:app`) for Render deployment.
  - Connect `placement-search-form` and `.example-query-btn` in `UI/index.html` to `POST /api/query` without changing the Stitch design.
- **Exit Criteria:** Submitting a question or clicking an example in `UI/index.html` calls `/api/query` and displays the Phase 6 guarded answer.

---

## Phase 8: Testing

- **Goal:** Validate accuracy, edge cases, privacy, and guardrails before deployment.
- **Tasks:**
  - Test single-branch queries (e.g., Mechanical, AIML, CSE), multi-branch queries (e.g., ECE and CSE), repeat-recruiter queries, and company-specific lookups against raw Excel totals.
  - Test edge cases: branch with no records, misspelled/aliased branch names, off-topic questions, and prompt-injection attempts.
  - Verify zero PII (`Student Name`) appears anywhere in API responses or UI.
- **Exit Criteria:** All test cases pass with 100% data accuracy against `data/clean/`, proper guardrail enforcement, and no unhandled errors.

---

## Phase 9: Deploy on Render

- **Goal:** Deploy RecruiterLens on Render's free web service and verify the live application.
- **Tasks:**
  - Ensure `requirements.txt` and `Procfile` / start command (`gunicorn app:app`) are configured for Render.
  - Include pre-built `data/clean/` and `ChromaDB` artifacts (or run lightweight startup check) so Render's 512 MB RAM limit is respected.
  - Connect GitHub repo to Render, set `GROQ_API_KEY` in Render Environment Variables, and deploy.
  - Smoke-test the live Render URL across search, filter, and guardrail scenarios.
- **Exit Criteria:** RecruiterLens is live on a working Render URL, responds to student queries accurately, and stays within free-tier memory and API limits.
