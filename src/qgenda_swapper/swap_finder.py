"""Find swap opportunities that meet all constraints."""

from dataclasses import dataclass
from datetime import date, timedelta
from typing import Optional

from .database import ScheduleDatabase
from .models import PGYLevel, Resident, Shift, ShiftType, SwapRequest


@dataclass
class SwapOpportunity:
    """A potential swap opportunity with validation details."""
    your_shift: Shift
    their_shift: Shift
    partner: Resident
    is_valid: bool
    reason: str
    score: float = 0.0  # Higher is better

    def __str__(self):
        status = "VALID" if self.is_valid else "INVALID"
        return (
            f"[{status}] Swap your {self.your_shift.shift_type.name} on {self.your_shift.date} "
            f"with {self.partner.name}'s {self.their_shift.shift_type.name} on {self.their_shift.date}"
            + (f" - {self.reason}" if not self.is_valid else "")
        )


class SwapFinder:
    """Find and validate swap opportunities."""

    def __init__(self, db: ScheduleDatabase):
        self.db = db

    def can_cover_shift(self, resident: Resident, shift_type: ShiftType) -> tuple[bool, str]:
        """Check if a resident can cover a specific shift type."""
        # Check PGY level
        if resident.pgy_level < shift_type.min_pgy_level:
            return False, f"Requires {shift_type.min_pgy_level.name}, resident is {resident.pgy_level.name}"

        # Check required rotations
        for rotation in shift_type.required_rotations:
            if not resident.has_completed_rotation(rotation):
                return False, f"Requires {rotation} rotation completion"

        return True, "OK"

    def find_swaps_for_shift(
        self,
        shift: Shift,
        target_dates: Optional[list[date]] = None,
        same_shift_type_only: bool = False,
        search_window_days: int = 30
    ) -> list[SwapOpportunity]:
        """
        Find potential swap partners for a specific shift.

        Args:
            shift: The shift you want to swap away
            target_dates: Specific dates you'd want to work instead (optional)
            same_shift_type_only: Only look for same shift type swaps
            search_window_days: How many days to search forward/backward
        """
        opportunities = []
        current_resident = shift.resident

        # Determine date range to search
        if target_dates:
            dates_to_check = target_dates
        else:
            start = shift.date - timedelta(days=search_window_days)
            end = shift.date + timedelta(days=search_window_days)
            dates_to_check = None  # Will use date range query

        # Get potential shifts to swap with
        if dates_to_check:
            all_shifts = []
            for d in dates_to_check:
                all_shifts.extend(self.db.get_shifts(start_date=d, end_date=d))
        else:
            all_shifts = self.db.get_shifts(
                start_date=shift.date - timedelta(days=search_window_days),
                end_date=shift.date + timedelta(days=search_window_days)
            )

        # Filter to potential swap partners
        for their_shift in all_shifts:
            # Skip own shifts
            if their_shift.resident.name == current_resident.name:
                continue

            # Skip same date (need to swap different dates)
            if their_shift.date == shift.date:
                continue

            # Check shift type filter
            if same_shift_type_only and their_shift.shift_type.code != shift.shift_type.code:
                continue

            # Validate the swap
            # 1. Can they cover your shift?
            can_cover_yours, reason_yours = self.can_cover_shift(
                their_shift.resident, shift.shift_type
            )

            # 2. Can you cover their shift?
            can_cover_theirs, reason_theirs = self.can_cover_shift(
                current_resident, their_shift.shift_type
            )

            # 3. Check if either person already has a shift on the swap dates
            your_shifts_on_their_date = self.db.get_shifts(
                start_date=their_shift.date,
                end_date=their_shift.date,
                resident_name=current_resident.name
            )
            their_shifts_on_your_date = self.db.get_shifts(
                start_date=shift.date,
                end_date=shift.date,
                resident_name=their_shift.resident.name
            )

            # Determine validity
            is_valid = True
            reasons = []

            if not can_cover_yours:
                is_valid = False
                reasons.append(f"They can't cover yours: {reason_yours}")

            if not can_cover_theirs:
                is_valid = False
                reasons.append(f"You can't cover theirs: {reason_theirs}")

            if your_shifts_on_their_date:
                # You already have a shift on the date you'd be picking up
                existing = your_shifts_on_their_date[0].shift_type.name
                is_valid = False
                reasons.append(f"You already have {existing} on {their_shift.date}")

            if their_shifts_on_your_date:
                # They already have another shift on your date
                # This might be OK if it's the shift they're giving up
                other_shifts = [s for s in their_shifts_on_your_date
                               if s.shift_type.code != their_shift.shift_type.code]
                if other_shifts:
                    existing = other_shifts[0].shift_type.name
                    is_valid = False
                    reasons.append(f"They have {existing} on {shift.date}")

            reason = "; ".join(reasons) if reasons else "Valid swap"

            # Calculate a score (higher = better match)
            score = 0.0
            if is_valid:
                score = 10.0
                # Prefer same shift type
                if their_shift.shift_type.code == shift.shift_type.code:
                    score += 5.0
                # Prefer closer dates
                days_apart = abs((their_shift.date - shift.date).days)
                score -= days_apart * 0.1
                # Prefer same PGY level
                if their_shift.resident.pgy_level == current_resident.pgy_level:
                    score += 2.0

            opportunities.append(SwapOpportunity(
                your_shift=shift,
                their_shift=their_shift,
                partner=their_shift.resident,
                is_valid=is_valid,
                reason=reason,
                score=score
            ))

        # Sort by score (best first)
        opportunities.sort(key=lambda x: x.score, reverse=True)

        return opportunities

    def find_swaps_for_dates(
        self,
        resident_name: str,
        dates_to_swap_away: list[date],
        preferred_replacement_dates: Optional[list[date]] = None,
        search_window_days: int = 30
    ) -> list[SwapOpportunity]:
        """
        Find swap opportunities for multiple dates you want off.

        This is the high-level function for queries like:
        "I want to swap away my shifts on 5/2-5/3 for something else"
        """
        all_opportunities = []

        # Get all your shifts on the dates you want to swap
        for swap_date in dates_to_swap_away:
            my_shifts = self.db.get_shifts(
                start_date=swap_date,
                end_date=swap_date,
                resident_name=resident_name
            )

            for shift in my_shifts:
                opportunities = self.find_swaps_for_shift(
                    shift=shift,
                    target_dates=preferred_replacement_dates,
                    search_window_days=search_window_days
                )
                all_opportunities.extend(opportunities)

        # Sort by score
        all_opportunities.sort(key=lambda x: x.score, reverse=True)

        return all_opportunities

    def find_who_can_cover(
        self,
        shift: Shift,
        check_schedule_conflicts: bool = True
    ) -> list[tuple[Resident, bool, str]]:
        """
        Find all residents who could potentially cover a shift.

        Returns list of (resident, can_cover, reason) tuples.
        """
        results = []
        all_residents = self.db.get_all_residents()

        for resident in all_residents:
            # Skip the person currently assigned
            if resident.name == shift.resident.name:
                continue

            can_cover, reason = self.can_cover_shift(resident, shift.shift_type)

            if can_cover and check_schedule_conflicts:
                # Check if they already have a shift that day
                their_shifts = self.db.get_shifts(
                    start_date=shift.date,
                    end_date=shift.date,
                    resident_name=resident.name
                )
                if their_shifts:
                    can_cover = False
                    existing = their_shifts[0].shift_type.name
                    reason = f"Already has {existing} on {shift.date}"

            results.append((resident, can_cover, reason))

        # Sort: available first, then by PGY level
        results.sort(key=lambda x: (not x[1], -x[0].pgy_level.value, x[0].name))

        return results

    def find_weekend_swaps(
        self,
        resident_name: str,
        weekend_date: date,  # Any date in the weekend
        search_months: int = 2
    ) -> list[SwapOpportunity]:
        """
        Find opportunities to swap an entire weekend with someone.

        This looks for cases where you can swap your weekend with another
        resident's weekend shifts.
        """
        # Determine the weekend dates (Sat/Sun)
        days_since_saturday = (weekend_date.weekday() + 2) % 7
        saturday = weekend_date - timedelta(days=days_since_saturday)
        sunday = saturday + timedelta(days=1)

        # Get your shifts for that weekend
        my_weekend_shifts = self.db.get_shifts(
            start_date=saturday,
            end_date=sunday,
            resident_name=resident_name
        )

        if not my_weekend_shifts:
            return []

        opportunities = []
        search_start = saturday - timedelta(days=search_months * 30)
        search_end = saturday + timedelta(days=search_months * 30)

        # Get all weekend shifts in the search range
        all_shifts = self.db.get_shifts(start_date=search_start, end_date=search_end)

        # Group shifts by weekend and resident
        weekend_shifts_by_resident: dict[str, dict[date, list[Shift]]] = {}
        for shift in all_shifts:
            if shift.resident.name == resident_name:
                continue
            # Determine if this is a weekend shift
            if shift.date.weekday() in (5, 6):  # Sat=5, Sun=6
                resident = shift.resident.name
                if resident not in weekend_shifts_by_resident:
                    weekend_shifts_by_resident[resident] = {}
                if shift.date not in weekend_shifts_by_resident[resident]:
                    weekend_shifts_by_resident[resident][shift.date] = []
                weekend_shifts_by_resident[resident][shift.date].append(shift)

        # Look for matching weekends to swap
        for partner_name, partner_weekends in weekend_shifts_by_resident.items():
            for shift_date, partner_shifts in partner_weekends.items():
                # Skip our target weekend
                if shift_date in (saturday, sunday):
                    continue

                # For simplicity, create opportunities for each shift pair
                for my_shift in my_weekend_shifts:
                    for their_shift in partner_shifts:
                        opps = self.find_swaps_for_shift(
                            shift=my_shift,
                            target_dates=[their_shift.date]
                        )
                        opportunities.extend(opps)

        opportunities.sort(key=lambda x: x.score, reverse=True)
        return opportunities

    def suggest_complex_swap(
        self,
        resident_name: str,
        dates_need_off: list[date],
        constraints: Optional[dict] = None
    ) -> dict:
        """
        Handle complex swap scenarios like the Vancouver trip example.

        This method tries to find a combination of swaps that would give
        the resident the requested days off.
        """
        constraints = constraints or {}

        result = {
            "dates_requested": dates_need_off,
            "your_shifts_on_those_dates": [],
            "suggested_swaps": [],
            "still_need_coverage": [],
            "notes": []
        }

        # Find what shifts you have on the dates you need off
        for d in dates_need_off:
            shifts = self.db.get_shifts(
                start_date=d,
                end_date=d,
                resident_name=resident_name
            )
            for shift in shifts:
                result["your_shifts_on_those_dates"].append(shift)

                # Find swap opportunities for each shift
                opportunities = self.find_swaps_for_shift(
                    shift=shift,
                    search_window_days=60
                )

                valid_opps = [o for o in opportunities if o.is_valid]

                if valid_opps:
                    result["suggested_swaps"].append({
                        "shift_to_swap": shift,
                        "best_options": valid_opps[:5]  # Top 5 options
                    })
                else:
                    result["still_need_coverage"].append(shift)
                    result["notes"].append(
                        f"No valid swap found for {shift.shift_type.name} on {shift.date}. "
                        f"Consider asking someone to just cover (no swap)."
                    )

        if not result["your_shifts_on_those_dates"]:
            result["notes"].append("You don't have any shifts scheduled on those dates!")

        return result
