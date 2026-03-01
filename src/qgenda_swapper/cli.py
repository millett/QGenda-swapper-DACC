"""Command-line interface for QGenda Swapper."""

import sys
import traceback
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Optional

import click
from rich.console import Console
from rich.panel import Panel
from rich.table import Table
from rich.text import Text

from .database import ScheduleDatabase
from .importer import (
    create_sample_csv,
    create_sample_residents_csv,
    import_calendar_auto,
    import_calendar_text,
    import_csv,
    import_excel_calendar,
    import_qgenda_export,
    import_residents_csv,
)
from .models import PGYLevel, get_shift_type
from .swap_finder import SwapFinder

console = Console()


def parse_date_arg(date_str: str) -> date:
    """Parse a date from command line argument."""
    for fmt in ["%Y-%m-%d", "%m/%d/%Y", "%m/%d/%y", "%m/%d"]:
        try:
            d = datetime.strptime(date_str, fmt)
            # If no year provided, assume current year
            if fmt == "%m/%d":
                d = d.replace(year=datetime.now().year)
            return d.date()
        except ValueError:
            continue
    raise click.BadParameter(f"Could not parse date: {date_str}")


def get_db(db_path: Optional[str] = None) -> ScheduleDatabase:
    """Get database instance."""
    if db_path:
        return ScheduleDatabase(Path(db_path))
    return ScheduleDatabase()


@click.group()
@click.option("--db", "db_path", help="Path to database file", envvar="QGENDA_DB")
@click.pass_context
def main(ctx, db_path: Optional[str]):
    """QGenda Swapper - Find and manage schedule swap opportunities."""
    ctx.ensure_object(dict)
    ctx.obj["db_path"] = db_path


@main.command()
@click.pass_context
def status(ctx):
    """Show database status and statistics."""
    db = get_db(ctx.obj.get("db_path"))
    stats = db.get_stats()
    current_user = db.get_current_user()

    console.print(Panel.fit(
        f"[bold]Database Location:[/bold] {db.db_path}\n"
        f"[bold]Residents:[/bold] {stats['residents']}\n"
        f"[bold]Shifts:[/bold] {stats['shifts']}\n"
        f"[bold]Date Range:[/bold] {stats['date_range'][0] or 'N/A'} to {stats['date_range'][1] or 'N/A'}\n"
        f"[bold]Current User:[/bold] {current_user.name if current_user else 'Not set'}",
        title="QGenda Swapper Status"
    ))


@main.command("import")
@click.argument("file", type=click.Path(exists=True))
@click.option("--format", "fmt", type=click.Choice(["auto", "csv", "qgenda"]), default="auto",
              help="Import format")
@click.option("--clear", is_flag=True, help="Clear existing shifts before import")
@click.pass_context
def import_cmd(ctx, file: str, fmt: str, clear: bool):
    """Import schedule data from a CSV file."""
    db = get_db(ctx.obj.get("db_path"))
    file_path = Path(file)

    if clear:
        db.clear_shifts()
        console.print("[yellow]Cleared existing shifts[/yellow]")

    try:
        if fmt == "qgenda" or (fmt == "auto" and "qgenda" in file.lower()):
            shifts = import_qgenda_export(file_path)
        else:
            shifts = import_csv(file_path)

        db.add_shifts_bulk(shifts)

        # Count unique residents
        residents = {s.resident.name for s in shifts}

        console.print(f"[green]Imported {len(shifts)} shifts for {len(residents)} residents[/green]")

    except Exception as e:
        console.print(f"[red]Error importing file: {e}[/red]")
        raise click.Abort()


@main.command("import-residents")
@click.argument("file", type=click.Path(exists=True))
@click.pass_context
def import_residents(ctx, file: str):
    """Import resident roster with rotation completions."""
    db = get_db(ctx.obj.get("db_path"))

    try:
        residents = import_residents_csv(Path(file))
        for resident in residents:
            db.add_resident(resident)

        console.print(f"[green]Imported {len(residents)} residents[/green]")

    except Exception as e:
        console.print(f"[red]Error importing file: {e}[/red]")
        raise click.Abort()


