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
    get_or_create_shift_type,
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


def parse_calendar_date(date_str: str) -> Optional[date]:
    """Parse dates like 'March 2, 2026' or 'February 28, 2026'."""
    date_str = date_str.strip()
    if not date_str:
        return None

    # Try various date formats
    formats = [
        "%B %d, %Y",    # March 2, 2026
        "%b %d, %Y",    # Mar 2, 2026
        "%m/%d/%Y",     # 3/2/2026
        "%Y-%m-%d",     # 2026-03-02
    ]

    for fmt in formats:
        try:
            return datetime.strptime(date_str, fmt).date()
        except ValueError:
            continue

    return None


def parse_assignment_cell(cell_text: str) -> list[tuple[str, str, Optional[PGYLevel]]]:
    """
    Parse a cell containing one or more assignments.

    Each assignment is in format: "Task Name  Resident (PGY)"
    Returns list of (task_name, resident_name, pgy_level) tuples.
    """
    if not cell_text or not cell_text.strip():
        return []

    results = []

    # Split by newlines to handle multiple assignments in one cell
    lines = cell_text.strip().split('\n')

    for line in lines:
        line = line.strip()
        if not line:
            continue

        # Skip header-like lines
        if line.lower() in ['monday', 'tuesday', 'wednesday', 'thursday', 'friday', 'saturday', 'sunday']:
            continue

        # Skip lines that look like dates
        if parse_calendar_date(line):
            continue

        # Try to split on double-space (QGenda format: "Task Name  Resident (PGY)")
        # Also handle tab separators
        parts = re.split(r'\s{2,}|\t', line)

        if len(parts) >= 2:
            task_name = parts[0].strip()
            resident_text = parts[-1].strip()  # Take last part as resident

            # Skip empty task names
            if not task_name:
                continue

            # Parse resident name and PGY level
            name, pgy_level = parse_resident_name_and_level(resident_text)

            if name:
                results.append((task_name, name, pgy_level))
        elif len(parts) == 1 and parts[0].strip():
            # Single item - might be just a task name or malformed
            # Skip these as they don't have resident info
            pass

    return results


def import_excel_calendar(file_path: Path, default_pgy_level: PGYLevel = PGYLevel.PGY2) -> list[Shift]:
    """
    Import schedule from QGenda's calendar grid Excel export.

    This handles the weekly calendar format where:
    - Columns represent days (Monday through Sunday)
    - Rows contain date headers and shift assignments
    - Each cell may have multiple assignments stacked
    """
    try:
        from openpyxl import load_workbook
    except ImportError:
        raise ImportError("openpyxl is required for Excel imports. Install with: pip install openpyxl")

    wb = load_workbook(file_path, data_only=True)
    ws = wb.active

    shifts = []
    residents_cache: dict[str, Resident] = {}
    current_dates: list[Optional[date]] = []

    for row in ws.iter_rows(values_only=True):
        # Skip completely empty rows
        if not any(cell for cell in row if cell):
            continue

        # Check if this row contains dates
        row_dates = []
        is_date_row = False

        for cell in row:
            if cell:
                cell_str = str(cell).strip()
                parsed_date = parse_calendar_date(cell_str)
                if parsed_date:
                    row_dates.append(parsed_date)
                    is_date_row = True
                else:
                    row_dates.append(None)
            else:
                row_dates.append(None)

        # If this looks like a date row, update current dates
        if is_date_row and len([d for d in row_dates if d]) >= 3:
            current_dates = row_dates
            continue

        # If we don't have dates yet, skip
        if not current_dates or not any(current_dates):
            continue

        # Process each cell as potential assignments
        for col_idx, cell in enumerate(row):
            if not cell or col_idx >= len(current_dates):
                continue

            shift_date = current_dates[col_idx]
            if not shift_date:
                continue

            cell_text = str(cell)
            assignments = parse_assignment_cell(cell_text)

            for task_name, resident_name, pgy_level in assignments:
                # Get or create resident
                if resident_name in residents_cache:
                    resident = residents_cache[resident_name]
                else:
                    resident = Resident(
                        name=resident_name,
                        pgy_level=pgy_level or default_pgy_level
                    )
                    residents_cache[resident_name] = resident

                # Get or create shift type
                shift_type = get_or_create_shift_type(task_name)

                # Create shift
                shift = Shift(
                    date=shift_date,
                    shift_type=shift_type,
                    resident=resident
                )
                shifts.append(shift)

    return shifts


