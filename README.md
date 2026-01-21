# QGenda Swapper for DACC

A CLI tool for finding and analyzing schedule swap opportunities in QGenda. Built for residency programs where the QGenda interface makes complex swap planning difficult.

## The Problem

You're on CA CLI Days on 5/2-5/3 but want to go to Vancouver that weekend. You need to:
1. Find someone who can take your CLI shifts (requires OB rotation completion)
2. Find someone willing to swap weekends
3. Maybe swap your 4/30 night call for a 4/30 day shift so you can leave 5/1

QGenda's interface doesn't help with these multi-step swap scenarios. This tool does.

## Installation

```bash
# Clone the repository
git clone https://github.com/your-org/QGenda-swapper-DACC.git
cd QGenda-swapper-DACC

# Install in development mode
pip install -e .

# Or install with development dependencies
pip install -e ".[dev]"
```

## Quick Start

### 1. Generate sample files to see the expected format

```bash
qgenda sample
```

This creates `sample_schedule.csv` and `sample_residents.csv` showing the expected format.

### 2. Prepare your data

Since you don't have API access, you'll need to export or manually create CSV files:

**Schedule CSV** (Date, Staff, Task):
```csv
Date,Staff,Task
2026-01-21,Kadoor (3),CA ICU Call
2026-01-21,Lee (3),CA CLI Night Call
2026-01-22,Smith (4),CA Senior Night Call
```

**Residents CSV** (Name, PGY, Email, Completed Rotations):
```csv
Name,PGY,Email,Completed Rotations
Kadoor,3,kadoor@hospital.edu,"OB,Cardiac"
Lee,3,lee@hospital.edu,"OB,Peds"
Smith,4,smith@hospital.edu,"OB,Cardiac,Neuro,ICU"
```

### 3. Import your data

```bash
qgenda import schedule.csv
qgenda import-residents residents.csv
```

### 4. Set yourself as the current user

```bash
qgenda set-user "Lee"
```

### 5. Start finding swaps!

```bash
# See who's free on a date
qgenda free 5/2

# Find swaps for your shift on 5/2
qgenda find-swap 5/2

# Plan time off for a trip (the Vancouver scenario!)
qgenda plan-swap 5/2 5/3 --preferred 4/25 4/26

# See who can cover a specific shift
qgenda who-can-cover 5/2 --type "CLI Night Call"
```

## Commands

### Data Management

| Command | Description |
|---------|-------------|
| `qgenda status` | Show database status and statistics |
| `qgenda import <file>` | Import schedule from CSV |
| `qgenda import-residents <file>` | Import resident roster with rotation info |
| `qgenda set-user <name>` | Set yourself as the current user |
| `qgenda sample` | Generate sample CSV files |

### Viewing Schedules

| Command | Description |
|---------|-------------|
| `qgenda schedule` | View full schedule |
| `qgenda schedule --mine` | View only your shifts |
| `qgenda schedule --start 5/1 --end 5/7` | View schedule for date range |
| `qgenda schedule -r "Smith"` | View a specific resident's schedule |
| `qgenda residents` | List all residents |
| `qgenda shift-types` | List shift types and requirements |

### Finding Swaps

| Command | Description |
|---------|-------------|
| `qgenda free <date>` | Find who's free on a date |
| `qgenda find-swap <date>` | Find swap opportunities for your shift |
| `qgenda find-swap <date> --valid-only` | Show only valid swaps |
| `qgenda plan-swap <date1> <date2> ...` | Plan swaps for multiple days off |
| `qgenda who-can-cover <date> -t <type>` | Find who can cover a specific shift |

## Swap Rules

The tool enforces these swap rules:

### PGY Level Requirements
- **CA Senior Night Call**: PGY4+ only
- **CA ICU 3 Elective**: PGY3+ only
- **CA CLI Night Call / CLI Days**: PGY2+ with OB rotation
- **Most other shifts**: PGY1+

### Rotation Requirements
- **CLI shifts** (CA CLI Night Call, CA CLI Days): Requires OB rotation completion

### Additional Checks
- Verifies neither party has conflicting shifts on swap dates
- Validates both directions of the swap

## Data Storage

Data is stored locally in SQLite at `~/.qgenda_swapper/schedule.db`. You can specify a different location:

```bash
qgenda --db /path/to/database.db status
```

Or set the environment variable:
```bash
export QGENDA_DB=/path/to/database.db
```

## Example: Planning the Vancouver Trip

```bash
# Set yourself as the user
qgenda set-user "YourName"

# See what shifts you have that weekend
qgenda schedule --mine --start 5/1 --end 5/3

# Plan the swap - find options for getting 5/2 and 5/3 off
qgenda plan-swap 5/2 5/3

# Maybe also want to swap your 4/30 night call to a day shift
qgenda find-swap 4/30 --type "night call"

# See who's free on 5/1 if you need a one-way coverage
qgenda free 5/1 --pgy 3
```

## Future Plans

- [ ] Web interface for department-wide use
- [ ] Integration with QGenda API (when credentials available)
- [ ] Swap request tracking and notifications
- [ ] Calendar export (ICS)
- [ ] Multi-step swap chain suggestions

## Contributing

This tool was built by DACC residents, for DACC residents. Contributions welcome!

## License

MIT
