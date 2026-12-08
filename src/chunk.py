"""Phase 2: Generate company-summary and atomic placement chunks from cleaned data."""

import json
from pathlib import Path
import pandas as pd

PROCESSED_DIR = Path("data/processed")
INPUT_CSV = PROCESSED_DIR / "placements_clean.csv"
OUTPUT_JSON = PROCESSED_DIR / "chunks.json"


def build_chunks(df: pd.DataFrame) -> list[dict]:
    """Build per-company multi-year summary chunks and atomic row chunks."""
    chunks: list[dict] = []

    # 1. Per-company multi-year summary chunks
    for company, group in df.groupby("company_name", sort=True):
        branches = sorted(group["department"].unique().tolist())
        years = sorted(group["academic_year"].unique().tolist())
        total_offers = int(group["offer_count"].sum())

        year_parts = []
        for year, ygroup in group.groupby("academic_year", sort=True):
            branch_counts = ", ".join(
                f"{row.department}: {int(row.offer_count)}"
                for row in ygroup.sort_values("department").itertuples()
            )
            year_parts.append(f"{year} ({branch_counts})")

        text = (
            f"Company: {company} | "
            f"Branches: {', '.join(branches)} | "
            f"Years: {', '.join(year_parts)} | "
            f"Total Offers: {total_offers}"
        )
        chunks.append(
            {
                "id": f"summary::{company}",
                "text": text,
                "metadata": {
                    "chunk_type": "company_summary",
                    "company": company,
                    "departments": ",".join(branches),
                    "years": ",".join(years),
                    "total_offers": total_offers,
                },
            }
        )

    # 2. Atomic (company, branch, year) chunks
    for row in df.itertuples():
        text = (
            f"Company: {row.company_name} | "
            f"Branch: {row.department} | "
            f"Year: {row.academic_year} | "
            f"Offers: {int(row.offer_count)}"
        )
        chunks.append(
            {
                "id": f"atomic::{row.company_name}::{row.department}::{row.academic_year}",
                "text": text,
                "metadata": {
                    "chunk_type": "atomic",
                    "company": row.company_name,
                    "department": row.department,
                    "year": row.academic_year,
                    "offers": int(row.offer_count),
                },
            }
        )

    return chunks


def main() -> None:
    df = pd.read_csv(INPUT_CSV)
    chunks = build_chunks(df)
    OUTPUT_JSON.write_text(json.dumps(chunks, indent=2), encoding="utf-8")

    print(f"Total chunks generated: {len(chunks)}")
    print("Sample chunks:")
    for sample in chunks[:2]:
        print(json.dumps(sample, indent=2))


if __name__ == "__main__":
    main()