def import_calendar_text(text: str, default_pgy_level: PGYLevel = PGYLevel.PGY2) -> list[Shift]:
    """
    Import schedule from pasted calendar grid text.

    This handles text copied from QGenda or Excel where the format is:
    - Tab-separated columns for days
    - Lines contain date headers and shift assignments
    """
    # First try the line-based parser
    shifts = _import_calendar_text_lines(text, default_pgy_level)

    # If that didn't work, try the QGenda single-line format
    if not shifts:
        shifts = _import_qgenda_single_line(text, default_pgy_level)

    return shifts


def _import_calendar_text_lines(text: str, default_pgy_level: PGYLevel = PGYLevel.PGY2) -> list[Shift]:
    """Parse calendar text that has proper line breaks."""
    shifts = []
    residents_cache: dict[str, Resident] = {}
    current_dates: list[Optional[date]] = []

    lines = text.strip().split('\n')
    if len(lines) < 3:
        return []  # Not line-based format

    for line in lines:
        if not line.strip():
            continue

        # Split by tabs or multiple spaces
        cells = re.split(r'\t+', line)
        if len(cells) < 3:
            cells = re.split(r'\s{3,}', line)

        if not cells:
            continue

        # Check if this row contains dates
        row_dates = []
        is_date_row = False

        for cell in cells:
            cell = cell.strip()
            parsed_date = parse_calendar_date(cell)
            if parsed_date:
                row_dates.append(parsed_date)
                is_date_row = True
            else:
                row_dates.append(None)

        if is_date_row and len([d for d in row_dates if d]) >= 3:
            current_dates = row_dates
            continue

        if not current_dates or not any(current_dates):
            continue

        for col_idx, cell in enumerate(cells):
            if not cell.strip() or col_idx >= len(current_dates):
                continue

            shift_date = current_dates[col_idx]
            if not shift_date:
                continue

            assignments = parse_assignment_cell(cell)

            for task_name, resident_name, pgy_level in assignments:
                if resident_name in residents_cache:
                    resident = residents_cache[resident_name]
                else:
                    resident = Resident(
                        name=resident_name,
                        pgy_level=pgy_level or default_pgy_level
                    )
                    residents_cache[resident_name] = resident

                shift_type = get_or_create_shift_type(task_name)
                shift = Shift(date=shift_date, shift_type=shift_type, resident=resident)
                shifts.append(shift)

    return shifts


