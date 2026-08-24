from datetime import date, datetime
from pathlib import Path
import sqlite3

import pandas as pd
from flask import Flask, flash, g, redirect, render_template, request, url_for

BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "fintrack.db"
app = Flask(__name__)
app.config["SECRET_KEY"] = "fintrack-local-dev-key"

CATEGORIES = ["Housing", "Food", "Transport", "Health", "Shopping", "Bills", "Entertainment", "Salary", "Freelance", "Investment", "Other"]
TYPES = ["expense", "income", "investment"]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DATABASE)
        g.db.row_factory = sqlite3.Row
        g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


@app.teardown_appcontext
def close_db(_error):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS transactions (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            transaction_date TEXT NOT NULL,
            description TEXT NOT NULL,
            category TEXT NOT NULL,
            account TEXT NOT NULL DEFAULT 'Main account',
            transaction_type TEXT NOT NULL CHECK(transaction_type IN ('expense', 'income', 'investment')),
            amount REAL NOT NULL CHECK(amount > 0),
            notes TEXT DEFAULT '',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            month TEXT NOT NULL,
            category TEXT NOT NULL,
            limit_amount REAL NOT NULL CHECK(limit_amount > 0),
            UNIQUE(month, category)
        );
    """)
    if db.execute("SELECT COUNT(*) FROM transactions").fetchone()[0] == 0:
        seed = [
            ("2025-01-02", "Monthly salary", "Salary", "Checking", "income", 5200),
            ("2025-01-04", "Apartment rent", "Housing", "Checking", "expense", 1450),
            ("2025-01-08", "Grocery run", "Food", "Card", "expense", 186.40),
            ("2025-01-11", "Index fund contribution", "Investment", "Brokerage", "investment", 450),
            ("2025-01-15", "Freelance project", "Freelance", "Checking", "income", 850),
            ("2025-01-18", "Utilities", "Bills", "Checking", "expense", 124.60),
            ("2025-01-22", "Train pass", "Transport", "Card", "expense", 95),
            ("2025-01-26", "Dinner out", "Entertainment", "Card", "expense", 78.25),
            ("2025-02-01", "Monthly salary", "Salary", "Checking", "income", 5200),
            ("2025-02-03", "Apartment rent", "Housing", "Checking", "expense", 1450),
            ("2025-02-07", "Groceries", "Food", "Card", "expense", 242.80),
            ("2025-02-10", "Index fund contribution", "Investment", "Brokerage", "investment", 600),
            ("2025-02-14", "New headphones", "Shopping", "Card", "expense", 169),
            ("2025-02-19", "Utilities", "Bills", "Checking", "expense", 139.20),
            ("2025-02-24", "Cab rides", "Transport", "Card", "expense", 112.50),
            ("2025-03-01", "Monthly salary", "Salary", "Checking", "income", 5200),
            ("2025-03-02", "Apartment rent", "Housing", "Checking", "expense", 1450),
            ("2025-03-06", "Groceries", "Food", "Card", "expense", 218.35),
            ("2025-03-09", "Index fund contribution", "Investment", "Brokerage", "investment", 650),
            ("2025-03-13", "Doctor appointment", "Health", "Card", "expense", 85),
            ("2025-03-20", "Weekend trip", "Entertainment", "Card", "expense", 310),
            ("2025-03-25", "Freelance project", "Freelance", "Checking", "income", 600),
        ]
        db.executemany("INSERT INTO transactions (transaction_date, description, category, account, transaction_type, amount) VALUES (?, ?, ?, ?, ?, ?)", seed)
        month = date.today().strftime("%Y-%m")
        db.executemany("INSERT OR IGNORE INTO budgets (month, category, limit_amount) VALUES (?, ?, ?)", [(month, "Food", 500), (month, "Shopping", 300), (month, "Transport", 250), (month, "Entertainment", 350), (month, "Bills", 250)])
    latest_month = db.execute("SELECT MAX(substr(transaction_date, 1, 7)) FROM transactions").fetchone()[0]
    if latest_month and db.execute("SELECT COUNT(*) FROM budgets WHERE month = ?", (latest_month,)).fetchone()[0] == 0:
        db.executemany("INSERT OR IGNORE INTO budgets (month, category, limit_amount) VALUES (?, ?, ?)", [(latest_month, "Food", 200), (latest_month, "Entertainment", 250), (latest_month, "Transport", 150)])
    db.commit()


def current_month():
    selected = request.args.get("month")
    if selected:
        return selected
    latest = get_db().execute("SELECT MAX(substr(transaction_date, 1, 7)) FROM transactions").fetchone()[0]
    return latest or date.today().strftime("%Y-%m")


def money(value):
    return f"₹{float(value or 0):,.2f}"


def load_dashboard(month):
    db = get_db()
    rows = db.execute("SELECT * FROM transactions WHERE substr(transaction_date, 1, 7) = ? ORDER BY transaction_date DESC, id DESC", (month,)).fetchall()
    totals = db.execute("""SELECT
        COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount END), 0) income,
        COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount END), 0) expenses,
        COALESCE(SUM(CASE WHEN transaction_type = 'investment' THEN amount END), 0) investments
        FROM transactions WHERE substr(transaction_date, 1, 7) = ?""", (month,)).fetchone()
    category_rows = [dict(row) for row in db.execute("SELECT category, SUM(amount) amount FROM transactions WHERE transaction_type = 'expense' AND substr(transaction_date, 1, 7) = ? GROUP BY category ORDER BY amount DESC", (month,)).fetchall()]
    budgets = db.execute("""SELECT b.category, b.limit_amount, COALESCE(SUM(t.amount), 0) spent
        FROM budgets b LEFT JOIN transactions t ON t.category = b.category AND t.transaction_type = 'expense' AND substr(t.transaction_date, 1, 7) = b.month
        WHERE b.month = ? GROUP BY b.id ORDER BY spent DESC""", (month,)).fetchall()
    trend = [dict(row) for row in db.execute("""SELECT substr(transaction_date, 1, 7) month,
        COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount END), 0) income,
        COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount END), 0) expenses
        FROM transactions GROUP BY month ORDER BY month""").fetchall()]
    income, expenses, investments = [float(totals[key]) for key in ("income", "expenses", "investments")]
    budget_warnings = [b for b in budgets if b["spent"] >= b["limit_amount"] * .8]
    savings = income - expenses - investments
    overspent = next((budget for budget in budgets if budget["spent"] >= budget["limit_amount"]), None)
    meme = None
    if overspent:
        meme = {
            "category": overspent["category"],
            "amount": money(overspent["spent"] - overspent["limit_amount"]),
            "text": "Me: I will stick to my budget this month.\nAlso me: just one more purchase.",
            "caption": f"You purchased {money(overspent['spent'] - overspent['limit_amount'])} more than your {overspent['category']} budget.",
        }
    insights = []
    if budget_warnings:
        for budget in budget_warnings[:2]:
            percent = budget["spent"] / budget["limit_amount"] * 100
            insights.append(("warning" if percent >= 100 else "watch", f"{budget['category']} is at {percent:.0f}%", f"{money(budget['spent'])} used of your {money(budget['limit_amount'])} monthly budget."))
    if savings > 0:
        insights.append(("positive", "You are building a surplus", f"After expenses and investments, {money(savings)} remains for this month."))
    if investments > 0:
        insights.append(("insight", "Investing is active", f"You directed {investments / income * 100:.1f}% of income toward investments this month." if income else "Keep tracking contributions against your long-term plan."))
    return {"rows": rows, "totals": {"income": income, "expenses": expenses, "investments": investments, "savings": savings}, "spending": category_rows, "budgets": budgets, "trend": trend, "insights": insights, "meme": meme, "month": month, "money": money}


@app.route("/")
def index():
    return render_template("index.html", **load_dashboard(current_month()), categories=CATEGORIES, today=date.today().isoformat())


@app.post("/add")
def add_transaction():
    form = request.form
    try:
        amount = float(form["amount"])
        if amount <= 0:
            raise ValueError
        db = get_db()
        db.execute("INSERT INTO transactions (transaction_date, description, category, account, transaction_type, amount, notes) VALUES (?, ?, ?, ?, ?, ?, ?)", (form["transaction_date"], form["description"].strip(), form["category"], form["account"].strip() or "Main account", form["transaction_type"], amount, form.get("notes", "").strip()))
        db.commit()
        flash("Transaction added successfully.", "success")
    except (ValueError, KeyError):
        flash("Please enter a description and a valid positive amount.", "error")
    return redirect(url_for("index", month=form.get("transaction_date", date.today().isoformat())[:7]))


@app.post("/budget")
def add_budget():
    try:
        db = get_db()
        db.execute("INSERT INTO budgets (month, category, limit_amount) VALUES (?, ?, ?) ON CONFLICT(month, category) DO UPDATE SET limit_amount = excluded.limit_amount", (request.form["month"], request.form["category"], float(request.form["limit_amount"])))
        db.commit()
        flash("Budget plan saved.", "success")
    except (ValueError, KeyError):
        flash("Enter a valid budget amount.", "error")
    return redirect(url_for("index", month=request.form.get("month", current_month())))


@app.post("/import")
def import_file():
    uploaded = request.files.get("file")
    if not uploaded or not uploaded.filename:
        flash("Choose a CSV or Excel file first.", "error")
        return redirect(url_for("index"))
    try:
        frame = pd.read_excel(uploaded) if uploaded.filename.lower().endswith((".xlsx", ".xls")) else pd.read_csv(uploaded)
        frame.columns = [str(column).strip().lower().replace(" ", "_") for column in frame.columns]
        aliases = {"date": "transaction_date", "description": "description", "category": "category", "account": "account", "type": "transaction_type", "transaction_type": "transaction_type", "amount": "amount"}
        frame = frame.rename(columns={key: value for key, value in aliases.items() if key in frame.columns})
        required = {"transaction_date", "description", "category", "transaction_type", "amount"}
        if not required.issubset(frame.columns):
            raise ValueError("Required columns: date, description, category, type, amount")
        frame["transaction_date"] = pd.to_datetime(frame["transaction_date"], errors="coerce").dt.strftime("%Y-%m-%d")
        frame["amount"] = pd.to_numeric(frame["amount"], errors="coerce")
        frame["transaction_type"] = frame["transaction_type"].str.lower().str.strip()
        frame = frame.dropna(subset=list(required))
        frame = frame[frame["transaction_type"].isin(TYPES) & (frame["amount"] > 0)]
        db = get_db()
        db.executemany("INSERT INTO transactions (transaction_date, description, category, account, transaction_type, amount) VALUES (?, ?, ?, ?, ?, ?)", [(row.transaction_date, str(row.description), str(row.category), str(getattr(row, "account", "Main account")), row.transaction_type, float(row.amount)) for row in frame.itertuples()])
        db.commit()
        flash(f"Imported {len(frame)} transactions.", "success")
    except (ValueError, KeyError, pd.errors.ParserError) as error:
        flash(str(error), "error")
    return redirect(url_for("index"))


with app.app_context():
    init_db()

if __name__ == "__main__":
    app.run(debug=True, port=5001)
