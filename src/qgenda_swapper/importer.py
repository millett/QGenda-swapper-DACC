"""Import schedule data from various formats."""

import csv
import re
from datetime import date, datetime
from pathlib import Path
from typing import Optional

import pandas as pd

from .models import (
    DEFAULT_SHIFT_TYPES,
    PGYLevel,
    Resident,
    Shift,
    ShiftType,
    get_shift_type,
    normalize_shift_type_name,
)


def parse_date(date_str: str) -> date:
    """Parse a date string in various formats."""
    date_str = date_str.strip()

    # Try common formats
    formats = [
        "%Y-%m-%d",
        "%m/%d/%Y",
        "%m/%d/%y",
        "%d/%m/%Y",
        "%B %d, %Y",
        "%b %d, %Y",
        "%Y%m%d",
    ]

    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue

    raise ValueError(f"Could not parse date: {date_str}")


def parse_resident_name_and_level(text: str) -> tuple[str, Optional[PGYLevel]]:
    """Parse resident name and PGY level from text like 'Smith (3)' or 'Smith PGY3'."""
    text = text.strip()

    # Pattern: "Name (N)" or "Name(N)"
    match = re.match(r"(.+?)\s*\((\d+)\)\s*$", text)
    if match:
        name = match.group(1).strip()
        level = PGYLevel(int(match.group(2)))
        return name, level

    # Pattern: "Name PGYN"
    match = re.match(r"(.+?)\s+PGY(\d+)\s*$", text, re.IGNORECASE)
    if match:
        name = match.group(1).strip()
        level = PGYLevel(int(match.group(2)))
        return name, level

    # No level found, just return name
    return text, None


def import_csv(
    file_path: Path,
    date_column: str = "Date",
    resident_column: str = "Staff",
    shift_type_column: str = "Task",
    default_pgy_level: PGYLevel = PGYLevel.PGY3
) -> list[Shift]:
    """
    Import schedule data from a CSV file.

    Expected CSV format (columns can be customized):
    - Date: The shift date
    - Staff: Resident name, optionally with PGY level like "Smith (3)"
    - Task: Shift type name like "CA CLI Night Call"

    Additional optional columns:
    - PGY: PGY level if not in the Staff column
    - Start Time, End Time: Shift times
    - Notes: Any notes
    """
    df = pd.read_csv(file_path)

    # Normalize column names
    df.columns = df.columns.str.strip()

    shifts = []
    residents_cache: dict[str, Resident] = {}

    for _, row in df.iterrows():
        # Parse date
        try:
            shift_date = parse_date(str(row[date_column]))
        except (KeyError, ValueError) as e:
            print(f"Warning: Could not parse date from row: {e}")
            continue

        # Parse resident
        resident_text = str(row[resident_column]).strip()
        name, pgy_level = parse_resident_name_and_level(resident_text)

        # Check for separate PGY column
        if pgy_level is None and "PGY" in df.columns:
            try:
                pgy_level = PGYLevel.from_string(str(row["PGY"]))
            except (ValueError, KeyError):
                pgy_level = default_pgy_level

        if pgy_level is None:
            pgy_level = default_pgy_level

        # Get or create resident
        if name in residents_cache:
            resident = residents_cache[name]
        else:
            resident = Resident(name=name, pgy_level=pgy_level)
            residents_cache[name] = resident

        # Parse shift type
        shift_type_name = str(row[shift_type_column]).strip()
        shift_type = get_shift_type(shift_type_name)

        if shift_type is None:
            # Create a generic shift type
            code = normalize_shift_type_name(shift_type_name)
            shift_type = ShiftType(
                name=shift_type_name,
                code=code,
                min_pgy_level=PGYLevel.PGY1
            )

        # Create shift
        shift = Shift(
            date=shift_date,
            shift_type=shift_type,
            resident=resident,
            notes=str(row.get("Notes", "")).strip() if "Notes" in df.columns else ""
        )
        shifts.append(shift)

    return shifts


def import_qgenda_export(file_path: Path) -> list[Shift]:
    """
    Import from QGenda's standard export format.

    QGenda typically exports with columns like:
    - Date
    - Staff Member (or Staff Name)
    - Task (or Task Name)
    - Start Time
    - End Time
    """
    df = pd.read_csv(file_path)
    df.columns = df.columns.str.strip()

    # Try to auto-detect column names
    date_col = None
    staff_col = None
    task_col = None

    for col in df.columns:
        col_lower = col.lower()
        if "date" in col_lower and date_col is None:
            date_col = col
        elif "staff" in col_lower or "member" in col_lower or "name" in col_lower:
            if staff_col is None:
                staff_col = col
        elif "task" in col_lower or "shift" in col_lower or "assignment" in col_lower:
            if task_col is None:
                task_col = col

    if not all([date_col, staff_col, task_col]):
        raise ValueError(
            f"Could not auto-detect columns. Found: date={date_col}, staff={staff_col}, task={task_col}. "
            f"Available columns: {list(df.columns)}"
        )

    return import_csv(
        file_path,
        date_column=date_col,
        resident_column=staff_col,
        shift_type_column=task_col
    )