@main.command("import-calendar")
@click.argument("file", type=click.Path(exists=True), required=False)
@click.option("--clear", is_flag=True, help="Clear existing shifts before import")
@click.option("--paste", is_flag=True, help="Read from clipboard/stdin instead of file")
@click.pass_context
def import_calendar(ctx, file: Optional[str], clear: bool, paste: bool):
    """Import schedule from QGenda's weekly calendar grid export.

    Supports Excel files (.xlsx) or tab-separated text.
    The format should be a weekly grid with days as columns
    and assignments like "CA ICU Call  Millett (2)".

    Examples:

        qgenda import-calendar schedule.xlsx

        qgenda import-calendar --paste < schedule.txt
    """
    db = get_db(ctx.obj.get("db_path"))

    if clear:
        db.clear_shifts()
        console.print("[yellow]Cleared existing shifts[/yellow]")

    try:
        if paste or not file:
            # Read from stdin
            console.print("[dim]Paste schedule data and press Ctrl+D when done:[/dim]")
            text = sys.stdin.read()
            shifts = import_calendar_text(text)
        else:
            file_path = Path(file)
            if file_path.suffix.lower() in ['.xlsx', '.xls']:
                shifts = import_excel_calendar(file_path)
            else:
                shifts = import_calendar_auto(file_path)

        if not shifts:
            console.print("[yellow]No shifts found in the input[/yellow]")
            return

        db.add_shifts_bulk(shifts)

        # Count unique residents, dates, and shift types in single pass
        residents: set[str] = set()
        dates: set[date] = set()
        shift_type_counts: Counter[str] = Counter()

        for s in shifts:
            residents.add(s.resident.name)
            dates.add(s.date)
            shift_type_counts[s.shift_type.name] += 1

        console.print(f"[green]Imported {len(shifts)} shifts[/green]")
        console.print(f"  Residents: {len(residents)}")
        console.print(f"  Date range: {min(dates)} to {max(dates)}")
        console.print(f"  Shift types: {len(shift_type_counts)}")

        # Show some shift type stats (already counted - O(1) lookups)
        if len(shift_type_counts) <= 15:
            console.print("\n[dim]Shift types found:[/dim]")
            for st in sorted(shift_type_counts.keys()):
                console.print(f"  {st}: {shift_type_counts[st]}")

    except Exception as e:
        console.print(f"[red]Error importing: {e}[/red]")
        console.print(f"[dim]{traceback.format_exc()}[/dim]")
        raise click.Abort()


@main.command()
@click.argument("name")
@click.pass_context
def set_user(ctx, name: str):
    """Set the current user (yourself) for swap queries."""
    db = get_db(ctx.obj.get("db_path"))

    resident = db.get_resident(name)
    if not resident:
        # Try partial match
        all_residents = db.get_all_residents()
        matches = [r for r in all_residents if name.lower() in r.name.lower()]

        if len(matches) == 1:
            resident = matches[0]
        elif len(matches) > 1:
            console.print(f"[yellow]Multiple matches found:[/yellow]")
            for r in matches:
                console.print(f"  - {r.name} ({r.pgy_level.name})")
            return
        else:
            console.print(f"[red]Resident '{name}' not found[/red]")
            return

    db.set_current_user(resident.name)
    console.print(f"[green]Set current user to {resident.name} ({resident.pgy_level.name})[/green]")


@main.command()
@click.option("--pgy", type=int, help="Filter by PGY level")
@click.pass_context
def residents(ctx, pgy: Optional[int]):
    """List all residents."""
    db = get_db(ctx.obj.get("db_path"))
    all_residents = db.get_all_residents()

    if pgy:
        all_residents = [r for r in all_residents if r.pgy_level.value == pgy]

    if not all_residents:
        console.print("[yellow]No residents found[/yellow]")
        return

    table = Table(title="Residents")
    table.add_column("Name", style="cyan")
    table.add_column("PGY", style="magenta")
    table.add_column("Completed Rotations", style="green")
    table.add_column("Current User", style="yellow")

    for r in all_residents:
        rotations = ", ".join(sorted(r.completed_rotations)) if r.completed_rotations else "-"
        table.add_row(
            r.name,
            r.pgy_level.name,
            rotations,
            "Yes" if r.is_current_user else ""
        )

    console.print(table)


