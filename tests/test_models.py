"""Tests for data models."""

import pytest
from datetime import date

from qgenda_swapper.models import (
    PGYLevel,
    Resident,
    ShiftType,
    Shift,
    SwapRequest,
    get_shift_type,
    normalize_shift_type_name,
)


class TestPGYLevel:
    def test_from_string_numeric(self):
        assert PGYLevel.from_string("3") == PGYLevel.PGY3
        assert PGYLevel.from_string("1") == PGYLevel.PGY1

    def test_from_string_with_prefix(self):
        assert PGYLevel.from_string("PGY3") == PGYLevel.PGY3
        assert PGYLevel.from_string("pgy2") == PGYLevel.PGY2

    def test_from_string_with_parens(self):
        assert PGYLevel.from_string("(3)") == PGYLevel.PGY3

    def test_comparison(self):
        assert PGYLevel.PGY4 > PGYLevel.PGY3
        assert PGYLevel.PGY3 >= PGYLevel.PGY3
        assert PGYLevel.PGY2 < PGYLevel.PGY3


class TestResident:
    def test_has_completed_rotation(self):
        resident = Resident(
            name="Test",
            pgy_level=PGYLevel.PGY3,
            completed_rotations={"OB", "Cardiac"}
        )
        assert resident.has_completed_rotation("OB")
        assert resident.has_completed_rotation("ob")  # Case insensitive
        assert not resident.has_completed_rotation("Neuro")


class TestShiftType:
    def test_get_shift_type(self):
        st = get_shift_type("CA CLI Night Call")
        assert st is not None
        assert st.code == "CA_CLI_NIGHT_CALL"
        assert "OB" in st.required_rotations

    def test_get_shift_type_fuzzy(self):
        st = get_shift_type("CLI Night Call")
        assert st is not None
        assert "CLI" in st.name

    def test_normalize_shift_type_name(self):
        assert normalize_shift_type_name("CA ICU Call") == "CA_ICU_CALL"
        assert normalize_shift_type_name("CA AMB- Block") == "CA_AMB__BLOCK"


class TestSwapRequest:
    def test_valid_swap(self):
        resident1 = Resident(
            name="Res1",
            pgy_level=PGYLevel.PGY3,
            completed_rotations={"OB"}
        )
        resident2 = Resident(
            name="Res2",
            pgy_level=PGYLevel.PGY3,
            completed_rotations={"OB"}
        )
        shift_type = ShiftType(
            name="Test Shift",
            code="TEST",
            min_pgy_level=PGYLevel.PGY2,
            required_rotations={"OB"}
        )
        shift1 = Shift(date=date(2026, 1, 21), shift_type=shift_type, resident=resident1)
        shift2 = Shift(date=date(2026, 1, 22), shift_type=shift_type, resident=resident2)

        swap = SwapRequest(
            requesting_resident=resident1,
            target_resident=resident2,
            shift_to_give=shift1,
            shift_to_receive=shift2
        )

        is_valid, reason = swap.is_valid()
        assert is_valid
        assert reason == "Swap is valid"

    def test_invalid_swap_pgy_level(self):
        resident1 = Resident(name="Res1", pgy_level=PGYLevel.PGY3)
        resident2 = Resident(name="Res2", pgy_level=PGYLevel.PGY3)

        senior_call = ShiftType(
            name="Senior Call",
            code="SENIOR",
            min_pgy_level=PGYLevel.PGY4
        )
        regular_shift = ShiftType(
            name="Regular",
            code="REG",
            min_pgy_level=PGYLevel.PGY1
        )

        shift1 = Shift(date=date(2026, 1, 21), shift_type=regular_shift, resident=resident1)
        shift2 = Shift(date=date(2026, 1, 22), shift_type=senior_call, resident=resident2)

        swap = SwapRequest(
            requesting_resident=resident1,
            target_resident=resident2,
            shift_to_give=shift1,
            shift_to_receive=shift2
        )

        is_valid, reason = swap.is_valid()
        assert not is_valid
        assert "PGY4" in reason

    def test_invalid_swap_missing_rotation(self):
        resident1 = Resident(
            name="Res1",
            pgy_level=PGYLevel.PGY3,
            completed_rotations=set()  # No OB
        )
        resident2 = Resident(
            name="Res2",
            pgy_level=PGYLevel.PGY3,
            completed_rotations={"OB"}
        )

        cli_shift = ShiftType(
            name="CLI",
            code="CLI",
            min_pgy_level=PGYLevel.PGY2,
            required_rotations={"OB"}
        )

        shift1 = Shift(date=date(2026, 1, 21), shift_type=cli_shift, resident=resident1)
        shift2 = Shift(date=date(2026, 1, 22), shift_type=cli_shift, resident=resident2)

        swap = SwapRequest(
            requesting_resident=resident1,
            target_resident=resident2,
            shift_to_give=shift1,
            shift_to_receive=shift2
        )

        is_valid, reason = swap.is_valid()
        assert not is_valid
        assert "OB" in reason
