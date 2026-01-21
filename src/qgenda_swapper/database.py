"""Local SQLite database for storing schedule data."""

import json
import sqlite3
from datetime import date, datetime
from pathlib import Path
from typing import Optional

from .models import (
    DEFAULT_SHIFT_TYPES,
    PGYLevel,
    Resident,
    Shift,
    ShiftType,
    get_shift_type,
)

DEFAULT_DB_PATH = Path.home() / ".qgenda_swapper" / "schedule.db"


class ScheduleDatabase:
    """SQLite-based storage for schedule data."""

    def __init__(self, db_path: Optional[Path] = None):
        self.db_path = db_path or DEFAULT_DB_PATH
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self):
        """Initialize database schema."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.executescript("""
            CREATE TABLE IF NOT EXISTS residents (
                name TEXT PRIMARY KEY,
                pgy_level INTEGER NOT NULL,
                email TEXT,
                completed_rotations TEXT,  -- JSON array
                is_current_user INTEGER DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS shift_types (
                code TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                min_pgy_level INTEGER NOT NULL,
                required_rotations TEXT,  -- JSON array
                is_call INTEGER DEFAULT 0,
                is_night INTEGER DEFAULT 0,
                category TEXT
            );

            CREATE TABLE IF NOT EXISTS shifts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                date TEXT NOT NULL,
                shift_type_code TEXT NOT NULL,
                resident_name TEXT NOT NULL,
                start_time TEXT,
                end_time TEXT,
                notes TEXT,
                FOREIGN KEY (shift_type_code) REFERENCES shift_types(code),
                FOREIGN KEY (resident_name) REFERENCES residents(name),
                UNIQUE(date, shift_type_code, resident_name)
            );

            CREATE INDEX IF NOT EXISTS idx_shifts_date ON shifts(date);
            CREATE INDEX IF NOT EXISTS idx_shifts_resident ON shifts(resident_name);
            CREATE INDEX IF NOT EXISTS idx_shifts_type ON shifts(shift_type_code);
        """)

        # Insert default shift types
        for code, st in DEFAULT_SHIFT_TYPES.items():
            cursor.execute("""
                INSERT OR IGNORE INTO shift_types
                (code, name, min_pgy_level, required_rotations, is_call, is_night, category)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                st.code,
                st.name,
                st.min_pgy_level.value,
                json.dumps(list(st.required_rotations)),
                1 if st.is_call else 0,
                1 if st.is_night else 0,
                st.category
            ))

        conn.commit()
        conn.close()

    def add_resident(self, resident: Resident):
        """Add or update a resident."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO residents
            (name, pgy_level, email, completed_rotations, is_current_user)
            VALUES (?, ?, ?, ?, ?)
        """, (
            resident.name,
            resident.pgy_level.value,
            resident.email,
            json.dumps(list(resident.completed_rotations)),
            1 if resident.is_current_user else 0
        ))

        conn.commit()
        conn.close()

    def get_resident(self, name: str) -> Optional[Resident]:
        """Get a resident by name."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM residents WHERE name = ?", (name,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return Resident(
                name=row["name"],
                pgy_level=PGYLevel(row["pgy_level"]),
                email=row["email"],
                completed_rotations=set(json.loads(row["completed_rotations"] or "[]")),
                is_current_user=bool(row["is_current_user"])
            )
        return None

    def get_all_residents(self) -> list[Resident]:
        """Get all residents."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM residents ORDER BY pgy_level DESC, name")
        rows = cursor.fetchall()
        conn.close()

        return [
            Resident(
                name=row["name"],
                pgy_level=PGYLevel(row["pgy_level"]),
                email=row["email"],
                completed_rotations=set(json.loads(row["completed_rotations"] or "[]")),
                is_current_user=bool(row["is_current_user"])
            )
            for row in rows
        ]

    def get_current_user(self) -> Optional[Resident]:
        """Get the current user (if set)."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM residents WHERE is_current_user = 1")
        row = cursor.fetchone()
        conn.close()

        if row:
            return Resident(
                name=row["name"],
                pgy_level=PGYLevel(row["pgy_level"]),
                email=row["email"],
                completed_rotations=set(json.loads(row["completed_rotations"] or "[]")),
                is_current_user=True
            )
        return None

    def set_current_user(self, name: str):
        """Set a resident as the current user."""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Clear existing current user
        cursor.execute("UPDATE residents SET is_current_user = 0")
        # Set new current user
        cursor.execute("UPDATE residents SET is_current_user = 1 WHERE name = ?", (name,))

        conn.commit()
        conn.close()

    def add_shift_type(self, shift_type: ShiftType):
        """Add or update a shift type."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("""
            INSERT OR REPLACE INTO shift_types
            (code, name, min_pgy_level, required_rotations, is_call, is_night, category)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            shift_type.code,
            shift_type.name,
            shift_type.min_pgy_level.value,
            json.dumps(list(shift_type.required_rotations)),
            1 if shift_type.is_call else 0,
            1 if shift_type.is_night else 0,
            shift_type.category
        ))

        conn.commit()
        conn.close()

    def get_shift_type(self, code: str) -> Optional[ShiftType]:
        """Get a shift type by code."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM shift_types WHERE code = ?", (code,))
        row = cursor.fetchone()
        conn.close()

        if row:
            return ShiftType(
                name=row["name"],
                code=row["code"],
                min_pgy_level=PGYLevel(row["min_pgy_level"]),
                required_rotations=set(json.loads(row["required_rotations"] or "[]")),
                is_call=bool(row["is_call"]),
                is_night=bool(row["is_night"]),
                category=row["category"] or ""
            )
        return None

    def get_all_shift_types(self) -> list[ShiftType]:
        """Get all shift types."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT * FROM shift_types ORDER BY category, name")
        rows = cursor.fetchall()
        conn.close()

        return [
            ShiftType(
                name=row["name"],
                code=row["code"],
                min_pgy_level=PGYLevel(row["min_pgy_level"]),
                required_rotations=set(json.loads(row["required_rotations"] or "[]")),
                is_call=bool(row["is_call"]),
                is_night=bool(row["is_night"]),
                category=row["category"] or ""
            )
            for row in rows
        ]

    def add_shift(self, shift: Shift):
        """Add or update a shift."""
        conn = self._get_connection()
        cursor = conn.cursor()

        # Ensure resident exists
        if not self.get_resident(shift.resident.name):
            self.add_resident(shift.resident)

        # Ensure shift type exists
        if not self.get_shift_type(shift.shift_type.code):
            self.add_shift_type(shift.shift_type)

        cursor.execute("""
            INSERT OR REPLACE INTO shifts
            (date, shift_type_code, resident_name, start_time, end_time, notes)
            VALUES (?, ?, ?, ?, ?, ?)
        """, (
            shift.date.isoformat(),
            shift.shift_type.code,
            shift.resident.name,
            shift.start_time.isoformat() if shift.start_time else None,
            shift.end_time.isoformat() if shift.end_time else None,
            shift.notes
        ))

        conn.commit()
        conn.close()

    def add_shifts_bulk(self, shifts: list[Shift]):
        """Add multiple shifts efficiently."""
        conn = self._get_connection()
        cursor = conn.cursor()

        for shift in shifts:
            # Ensure resident exists
            cursor.execute("""
                INSERT OR IGNORE INTO residents (name, pgy_level, completed_rotations)
                VALUES (?, ?, ?)
            """, (
                shift.resident.name,
                shift.resident.pgy_level.value,
                json.dumps(list(shift.resident.completed_rotations))
            ))

            cursor.execute("""
                INSERT OR REPLACE INTO shifts
                (date, shift_type_code, resident_name, start_time, end_time, notes)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                shift.date.isoformat(),
                shift.shift_type.code,
                shift.resident.name,
                shift.start_time.isoformat() if shift.start_time else None,
                shift.end_time.isoformat() if shift.end_time else None,
                shift.notes
            ))

        conn.commit()
        conn.close()

    def get_shifts(
        self,
        start_date: Optional[date] = None,
        end_date: Optional[date] = None,
        resident_name: Optional[str] = None,
        shift_type_code: Optional[str] = None,
        category: Optional[str] = None
    ) -> list[Shift]:
        """Query shifts with optional filters."""
        conn = self._get_connection()
        cursor = conn.cursor()

        query = """
            SELECT s.*, st.name as st_name, st.min_pgy_level, st.required_rotations,
                   st.is_call, st.is_night, st.category,
                   r.pgy_level, r.email, r.completed_rotations as r_rotations, r.is_current_user
            FROM shifts s
            JOIN shift_types st ON s.shift_type_code = st.code
            JOIN residents r ON s.resident_name = r.name
            WHERE 1=1
        """
        params = []

        if start_date:
            query += " AND s.date >= ?"
            params.append(start_date.isoformat())
        if end_date:
            query += " AND s.date <= ?"
            params.append(end_date.isoformat())
        if resident_name:
            query += " AND s.resident_name = ?"
            params.append(resident_name)
        if shift_type_code:
            query += " AND s.shift_type_code = ?"
            params.append(shift_type_code)
        if category:
            query += " AND st.category = ?"
            params.append(category)

        query += " ORDER BY s.date, st.category, s.resident_name"

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        shifts = []
        for row in rows:
            shift_type = ShiftType(
                name=row["st_name"],
                code=row["shift_type_code"],
                min_pgy_level=PGYLevel(row["min_pgy_level"]),
                required_rotations=set(json.loads(row["required_rotations"] or "[]")),
                is_call=bool(row["is_call"]),
                is_night=bool(row["is_night"]),
                category=row["category"] or ""
            )
            resident = Resident(
                name=row["resident_name"],
                pgy_level=PGYLevel(row["pgy_level"]),
                email=row["email"],
                completed_rotations=set(json.loads(row["r_rotations"] or "[]")),
                is_current_user=bool(row["is_current_user"])
            )
            shifts.append(Shift(
                date=date.fromisoformat(row["date"]),
                shift_type=shift_type,
                resident=resident,
                start_time=datetime.fromisoformat(row["start_time"]) if row["start_time"] else None,
                end_time=datetime.fromisoformat(row["end_time"]) if row["end_time"] else None,
                notes=row["notes"] or ""
            ))

        return shifts

    def get_residents_free_on_date(self, target_date: date, pgy_level: Optional[PGYLevel] = None) -> list[Resident]:
        """Find residents who have no shifts on a given date."""
        conn = self._get_connection()
        cursor = conn.cursor()

        query = """
            SELECT r.* FROM residents r
            WHERE r.name NOT IN (
                SELECT resident_name FROM shifts WHERE date = ?
            )
        """
        params = [target_date.isoformat()]

        if pgy_level:
            query += " AND r.pgy_level >= ?"
            params.append(pgy_level.value)

        query += " ORDER BY r.pgy_level DESC, r.name"

        cursor.execute(query, params)
        rows = cursor.fetchall()
        conn.close()

        return [
            Resident(
                name=row["name"],
                pgy_level=PGYLevel(row["pgy_level"]),
                email=row["email"],
                completed_rotations=set(json.loads(row["completed_rotations"] or "[]")),
                is_current_user=bool(row["is_current_user"])
            )
            for row in rows
        ]

    def clear_shifts(self, start_date: Optional[date] = None, end_date: Optional[date] = None):
        """Clear shifts, optionally within a date range."""
        conn = self._get_connection()
        cursor = conn.cursor()

        if start_date and end_date:
            cursor.execute("DELETE FROM shifts WHERE date >= ? AND date <= ?",
                          (start_date.isoformat(), end_date.isoformat()))
        elif start_date:
            cursor.execute("DELETE FROM shifts WHERE date >= ?", (start_date.isoformat(),))
        elif end_date:
            cursor.execute("DELETE FROM shifts WHERE date <= ?", (end_date.isoformat(),))
        else:
            cursor.execute("DELETE FROM shifts")

        conn.commit()
        conn.close()

    def get_stats(self) -> dict:
        """Get database statistics."""
        conn = self._get_connection()
        cursor = conn.cursor()

        cursor.execute("SELECT COUNT(*) as count FROM residents")
        resident_count = cursor.fetchone()["count"]

        cursor.execute("SELECT COUNT(*) as count FROM shifts")
        shift_count = cursor.fetchone()["count"]

        cursor.execute("SELECT MIN(date) as min_date, MAX(date) as max_date FROM shifts")
        row = cursor.fetchone()
        date_range = (row["min_date"], row["max_date"]) if row["min_date"] else (None, None)

        conn.close()

        return {
            "residents": resident_count,
            "shifts": shift_count,
            "date_range": date_range
        }