@main.command()
@click.option("--start", "start_date", help="Start date (YYYY-MM-DD or M/D)")
@click.option("--end", "end_date", help="End date (YYYY-MM-DD or M/D)")
@click.option("--resident", "-r", "resident_name", help="Filter by resident name")
@click.option("--type", "-t", "shift_type", help="Filter by shift type")
@click.option("--mine", is_flag=True, help="Show only current user's shifts")
@click.pass_context
def schedule(ctx, start_date: Optional[str], end_date: Optional[str],
             resident_name: Optional[str], shift_type: Optional[str], mine: bool):
    """View schedule with optional filters."""
    db = get_db(ctx.obj.get("db_path"))

    # Parse dates
    start = parse_date_arg(start_date) if start_date else None
    end = parse_date_arg(end_date) if end_date else None

    # Handle --mine flag
    if mine:
        current_user = db.get_current_user()
        if not current_user:
            console.print("[red]No current user set. Use 'qgenda set-user <name>' first.[/red]")
            return
        resident_name = current_user.name

    # Get shift type code if provided
    shift_type_code = None
    if shift_type:
        st = get_shift_type(shift_type)
        if st:
            shift_type_code = st.code

    shifts = db.get_shifts(
        start_date=start,
        end_date=end,
        resident_name=resident_name,
        shift_type_code=shift_type_code
    )

    if not shifts:
        console.print("[yellow]No shifts found matching criteria[/yellow]")
        return

    table = Table(title="Schedule")
    table.add_column("Date", style="cyan")
    table.add_column("Day", style="dim")
    table.add_column("Resident", style="green")
    table.add_column("PGY", style="magenta")
    table.add_column("Shift", style="yellow")
    table.add_column("Category", style="dim")

    current_date = None
    for shift in shifts:
        # Add visual separator between dates
        date_str = shift.date.strftime("%Y-%m-%d")
        day_str = shift.date.strftime("%a")

        # Highlight weekends
        if shift.date.weekday() >= 5:
            day_str = f"[bold red]{day_str}[/bold red]"

        if shift.date != current_date:
            current_date = shift.date
            table.add_row(
                date_str,
                day_str,
                shift.resident.name,
                shift.resident.pgy_level.name,
                shift.shift_type.name,
                shift.shift_type.category
            )
        else:
            table.add_row(
                "",
                "",
                shift.resident.name,
                shift.resident.pgy_level.name,
                shift.shift_type.name,
                shift.shift_type.category
            )

    console.print(table)


@main.command()
@click.argument("dates", nargs=-1, required=True)
@click.option("--pgy", type=int, help="Minimum PGY level")
@click.pass_context
def free(ctx, dates: tuple, pgy: Optional[int]):
    """Find residents who are free on given date(s)."""
    db = get_db(ctx.obj.get("db_path"))

    pgy_level = PGYLevel(pgy) if pgy else None

    for date_str in dates:
        target_date = parse_date_arg(date_str)
        free_residents = db.get_residents_free_on_date(target_date, pgy_level)

        console.print(f"\n[bold]Free on {target_date.strftime('%A, %B %d, %Y')}:[/bold]")

        if not free_residents:
            console.print("  [yellow]No residents found[/yellow]")
        else:
            for r in free_residents:
                style = "green" if r.is_current_user else ""
                rotations = f" (Rotations: {', '.join(r.completed_rotations)})" if r.completed_rotations else ""
                console.print(f"  [{style}]{r.name} ({r.pgy_level.name}){rotations}[/{style}]")


