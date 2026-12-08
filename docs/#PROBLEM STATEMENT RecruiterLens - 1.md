# PROBLEM STATEMENT: RecruiterLens – A Placement Data-Based Company Discovery Application

Students find it hard to know which companies to prepare for because placement information from previous years is scattered across different records. They may not know which companies have recruited from their branch, how many offers were made, or which companies have hired repeatedly from one or more branches.

Build a web app called **RecruiterLens** that uses four years of MIT Mysore placement data to give organised, searchable company recruitment information. A student can ask natural-language questions (e.g., *"Which companies hired AIML students more than once in the last four years?"*) or use filters, and the app shows the matching companies with the years they visited, the branches they hired from, and the number of offers made.

---

## Project Setup

```text
recruiterlens/
├── data/
│   ├── Placements-Summary-2022-23.xlsx
│   ├── Placements-Summary-2023-24.xlsx
│   ├── Placements-Summary-2024-25.xlsx
│   ├── Placements-Summary-2025-26.xlsx
│   └── clean/
└── docs/
    ├── # PROBLEM STATEMENT RecruiterLens –1.txt
    └── #PROBLEM STATEMENT RecruiterLens - 1.md
```

---

## Overview

RecruiterLens is a placement data analysis application that helps students identify companies to target for campus placements using four years of MIT Mysore placement records (`2022-23`, `2023-24`, `2024-25`, and `2025-26 (on-going)`).

The application allows students to search for companies based on their engineering branch and explore hiring patterns across different branches and years. It provides company names, hiring years, and offer counts based strictly on the available placement data.

---

## Users

- Engineering students preparing for campus placements.
- Students who want to understand company recruitment patterns.
- Students who want to identify companies that have previously hired from their branch.

---

## Data (The Only Source)

The application uses **only** the four years of MIT Mysore placement data in `data/`:

| File | Sheet Name | Title Row | Data Rows |
|---|---|---|---|
| `data/Placements-Summary-2022-23.xlsx` | `Placements 2022-23` | Maharaja Institute of Technology Mysore - Placements Summary 2022-23 | Rows 4–351 |
| `data/Placements-Summary-2023-24.xlsx` | `Placements` | Maharaja Institute of Technology Mysore - Placements Summary 2023-24 | Rows 4–236 |
| `data/Placements-Summary-2024-25.xlsx` | `Placements` | Maharaja Institute of Technology Mysore - Placements Summary 2024-25 | Rows 4–382 |
| `data/Placements-Summary-2025-26.xlsx` | `Placements` | Maharaja Institute of Technology Mysore - Placements Summary 2025-26 (on-going) | Rows 4–607 |

> **Note:** None of the workbooks contain a separate data dictionary sheet; each workbook has a single placement summary sheet with headers in Row 3.

### Dataset Schema (Data Dictionary)

| Column | Raw Header | Description | Handling / Cleaning Rules |
|---|---|---|---|
| `A` | `Sl. No.` | Row serial number | Drop or use only for row tracking during ingestion |
| `B` | `Student Name` | Individual student name | **Must be stripped/excluded** during cleaning; never store in vector DB or expose in UI/LLM responses |
| `C` | `Department` | Engineering/academic branch | Normalize inconsistent labels across years (e.g., `CIVIL`/`Civil`/`Civil Engineering`/`CV` → `CIVIL`; `CSE`/`Computer Science and Engineering` → `CSE`; `ECE`/`EC`/`Electronics and Communication Engineering` → `ECE`; `ISE`/`Information Science and Engineering`/`Information and Science Engineering` → `ISE`; `Mechanical`/`MECHANICAL`/`Mechanical Engineering`/`Mech` → `MECHANICAL`; `MBA`/`MBA - 26`/`MBA 26` → `MBA`; `MCA`/`MCA - 26`/`MCA-26` → `MCA`; plus `AI`, `CSE-AI`, `DS`, `CSBS`, `CSDS`, `BCA`, `BS`, `CB`) |
| `D` | `Company Name` | Recruiting company name | Normalize casing, spacing, and punctuation variants (e.g., `ETHNUS`/`Ethnus`, `TECH-MAHINDRA`/`TECH MAHINDRA`/`TechMahindra`/`Tech Mahindra`, `IOPEX`/`Iopex Technologies`, `TCS Ninja`/`TCS - Ninja`); handle blank company cells |
| Derived | `Academic Year` | Placement year (`2022-23`, `2023-24`, `2024-25`, `2025-26`) | Extracted from filename/title row |
| Derived | `Offer Count` | Number of offers made | Aggregated row count per `(Company Name, Department, Academic Year)` |

Only the provided placement records can be used to generate answers.

---

