"""Data models for QGenda schedule management."""

from dataclasses import dataclass, field
from datetime import date, datetime
from enum import Enum
from typing import Optional


class PGYLevel(Enum):
    """Post-Graduate Year levels for residents."""
    PGY1 = 1
    PGY2 = 2
    PGY3 = 3
    PGY4 = 4
    PGY5 = 5
    FELLOW = 6
    ATTENDING = 7

    @classmethod
    def from_string(cls, s: str) -> "PGYLevel":
        """Parse PGY level from string like '3', 'PGY3', or '(3)'."""
        s = s.strip().upper().replace("(", "").replace(")", "")
        if s.startswith("PGY"):
            s = s[3:]
        if s == "FELLOW":
            return cls.FELLOW
        if s == "ATTENDING":
            return cls.ATTENDING
        return cls(int(s))

    def __ge__(self, other):
        if isinstance(other, PGYLevel):
            return self.value >= other.value
        return NotImplemented

    def __gt__(self, other):
        if isinstance(other, PGYLevel):
            return self.value > other.value
        return NotImplemented

    def __le__(self, other):
        if isinstance(other, PGYLevel):
            return self.value <= other.value
        return NotImplemented

    def __lt__(self, other):
        if isinstance(other, PGYLevel):
            return self.value < other.value
        return NotImplemented


@dataclass
class Resident:
    """A resident or fellow in the program."""
    name: str
    pgy_level: PGYLevel
    email: Optional[str] = None
    completed_rotations: set[str] = field(default_factory=set)
    is_current_user: bool = False

    def __hash__(self):
        return hash(self.name)

    def __eq__(self, other):
        if isinstance(other, Resident):
            return self.name == other.name
        return False

    def has_completed_rotation(self, rotation: str) -> bool:
        """Check if resident has completed a specific rotation."""
        return rotation.upper() in {r.upper() for r in self.completed_rotations}


@dataclass
class ShiftType:
    """Definition of a shift type with its requirements."""
    name: str
    code: str  # Short code like "CLI_NIGHT", "ICU_CALL"
    min_pgy_level: PGYLevel = PGYLevel.PGY1
    required_rotations: set[str] = field(default_factory=set)
    is_call: bool = False
    is_night: bool = False
    category: str = ""  # e.g., "ICU", "CLI", "NORA"

    def __hash__(self):
        return hash(self.code)


@dataclass
class Shift:
    """A specific shift assignment."""
    date: date
    shift_type: ShiftType
    resident: Resident
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    notes: str = ""

    def __hash__(self):
        return hash((self.date, self.shift_type.code, self.resident.name))


@dataclass
class SwapRequest:
    """A request to swap shifts between two residents."""
    requesting_resident: Resident
    target_resident: Resident
    shift_to_give: Shift
    shift_to_receive: Shift
    reason: str = ""
    status: str = "pending"  # pending, approved, rejected

    def is_valid(self) -> tuple[bool, str]:
        """Check if this swap request meets all requirements."""
        # Check PGY level for the shift being received
        if self.requesting_resident.pgy_level < self.shift_to_receive.shift_type.min_pgy_level:
            return False, f"Requesting resident is {self.requesting_resident.pgy_level.name}, but {self.shift_to_receive.shift_type.name} requires {self.shift_to_receive.shift_type.min_pgy_level.name}"

        # Check PGY level for the shift being given
        if self.target_resident.pgy_level < self.shift_to_give.shift_type.min_pgy_level:
            return False, f"Target resident is {self.target_resident.pgy_level.name}, but {self.shift_to_give.shift_type.name} requires {self.shift_to_give.shift_type.min_pgy_level.name}"

        # Check required rotations for requesting resident
        for rotation in self.shift_to_receive.shift_type.required_rotations:
            if not self.requesting_resident.has_completed_rotation(rotation):
                return False, f"Requesting resident has not completed required rotation: {rotation}"

        # Check required rotations for target resident
        for rotation in self.shift_to_give.shift_type.required_rotations:
            if not self.target_resident.has_completed_rotation(rotation):
                return False, f"Target resident has not completed required rotation: {rotation}"

        return True, "Swap is valid"


