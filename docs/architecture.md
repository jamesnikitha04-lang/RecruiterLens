# RecruiterLens Architecture

RecruiterLens is split into two distinct pipelines:
1. **Offline Ingestion Pipeline** — loads, cleans, anonymizes, aggregates, and indexes the four years of MIT Mysore placement Excel records (`2022-23` through `2025-26`) into both a structured store (Pandas/SQLite) and a local vector database (ChromaDB).
2. **Online Retrieval & Generation Pipeline** — handles student queries via the Flask web app, routes exact statistical queries to Pandas/SQLite and semantic queries to ChromaDB, and generates grounded, privacy-safe answers with the Groq free-tier LLM.

---

## High-Level System Architecture

```mermaid
flowchart LR
    subgraph OFFLINE["Offline Ingestion"]
        XLSX["4 Excel Workbooks<br/>2022-23 to 2025-26"] --> CLEAN["Clean & Anonymize<br/>Pandas + OpenPyXL"]
        CLEAN --> STRUCT["Structured Store<br/>Clean CSV / SQLite"]
        CLEAN --> CHUNK["Chunking<br/>Company-Branch-Year"]
        CHUNK --> EMBED["FastEmbed<br/>BAAI/bge-small-en-v1.5"]
        EMBED --> CHROMA["ChromaDB<br/>Local Persistent Store"]
    end

    subgraph ONLINE["Online Retrieval & UI"]
        UI["Web UI<br/>HTML + CSS + JS"] --> FLASK["Flask Backend<br/>Query Router & Guardrails"]
        FLASK --> STRUCT
        FLASK --> CHROMA
        STRUCT --> GROQ["Groq Free Tier LLM<br/>Grounded Generation"]
        CHROMA --> GROQ
        GROQ --> FLASK
        FLASK --> UI
    end
```

---

## 1. Offline Ingestion Pipeline

The offline pipeline runs ahead of deployment (or whenever placement workbooks are updated) to transform raw Excel sheets into clean, privacy-safe, queryable artifacts.

```mermaid
flowchart TD
    RAW["Raw Excel Files<br/>data/Placements-Summary-*.xlsx"] --> LOAD["Load Sheets<br/>OpenPyXL + Pandas"]
    LOAD --> STRIP["Strip PII<br/>Drop Student Name & Sl. No."]
    STRIP --> NORM["Normalize Fields<br/>Department & Company Name"]
    NORM --> AGG["Aggregate Offers<br/>Group by Company, Branch, Year"]
    AGG --> SAVE_CLEAN["Save Structured Data<br/>data/clean/ & SQLite"]
    AGG --> DOCS["Build Text Chunks<br/>Company Hiring Summaries"]
    DOCS --> VEC["Generate Embeddings<br/>FastEmbed ONNX BGE-small"]
    VEC --> DB["Persist Vectors<br/>ChromaDB Local Directory"]
```

### Offline Steps

| Step | Tooling | Responsibility |
|---|---|---|
| **Load** | `OpenPyXL`, `Pandas` | Read `Placements 2022-23` / `Placements` sheets (headers in Row 3) and tag each row with `Academic Year`. |
| **Anonymize** | `Pandas` | Drop `Student Name` and `Sl. No.` immediately so no PII enters `data/clean/`, SQLite, or ChromaDB. |
| **Normalize** | `Pandas` | Standardize `Department` aliases (e.g., `CIVIL`/`Civil`/`CV` → `CIVIL`) and `Company Name` casing/punctuation variants; drop or flag blank company rows. |
| **Aggregate** | `Pandas` | Compute `Offer Count` per `(Company Name, Department, Academic Year)` and save to `data/clean/` (and SQLite for fast exact lookups). |
| **Chunk & Embed** | `FastEmbed` (`BAAI/bge-small-en-v1.5`) | Convert normalized company-branch-year summaries into ONNX vector embeddings (no PyTorch or `sentence-transformers`). |
| **Index** | `ChromaDB` | Persist embeddings and metadata (`company`, `department`, `year`, `offers`) to a local ChromaDB directory. |

---

## 2. Online Retrieval & Generation Pipeline

The online pipeline serves student requests in real time through the Flask application hosted on Render's free tier.

```mermaid
flowchart TD
    USER["Student Query or Filter<br/>Web UI"] --> API["Flask Endpoint"]
    API --> IN_GUARD{"Input Guardrail<br/>Placement-related?"}
    IN_GUARD -- "No" --> DECLINE["Return Polite Decline<br/>Out-of-Scope Message"]
    IN_GUARD -- "Yes" --> ROUTE{"Query Type"}
    ROUTE -- "Exact Stats / Filters<br/>Branch, Multi-Branch, Repeat" --> SQL["Pandas / SQLite Query<br/>Exact Counts & Years"]
    ROUTE -- "Natural Language<br/>Semantic Search" --> VSEARCH["ChromaDB Similarity Search<br/>Top-K Placement Chunks"]
    SQL --> CTX["Assemble Grounded Context"]
    VSEARCH --> CTX
    CTX --> EMPTY{"Records Found?"}
    EMPTY -- "No" --> NO_REC["Return Exact Message:<br/>No hiring record for this branch."]
    EMPTY -- "Yes" --> LLM["Groq Free Tier LLM<br/>Answer Only From Context"]
    LLM --> OUT_GUARD["Output Guardrail<br/>No PII, No Future Guarantees"]
    OUT_GUARD --> RESP["Render Cards / Tables<br/>+ Historical Disclaimer"]
```

### Online Components

- **Input & Output Guardrails**:
  - Rejects off-topic or prompt-injection queries.
  - Enforces the exact fallback message `"No hiring record for this branch."` when no matching records exist.
  - Ensures no student names/USNs appear and appends the historical disclaimer: *"RecruiterLens provides information based on historical MIT Mysore placement data. Past hiring records do not guarantee future recruitment drives."*
- **Hybrid Retrieval**:
  - **Pandas / SQLite** handles exact branch matching, multi-branch intersections (e.g., ECE and CSE), repeat-hiring counts, recruitment years, and offer counts so vector similarity never distorts statistics.
  - **ChromaDB** handles semantic natural-language matching over company/branch summaries.
- **Grounded Generation**:
  - **Groq Free Tier** synthesizes natural-language responses strictly from retrieved records, using API keys stored in `.env` (never committed to GitHub).
- **Frontend & Hosting**:
  - **HTML, CSS, JavaScript** (designed with Google Stitch) served by **Python Flask** on **Render** free web service.
