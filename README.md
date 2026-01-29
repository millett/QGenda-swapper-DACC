# QGenda Swap Finder

A Streamlit app for finding optimal shift swap candidates from QGenda schedule exports. Built for anesthesia residents but adaptable to any QGenda-based scheduling.

## Features

### My Schedule Dashboard
- At-a-glance view of upcoming shifts with visual icons
- Key metrics: next call, total calls, day shifts, days off
- Weekly breakdown of your schedule density

### Golden Weekends Finder
- Find weekends where you AND your friends are completely off
- Perfect for planning trips or group activities
- Filter by "I'm off" and minimum friends available

### Trip Planner
- Enter trip dates to see all blocking shifts
- Find "package deals" - people who can cover multiple shifts
- Prioritizes friends from your list

### Weekend Swap Finder
- Find someone to swap entire weekends with
- Smart "ease" scoring (Easy/Moderate/Hard sell/Very hard)
- Considers night preferences and vacation conflicts
- **Draft message generator** with tone-appropriate templates

### Who's Free
- Check who's available on any specific date
- Filter to friends only

### Friends List
- Maintain a list of preferred swap partners
- Mark friends who prefer night shifts (affects swap ease calculation)
- Add notes for each friend

### Swap Ledger
- Track who owes whom a swap
- Never forget a favor owed!

## Quick Start

### Local Development

1. Clone the repo:
   ```bash
   git clone https://github.com/YOUR_USERNAME/qgenda-swap-finder.git
   cd qgenda-swap-finder
   ```

2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

3. Run the app:
   ```bash
   streamlit run app.py
   ```

4. Open http://localhost:8501 in your browser

5. Upload your QGenda Excel export (see below)

### Deploying to Streamlit Cloud (Free)

1. Push this repo to GitHub

2. Go to [share.streamlit.io](https://share.streamlit.io)

3. Click "New app" and connect your GitHub repo

4. Set:
   - Repository: `your-username/qgenda-swap-finder`
   - Branch: `main`
   - Main file path: `app.py`

5. Click "Deploy" - your app will be live in ~2 minutes!

## How to Export from QGenda

1. Log into QGenda
2. Go to **Schedule** view
3. Select the date range you want (recommend 3-6 months)
4. Click **Export** → **Excel**
5. Upload the `.xlsx` file to the app

## Configuration

### Friends List
Your friends list is stored locally in `friends.json`. Add friends through the app's "Friends List" tab.

### Swap Ledger
Swap debts are stored in `swap_ledger.json`. Manage through the "Swap Ledger" tab.

**Note:** These files are gitignored by default since they contain personal data. On Streamlit Cloud, they'll reset on each deploy (consider this a feature - no stale data!).

## Shift Categories

The app recognizes these QGenda shift types:

**Call Shifts** (trigger post-call logic):
- CA CLI Night Call, CA Senior Night Call
- CA GOR1/GOR2 Night Call, CA CART Night Call
- CA CV Call, CA COMER Call, CA ICU Call
- CA Northshore Call

**Day Shifts:**
- CA GOR, CA AMB, CA OB, CA PEDS, CA Ortho
- CA CTICU, CA SICU, CA CV Cardiac, CA Neuro
- And more...

**Unavailable:**
- CA Vacation, CA Post Call, CA Sick, CA Excused

To customize for your program, edit the shift sets in `swap_finder.py`.

## Tech Stack

- **Streamlit** - Web framework
- **Pandas** - Data manipulation
- **openpyxl** - Excel file parsing

## License

MIT - Use freely, modify as needed.

## Contributing

PRs welcome! Ideas for future features:
- Calendar view integration
- Slack/email notifications
- Historical swap analytics
- Multi-user support with authentication