# Pre-defined shift types based on the screenshot
# These can be customized/extended via configuration
DEFAULT_SHIFT_TYPES = {
    "CA_ICU_CALL": ShiftType(
        name="CA ICU Call",
        code="CA_ICU_CALL",
        min_pgy_level=PGYLevel.PGY2,
        is_call=True,
        category="ICU"
    ),
    "CA_ICU_3_ELECTIVE": ShiftType(
        name="CA ICU 3 Elective",
        code="CA_ICU_3_ELECTIVE",
        min_pgy_level=PGYLevel.PGY3,
        category="ICU"
    ),
    "CA_SENIOR_NIGHT_CALL": ShiftType(
        name="CA Senior Night Call",
        code="CA_SENIOR_NIGHT_CALL",
        min_pgy_level=PGYLevel.PGY4,
        is_call=True,
        is_night=True,
        category="SENIOR"
    ),
    "CA_POST_CALL": ShiftType(
        name="CA Post Call",
        code="CA_POST_CALL",
        min_pgy_level=PGYLevel.PGY1,
        category="POST_CALL"
    ),
    "CA_CLI_NIGHT_CALL": ShiftType(
        name="CA CLI Night Call",
        code="CA_CLI_NIGHT_CALL",
        min_pgy_level=PGYLevel.PGY2,
        required_rotations={"OB"},
        is_call=True,
        is_night=True,
        category="CLI"
    ),
    "CA_CLI_DAYS": ShiftType(
        name="CA CLI Days",
        code="CA_CLI_DAYS",
        min_pgy_level=PGYLevel.PGY2,
        required_rotations={"OB"},
        category="CLI"
    ),
    "CA_JEOPARDY": ShiftType(
        name="CA Jeopardy",
        code="CA_JEOPARDY",
        min_pgy_level=PGYLevel.PGY2,
        category="JEOPARDY"
    ),
    "CA_ACT": ShiftType(
        name="CA ACT",
        code="CA_ACT",
        min_pgy_level=PGYLevel.PGY2,
        category="ACT"
    ),
    "CA_AMB_BLOCK": ShiftType(
        name="CA AMB- Block",
        code="CA_AMB_BLOCK",
        min_pgy_level=PGYLevel.PGY1,
        category="AMBULATORY"
    ),
    "CA_NORA": ShiftType(
        name="CA NORA",
        code="CA_NORA",
        min_pgy_level=PGYLevel.PGY2,
        category="NORA"
    ),
}


def normalize_shift_type_name(name: str) -> str:
    """Normalize a shift type name for matching."""
    return name.strip().upper().replace(" ", "_").replace("-", "_")


def get_shift_type(name: str) -> Optional[ShiftType]:
    """Look up a shift type by name, with fuzzy matching."""
    normalized = normalize_shift_type_name(name)

    # Direct match
    if normalized in DEFAULT_SHIFT_TYPES:
        return DEFAULT_SHIFT_TYPES[normalized]

    # Try matching the original names
    for code, shift_type in DEFAULT_SHIFT_TYPES.items():
        if normalize_shift_type_name(shift_type.name) == normalized:
            return shift_type

    # Fuzzy match - check if the name contains key terms
    name_lower = name.lower()
    for code, shift_type in DEFAULT_SHIFT_TYPES.items():
        if shift_type.name.lower() in name_lower or name_lower in shift_type.name.lower():
            return shift_type

    return None


# Registry for dynamically created shift types
_dynamic_shift_types: dict[str, ShiftType] = {}


def get_or_create_shift_type(name: str) -> ShiftType:
    """
    Get an existing shift type or create one with sensible defaults.

    Infers properties from the shift name:
    - "Night" -> is_night=True
    - "Call" -> is_call=True
    - "Senior" -> min_pgy_level=PGY3
    - "CLI" -> requires OB rotation
    - etc.
    """
    # First try to find existing
    existing = get_shift_type(name)
    if existing:
        return existing

    # Check dynamic registry
    code = normalize_shift_type_name(name)
    if code in _dynamic_shift_types:
        return _dynamic_shift_types[code]

    # Infer properties from name
    name_lower = name.lower()

    # Determine PGY level
    min_pgy = PGYLevel.PGY1
    if "senior" in name_lower:
        min_pgy = PGYLevel.PGY3
    elif "fellow" in name_lower:
        min_pgy = PGYLevel.FELLOW
    elif any(term in name_lower for term in ["icu", "cli", "cv ", "comer", "northshore", "jeopardy", "nora", "gor"]):
        min_pgy = PGYLevel.PGY2

    # Determine if night shift
    is_night = "night" in name_lower

    # Determine if call shift
    is_call = "call" in name_lower

    # Determine required rotations
    required_rotations: set[str] = set()
    if "cli" in name_lower:
        required_rotations.add("OB")

    # Determine category
    category = ""
    if "icu" in name_lower:
        category = "ICU"
    elif "cli" in name_lower:
        category = "CLI"
    elif "gor" in name_lower:
        category = "GOR"
    elif "cv" in name_lower or "cardiac" in name_lower:
        category = "CV"
    elif "comer" in name_lower:
        category = "COMER"
    elif "northshore" in name_lower:
        category = "NORTHSHORE"
    elif "cart" in name_lower:
        category = "CART"
    elif "senior" in name_lower:
        category = "SENIOR"
    elif "jeopardy" in name_lower:
        category = "JEOPARDY"
    elif "aps" in name_lower:
        category = "APS"
    elif "crna" in name_lower:
        category = "CRNA"
    elif "sim" in name_lower or "clin" in name_lower:
        category = "SIM"
    elif "fellow" in name_lower:
        category = "FELLOW"

    # Create the shift type
    shift_type = ShiftType(
        name=name,
        code=code,
        min_pgy_level=min_pgy,
        required_rotations=required_rotations,
        is_call=is_call,
        is_night=is_night,
        category=category
    )

    # Cache it
    _dynamic_shift_types[code] = shift_type

    return shift_type


def get_all_dynamic_shift_types() -> list[ShiftType]:
    """Return all dynamically created shift types."""
    return list(_dynamic_shift_types.values())