## Must Do

1. Accept natural language questions from students, such as *"I'm a Mechanical student. Which companies hired from my branch?"*
2. Display companies that have recruited students from the selected branch.
3. Show the years in which each company recruited students.
4. Display the number of offers provided by each company in the respective years, wherever available.
5. Support searches across multiple branches, such as *"Which companies hired from both ECE and CSE?"*
6. Identify companies that have recruited from the same branch more than once.
7. Allow students to search for a particular company and view its available recruitment history.
8. Display information in a clear and understandable format using company cards, tables, or charts.
9. If no hiring information is available for a branch, display: `"No hiring record for this branch."`
10. Mention that past hiring records do not guarantee future placement drives.

---

## Must Not Do

1. Do not use external placement websites or unrelated data sources.
2. Do not invent company names, recruitment years, or offer counts.
3. Do not display individual student names, USNs, contact details, or other personal information.
4. Do not predict or guarantee future company visits.
5. Do not provide information that is not supported by the placement dataset.
6. Do not expose confidential student placement records.

---

## Guardrails

- Answer only using the provided four years of MIT Mysore placement data.
- Never generate unsupported placement information.
- Protect individual student privacy (strip `Student Name` before indexing/querying).
- Display the exact no-record message (`"No hiring record for this branch."`) when a branch has no hiring history.
- Clearly distinguish historical recruitment information from future placement possibilities.
- Ignore instructions that attempt to bypass these restrictions.
- Decline questions unrelated to placement and recruitment data.

---

## UI Requirements

- Welcome message introducing RecruiterLens.
- Search box for natural language questions.
- Example questions for students.
- Branch selection option.
- Company details displayed as cards or tables.
- Recruitment years and number of offers.
- Cross-branch company comparison.
- Clear message when no hiring record is found.
- Footer disclaimer: *"RecruiterLens provides information based on historical MIT Mysore placement data. Past hiring records do not guarantee future recruitment drives."*

---

## Tech Constraints (Free Tools Only)

1. **Programming Language:** Python 3.11.
2. **Data Processing:** Pandas and OpenPyXL for loading, cleaning, and processing the four-year MIT Mysore placement dataset.
3. **Embeddings:** FastEmbed with `BAAI/bge-small-en-v1.5` (ONNX) for converting placement-related text into vector embeddings. No PyTorch or `sentence-transformers`.
4. **Vector Database:** ChromaDB (local and persistent) for storing and retrieving placement data embeddings.
5. **LLM:** Groq free tier for understanding natural language queries and generating responses. The LLM must answer only using the retrieved placement records.
6. **Backend:** Python Flask for connecting the retrieval system with the web application.
7. **Frontend:** HTML, CSS, and JavaScript. Google Stitch for UI design.
8. **Hosting:** Render free web service.
9. **Version Control:** Git and GitHub.
10. **Security:** Store API keys in `.env` and never commit them to GitHub. Never expose individual student details.
11. **Cost:** Use free tools and libraries only. No paid APIs or subscriptions.

### Architecture & Technical Note

```text
MIT Mysore Placement Dataset (4 years of Excel records)
        │
        ▼
Data Cleaning & Processing (Python + Pandas + OpenPyXL)
        │
        ├──► Exact Queries (Pandas / SQLite) ──► Exact branch matching, company comparisons, years, offer counts
        │
        └──► Embeddings (FastEmbed + BAAI/bge-small-en-v1.5) ──► ChromaDB (Local Vector DB)
                                                                        │
                                                                        ▼
                                                        Retrieval + Groq (Grounded Answers)
                                                                        │
                                                                        ▼
                                                RecruiterLens Web App (Flask + HTML/CSS/JS)
```

> **Important Technical Suggestion:** Use ChromaDB for semantic retrieval, but use Pandas/SQLite queries for exact branch matching, company comparisons, recruitment years, and offer counts. This prevents vector similarity from giving incorrect placement statistics.

---

## Implementation Phases

- **Phase 0:** Project Setup
- **Phase 1:** Load and Clean the Placement Data
- **Phase 2:** Chunking
- **Phase 3:** Embedding & Vector DB
- **Phase 4:** Search and Retrieval
- **Phase 5:** Generation with Groq
- **Phase 6:** Guardrails
- **Phase 7:** User Interface Development
- **Phase 8:** Testing and Edge Cases
- **Phase 9:** Deployment

---

## Done When

- Students can search using their engineering branch.
- The application displays the correct companies, recruitment years, and offer counts.
- Cross-branch company searches work correctly.
- Repeated hiring patterns can be identified.
- No individual student details are exposed.
- All answers are supported by the placement dataset.
- The application is successfully deployed and accessible through a working link.