@main.command()
@click.argument("shift_date")
@click.option("--type", "-t", "shift_type", help="Shift type to swap")
@click.option("--target-dates", "-d", multiple=True, help="Preferred dates to swap to")
@click.option("--same-type", is_flag=True, help="Only show same shift type swaps")
@click.option("--window", default=30, help="Search window in days (default: 30)")
@click.option("--valid-only", is_flag=True, help="Show only valid swaps")
@click.pass_context
def find_swap(ctx, shift_date: str, shift_type: Optional[str],
              target_dates: tuple, same_type: bool, window: int, valid_only: bool):
    """Find swap opportunities for a shift on a given date."""
    db = get_db(ctx.obj.get("db_path"))
    finder = SwapFinder(db)

    current_user = db.get_current_user()
    if not current_user:
        console.print("[red]No current user set. Use 'qgenda set-user <name>' first.[/red]")
        return

    target_date = parse_date_arg(shift_date)

    # Get the user's shifts on that date
    my_shifts = db.get_shifts(
        start_date=target_date,
        end_date=target_date,
        resident_name=current_user.name
    )

    if shift_type:
        st = get_shift_type(shift_type)
        if st:
            my_shifts = [s for s in my_shifts if s.shift_type.code == st.code]

    if not my_shifts:
        console.print(f"[yellow]No shifts found for {current_user.name} on {target_date}[/yellow]")
        return

    # Parse target dates
    parsed_target_dates = [parse_date_arg(d) for d in target_dates] if target_dates else None

    for shift in my_shifts:
        console.print(f"\n[bold]Finding swaps for: {shift.shift_type.name} on {shift.date}[/bold]")

        opportunities = finder.find_swaps_for_shift(
            shift=shift,
            target_dates=parsed_target_dates,
            same_shift_type_only=same_type,
            search_window_days=window
        )

        if valid_only:
            opportunities = [o for o in opportunities if o.is_valid]

        if not opportunities:
            console.print("  [yellow]No swap opportunities found[/yellow]")
            continue

        table = Table()
        table.add_column("Partner", style="cyan")
        table.add_column("Their Shift", style="yellow")
        table.add_column("Their Date", style="green")
        table.add_column("Valid", style="magenta")
        table.add_column("Notes", style="dim")

        for opp in opportunities[:20]:  # Limit to top 20
            valid_str = "[green]Yes[/green]" if opp.is_valid else "[red]No[/red]"
            table.add_row(
                f"{opp.partner.name} ({opp.partner.pgy_level.name})",
                opp.their_shift.shift_type.name,
                opp.their_shift.date.strftime("%m/%d (%a)"),
                valid_str,
                opp.reason if not opp.is_valid else ""
            )

        console.print(table)


@main.command()
@click.argument("dates", nargs=-1, required=True)
@click.option("--preferred", "-p", multiple=True, help="Preferred replacement dates")
@click.option("--window", default=60, help="Search window in days (default: 60)")
@click.pass_context
def plan_swap(ctx, dates: tuple, preferred: tuple, window: int):
    """Plan swaps to get specific dates off (like planning a trip)."""
    db = get_db(ctx.obj.get("db_path"))
    finder = SwapFinder(db)

    current_user = db.get_current_user()
    if not current_user:
        console.print("[red]No current user set. Use 'qgenda set-user <name>' first.[/red]")
        return

    dates_off = [parse_date_arg(d) for d in dates]
    preferred_dates = [parse_date_arg(d) for d in preferred] if preferred else None

    console.print(Panel.fit(
        f"[bold]Planning time off for {current_user.name}[/bold]\n"
        f"Dates needed off: {', '.join(d.strftime('%m/%d') for d in dates_off)}",
        title="Swap Planner"
    ))

    result = finder.suggest_complex_swap(
        resident_name=current_user.name,
        dates_need_off=dates_off
    )

    if not result["your_shifts_on_those_dates"]:
        console.print("\n[green]Good news! You don't have any shifts on those dates.[/green]")
        return

    console.print(f"\n[bold]Your shifts on requested dates:[/bold]")
    for shift in result["your_shifts_on_those_dates"]:
        console.print(f"  - {shift.date.strftime('%m/%d (%a)')}: {shift.shift_type.name}")

    if result["suggested_swaps"]:
        console.print(f"\n[bold]Suggested swaps:[/bold]")
        for swap_info in result["suggested_swaps"]:
            shift = swap_info["shift_to_swap"]
            console.print(f"\n  [cyan]{shift.shift_type.name} on {shift.date.strftime('%m/%d')}:[/cyan]")

            table = Table(show_header=True, box=None)
            table.add_column("Partner")
            table.add_column("Their Shift")
            table.add_column("Date")

            for opp in swap_info["best_options"][:5]:
                table.add_row(
                    f"{opp.partner.name} ({opp.partner.pgy_level.name})",
                    opp.their_shift.shift_type.name,
                    opp.their_shift.date.strftime("%m/%d (%a)")
                )

            console.print(table)

    if result["still_need_coverage"]:
        console.print(f"\n[red]Shifts still needing coverage (no valid swaps found):[/red]")
        for shift in result["still_need_coverage"]:
            console.print(f"  - {shift.date.strftime('%m/%d')}: {shift.shift_type.name}")

    for note in result["notes"]:
        console.print(f"\n[dim]Note: {note}[/dim]")


