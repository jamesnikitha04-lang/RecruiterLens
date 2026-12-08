"""Phase 1: Load, anonymize, normalize, and aggregate MIT Mysore placement data."""

from pathlib import Path
import re
import sqlite3
import pandas as pd

DATA_DIR = Path("data")
PROCESSED_DIR = DATA_DIR / "processed"

WORKBOOKS = [
    ("Placements-Summary-2022-23.xlsx", "2022-23"),
    ("Placements-Summary-2023-24.xlsx", "2023-24"),
    ("Placements-Summary-2024-25.xlsx", "2024-25"),
    ("Placements-Summary-2025-26.xlsx", "2025-26"),
]

DEPT_MAP = {
    "CIVIL": "CIVIL",
    "CIVIL ENGINEERING": "CIVIL",
    "CV": "CIVIL",
    "CSE": "CSE",
    "COMPUTER SCIENCE AND ENGINEERING": "CSE",
    "ECE": "ECE",
    "EC": "ECE",
    "ELECTRONICS AND COMMUNICATION ENGINEERING": "ECE",
    "ISE": "ISE",
    "INFORMATION SCIENCE AND ENGINEERING": "ISE",
    "INFORMATION AND SCIENCE ENGINEERING": "ISE",
    "MECHANICAL": "MECHANICAL",
    "MECHANICAL ENGINEERING": "MECHANICAL",
    "MECH": "MECHANICAL",
    "MBA": "MBA",
    "MBA - 26": "MBA",
    "MBA 26": "MBA",
    "MCA": "MCA",
    "MCA - 26": "MCA",
    "MCA-26": "MCA",
    "AI": "AI",
    "CSE-AI": "CSE-AI",
    "DS": "DS",
    "CSBS": "CSBS",
    "CSDS": "CSDS",
    "BCA": "BCA",
    "BS": "BS",
    "CB": "CB",
}


def normalize_department(value: str) -> str:
    """Normalize department/branch names to canonical codes."""
    if pd.isna(value):
        return ""
    cleaned = re.sub(r"\s+", " ", str(value).strip()).upper()
    return DEPT_MAP.get(cleaned, cleaned)


def normalize_company(value: str) -> str:
    """Normalize company names for consistent grouping."""
    if pd.isna(value):
        return ""
    cleaned = re.sub(r"\s+", " ", str(value).strip())
    if not cleaned:
        return ""
    upper = cleaned.upper().replace("-", " ")
    upper = re.sub(r"\s+", " ", upper).strip()
    if upper in {"TECH MAHINDRA", "TECHMAHINDRA"}:
        return "Tech Mahindra"
    if upper in {"IOPEX", "IOPEX TECHNOLOGIES"}:
        return "IOPEX Technologies"
    if upper in {"ETHNUS"}:
        return "Ethnus"
    if upper in {"TEACHNOOK", "TECHNOOK"}:
        return "Teachnook"
    if upper in {"TCS NINJA", "TCS - NINJA"}:
        return "TCS Ninja"
    if upper in {"TCS DIGITAL", "TCS - DIGITAL"}:
        return "TCS Digital"
    if upper in {"TCS PRIME", "TCS - PRIME"}:
        return "TCS Prime"
    return cleaned


def load_and_clean() -> pd.DataFrame:
    """Load all placement workbooks, strip PII, normalize, and aggregate."""
    frames = []
    for filename, year in WORKBOOKS:
        path = DATA_DIR / filename
        # Headers are in Row 3 (0-indexed header=2)
        df = pd.read_excel(path, sheet_name=0, header=2, dtype=str)
        df = df.drop(columns=[c for c in ["Sl. No.", "Student Name"] if c in df.columns])
        df["academic_year"] = year
        frames.append(df)

    combined = pd.concat(frames, ignore_index=True)
    combined["department"] = combined["Department"].apply(normalize_department)
    combined["company_name"] = combined["Company Name"].apply(normalize_company)

    # Drop rows with blank company or department
    combined = combined[(combined["company_name"] != "") & (combined["department"] != "")]

    aggregated = (
        combined.groupby(["company_name", "department", "academic_year"], as_index=False)
        .size()
        .rename(columns={"size": "offer_count"})
        .sort_values(["academic_year", "department", "company_name"])
        .reset_index(drop=True)
    )
    return aggregated


def main() -> None:
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    df = load_and_clean()

    csv_path = PROCESSED_DIR / "placements_clean.csv"
    df.to_csv(csv_path, index=False)

    db_path = PROCESSED_DIR / "placements.db"
    with sqlite3.connect(db_path) as conn:
        df.to_sql("placements", conn, if_exists="replace", index=False)

    print(f"Total aggregated rows: {len(df)}")
    print("Sample rows:")
    print(df.head(5).to_string(index=False))


if __name__ == "__main__":
    main()