def _import_qgenda_single_line(text: str, default_pgy_level: PGYLevel = PGYLevel.PGY2) -> list[Shift]:
    """
    Parse QGenda calendar pasted as a single line (common when copying from Excel/web).

    Format: dates appear as "March 2, 2026" followed by assignments like "Task Name  Resident (PGY)"
    We split by date headers to get weekly sections, then parse assignments.
    """
    shifts = []
    residents_cache: dict[str, Resident] = {}

    # Find all dates and their positions
    date_pattern = r'((?:January|February|March|April|May|June|July|August|September|October|November|December)\s+\d{1,2},\s+\d{4})'
    date_matches = list(re.finditer(date_pattern, text))

    if not date_matches:
        return []

    # Group dates into weeks (7 consecutive dates)
    weeks = []
    i = 0
    while i < len(date_matches):
        # Look for a run of 7 dates close together (within same "row")
        week_dates = []
        week_start_pos = date_matches[i].start()

        j = i
        while j < len(date_matches) and len(week_dates) < 7:
            week_dates.append((
                parse_calendar_date(date_matches[j].group(1)),
                date_matches[j].start(),
                date_matches[j].end()
            ))
            j += 1

        if len(week_dates) == 7:
            # Find the end of this week's data (next week header or end)
            if j < len(date_matches):
                week_end = date_matches[j].start()
            else:
                week_end = len(text)

            weeks.append({
                'dates': [d[0] for d in week_dates],
                'start': week_start_pos,
                'end': week_end,
                'date_positions': [(d[1], d[2]) for d in week_dates]
            })
            i = j
        else:
            i += 1

    # Parse assignments for each week
    # Common task prefixes to identify assignments
    task_prefixes = (
        'Senior', 'GOR', 'Cart', 'CA ', 'CRNA', 'WE CRNA', 'APS', 'Sim', 'Clin', 'Fellow'
    )

    for week in weeks:
        week_text = text[week['start']:week['end']]

        # Find all assignments in this week's text
        # Pattern: Task Name  Resident (PGY) or Task Name  Resident
        # Task names start with known prefixes

        # More robust assignment pattern
        assignment_pattern = r'((?:Senior|GOR \d|Cart|CA [A-Z]|CRNA|WE CRNA|APS|Sim AM|Clin AM|Fellow)[^\d()]*?)\s{2,}([A-Za-z][A-Za-z\.\-\']+)(?:\s*\((\d+)\))?'

        matches = list(re.finditer(assignment_pattern, week_text))

        for match in matches:
            task_name = match.group(1).strip()
            resident_name = match.group(2).strip()
            pgy_str = match.group(3)

            # Clean up task name (remove trailing spaces/artifacts)
            task_name = re.sub(r'\s+$', '', task_name)
            task_name = re.sub(r'\s+', ' ', task_name)

            # Skip if task name is too short or looks invalid
            if len(task_name) < 3:
                continue

            # Determine PGY level
            pgy_level = None
            if pgy_str:
                try:
                    pgy_level = PGYLevel(int(pgy_str))
                except ValueError:
                    pgy_level = default_pgy_level

            # Determine which date this assignment belongs to
            # Use position within the week text as a rough guide
            match_pos = match.start()

            # Estimate column by position - divide week text into 7 parts
            week_text_len = len(week_text)
            col_width = week_text_len / 7
            col_idx = min(int(match_pos / col_width), 6)

            shift_date = week['dates'][col_idx]

            # Get or create resident
            if resident_name in residents_cache:
                resident = residents_cache[resident_name]
            else:
                resident = Resident(
                    name=resident_name,
                    pgy_level=pgy_level or default_pgy_level
                )
                residents_cache[resident_name] = resident

            # Get or create shift type
            shift_type = get_or_create_shift_type(task_name)

            # Create shift
            shift = Shift(date=shift_date, shift_type=shift_type, resident=resident)
            shifts.append(shift)

    return shifts


def import_calendar_auto(source: str | Path, default_pgy_level: PGYLevel = PGYLevel.PGY2) -> list[Shift]:
    """
    Auto-detect format and import calendar data.

    Args:
        source: Either a file path (str or Path) or raw text data
        default_pgy_level: Default PGY level for residents without explicit level
    """
    # Check if it's a file path
    if isinstance(source, Path) or (isinstance(source, str) and Path(source).exists()):
        path = Path(source) if isinstance(source, str) else source

        if path.suffix.lower() in ['.xlsx', '.xls']:
            return import_excel_calendar(path, default_pgy_level)
        elif path.suffix.lower() == '.csv':
            # Try the old CSV import first
            try:
                return import_qgenda_export(path)
            except ValueError:
                # Fall back to reading as text
                with open(path, 'r') as f:
                    return import_calendar_text(f.read(), default_pgy_level)
        else:
            # Try reading as text
            with open(path, 'r') as f:
                return import_calendar_text(f.read(), default_pgy_level)

    # Assume it's raw text
    return import_calendar_text(source, default_pgy_level)