@main.command()
@click.argument("shift_date")
@click.option("--type", "-t", "shift_type", required=True, help="Shift type")
@click.pass_context
def who_can_cover(ctx, shift_date: str, shift_type: str):
    """Find who can cover a specific shift."""
    db = get_db(ctx.obj.get("db_path"))
    finder = SwapFinder(db)

    target_date = parse_date_arg(shift_date)
    st = get_shift_type(shift_type)

    if not st:
        console.print(f"[red]Unknown shift type: {shift_type}[/red]")
        return

    # Get the actual shift if it exists
    shifts = db.get_shifts(start_date=target_date, end_date=target_date)
    shift = None
    for s in shifts:
        if s.shift_type.code == st.code:
            shift = s
            break

    if not shift:
        console.print(f"[yellow]No {st.name} shift found on {target_date}[/yellow]")
        return

    console.print(f"\n[bold]Who can cover {shift.shift_type.name} on {shift.date}?[/bold]")
    console.print(f"Currently assigned to: {shift.resident.name}")

    results = finder.find_who_can_cover(shift)

    table = Table()
    table.add_column("Resident", style="cyan")
    table.add_column("PGY", style="magenta")
    table.add_column("Available", style="green")
    table.add_column("Notes", style="dim")

    for resident, can_cover, reason in results:
        available = "[green]Yes[/green]" if can_cover else "[red]No[/red]"
        table.add_row(
            resident.name,
            resident.pgy_level.name,
            available,
            reason if not can_cover else ""
        )

    console.print(table)


@main.command()
@click.option("--output", "-o", type=click.Path(), help="Output directory")
@click.pass_context
def sample(ctx, output: Optional[str]):
    """Generate sample CSV files showing the expected format."""
    output_dir = Path(output) if output else Path(".")

    schedule_path = output_dir / "sample_schedule.csv"
    residents_path = output_dir / "sample_residents.csv"

    create_sample_csv(schedule_path)
    create_sample_residents_csv(residents_path)

    console.print(f"[green]Created sample files:[/green]")
    console.print(f"  - {schedule_path}")
    console.print(f"  - {residents_path}")
    console.print("\n[dim]Edit these files with your actual data, then import with:[/dim]")
    console.print(f"  qgenda import {schedule_path}")
    console.print(f"  qgenda import-residents {residents_path}")


@main.command()
@click.pass_context
def shift_types(ctx):
    """List all configured shift types and their requirements."""
    db = get_db(ctx.obj.get("db_path"))
    types = db.get_all_shift_types()

    table = Table(title="Shift Types")
    table.add_column("Name", style="cyan")
    table.add_column("Code", style="dim")
    table.add_column("Min PGY", style="magenta")
    table.add_column("Required Rotations", style="yellow")
    table.add_column("Call", style="green")
    table.add_column("Night", style="blue")
    table.add_column("Category", style="dim")

    for st in types:
        rotations = ", ".join(st.required_rotations) if st.required_rotations else "-"
        table.add_row(
            st.name,
            st.code,
            st.min_pgy_level.name,
            rotations,
            "Yes" if st.is_call else "",
            "Yes" if st.is_night else "",
            st.category
        )

    console.print(table)


if __name__ == "__main__":
    main()