def create_sample_csv(output_path: Path):
    """Create a sample CSV file showing the expected format."""
    sample_data = [
        {"Date": "2026-01-21", "Staff": "Kadoor (3)", "Task": "CA ICU Call"},
        {"Date": "2026-01-21", "Staff": "Kadoor (3)", "Task": "CA ICU 3 Elective"},
        {"Date": "2026-01-21", "Staff": "Koller (3)", "Task": "CA Senior Night Call"},
        {"Date": "2026-01-21", "Staff": "Koller (3)", "Task": "CA Post Call"},
        {"Date": "2026-01-21", "Staff": "Lee (3)", "Task": "CA CLI Night Call"},
        {"Date": "2026-01-21", "Staff": "Lee (3)", "Task": "CA Post Call"},
        {"Date": "2026-01-21", "Staff": "McCann (3)", "Task": "CA Jeopardy"},
        {"Date": "2026-01-21", "Staff": "McCann (3)", "Task": "CA ACT"},
        {"Date": "2026-01-21", "Staff": "Paladugu (3)", "Task": "CA AMB- Block"},
        {"Date": "2026-01-21", "Staff": "Richardson (3)", "Task": "CA NORA"},
        {"Date": "2026-01-22", "Staff": "Kadoor (3)", "Task": "CA Post Call"},
        {"Date": "2026-01-22", "Staff": "Lee (3)", "Task": "CA CLI Days"},
        {"Date": "2026-01-22", "Staff": "Smith (4)", "Task": "CA Senior Night Call"},
    ]

    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Date", "Staff", "Task"])
        writer.writeheader()
        writer.writerows(sample_data)


def import_residents_csv(file_path: Path) -> list[Resident]:
    """
    Import resident roster from CSV.

    Expected format:
    - Name: Resident name
    - PGY: PGY level (1-5, or "Fellow", "Attending")
    - Email: (optional) Email address
    - Completed Rotations: (optional) Comma-separated list like "OB,Cardiac,Neuro"
    """
    df = pd.read_csv(file_path)
    df.columns = df.columns.str.strip()

    residents = []

    for _, row in df.iterrows():
        name = str(row["Name"]).strip()

        try:
            pgy_level = PGYLevel.from_string(str(row["PGY"]))
        except (ValueError, KeyError):
            pgy_level = PGYLevel.PGY3

        email = str(row.get("Email", "")).strip() if "Email" in df.columns else None
        if email == "" or email == "nan":
            email = None

        rotations_str = str(row.get("Completed Rotations", "")).strip()
        if rotations_str and rotations_str != "nan":
            completed_rotations = {r.strip().upper() for r in rotations_str.split(",")}
        else:
            completed_rotations = set()

        residents.append(Resident(
            name=name,
            pgy_level=pgy_level,
            email=email,
            completed_rotations=completed_rotations
        ))

    return residents


def create_sample_residents_csv(output_path: Path):
    """Create a sample residents CSV file."""
    sample_data = [
        {"Name": "Kadoor", "PGY": "3", "Email": "kadoor@hospital.edu", "Completed Rotations": "OB,Cardiac"},
        {"Name": "Koller", "PGY": "3", "Email": "koller@hospital.edu", "Completed Rotations": "OB,Neuro"},
        {"Name": "Lee", "PGY": "3", "Email": "lee@hospital.edu", "Completed Rotations": "OB,Peds"},
        {"Name": "McCann", "PGY": "3", "Email": "mccann@hospital.edu", "Completed Rotations": "OB"},
        {"Name": "Paladugu", "PGY": "3", "Email": "paladugu@hospital.edu", "Completed Rotations": ""},
        {"Name": "Richardson", "PGY": "3", "Email": "richardson@hospital.edu", "Completed Rotations": "OB,Cardiac"},
        {"Name": "Smith", "PGY": "4", "Email": "smith@hospital.edu", "Completed Rotations": "OB,Cardiac,Neuro,ICU"},
        {"Name": "Johnson", "PGY": "4", "Email": "johnson@hospital.edu", "Completed Rotations": "OB,Cardiac,ICU"},
    ]

    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["Name", "PGY", "Email", "Completed Rotations"])
        writer.writeheader()
        writer.writerows(sample_data)
