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

## Accounts and privacy

Guests see the built-in sample dashboard only. Register at `/register` to create a private workspace, then log in at `/login` to add transactions, budgets, or imports. Passwords are stored as hashes, and every personal transaction and budget is scoped to its account. The sample rows remain anonymous demo data and are never copied into a user's account.

For a public deployment, set a strong random `SECRET_KEY`, use HTTPS, and add a real production server and persistent database. Do not expose personal finance data publicly without authentication and secure hosting.

The owner-only registration report is downloaded from `/admin/registrations`. Configure the owner credentials before starting the app:

```powershell
$env:FINTRACK_ADMIN_EMAIL = "your-owner-email@example.com"
$env:FINTRACK_ADMIN_PASSWORD = "use-a-long-owner-password"
$env:FINTRACK_SECRET_KEY = "use-a-long-random-secret"
py app.py
```

Open `/admin/registrations` with those credentials in the browser. Every successful registration refreshes `registrations.xlsx` in the FinTrack folder. Never publish that file or share the owner credentials.

You can also open `registrations.xlsx` directly from the FinTrack folder in Excel; no web endpoint is needed. To receive an email for each new registration, configure SMTP. For Gmail, use an App Password rather than your normal Gmail password:

```powershell
$env:FINTRACK_OWNER_EMAIL = "saikiranbavge525@gmail.com"
$env:FINTRACK_SMTP_HOST = "smtp.gmail.com"
$env:FINTRACK_SMTP_PORT = "587"
$env:FINTRACK_SMTP_USER = "saikiranbavge525@gmail.com"
$env:FINTRACK_SMTP_PASSWORD = "your-16-character-gmail-app-password"
py app.py
```

Email is optional: if these SMTP settings are absent, registrations still work and the Excel report is still updated. Never put the App Password in source code or commit it to Git.

## Import format

You can add a transaction directly from the Quick Entry form, and the dashboard refreshes to the transaction's month immediately. CSV and Excel files should contain:

`date, description, category, type, amount`

Optional column: `account`.

`type` must be `income`, `expense`, or `investment`. The SQLite database is created locally as `fintrack.db` and is ignored by Git.

Budget categories show a warning when they reach 80% and an overspending meme when they cross 100%.
