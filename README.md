# FinTrack

A local financial data analytics platform for tracking income, expenses, investments, budgets, and account-level transactions in Indian rupees.

## Run

```powershell
cd Fintrack
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
py app.py
```

Open http://127.0.0.1:5001.

## Import format

You can add a transaction directly from the Quick Entry form, and the dashboard refreshes to the transaction's month immediately. CSV and Excel files should contain:

`date, description, category, type, amount`

Optional column: `account`.

`type` must be `income`, `expense`, or `investment`. The SQLite database is created locally as `fintrack.db` and is ignored by Git.

Budget categories show a warning when they reach 80% and an overspending meme when they cross 100%.
