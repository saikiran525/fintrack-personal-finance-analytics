from datetime import date, datetime
from functools import wraps
import os
from pathlib import Path
import smtplib
import sqlite3
from email.message import EmailMessage

import pandas as pd
from flask import Flask, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

BASE_DIR = Path(__file__).resolve().parent
DATABASE = BASE_DIR / "fintrack.db"
REGISTRATION_REPORT = BASE_DIR / "registrations.xlsx"
app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("FINTRACK_SECRET_KEY", "fintrack-local-dev-key")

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
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            email TEXT NOT NULL UNIQUE COLLATE NOCASE,
            password_hash TEXT NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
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
    transaction_columns = {row[1] for row in db.execute("PRAGMA table_info(transactions)")}
    if "user_id" not in transaction_columns:
        db.execute("ALTER TABLE transactions ADD COLUMN user_id INTEGER REFERENCES users(id)")
    budget_columns = {row[1] for row in db.execute("PRAGMA table_info(budgets)")}
    if "user_id" not in budget_columns:
        db.execute("ALTER TABLE budgets ADD COLUMN user_id INTEGER REFERENCES users(id)")
        db.execute("ALTER TABLE budgets RENAME TO budgets_legacy")
        db.execute("""CREATE TABLE budgets (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            month TEXT NOT NULL,
            category TEXT NOT NULL,
            limit_amount REAL NOT NULL CHECK(limit_amount > 0),
            user_id INTEGER REFERENCES users(id),
            UNIQUE(month, category, user_id)
        )""")
        db.execute("INSERT INTO budgets (id, month, category, limit_amount, user_id) SELECT id, month, category, limit_amount, user_id FROM budgets_legacy")
        db.execute("DROP TABLE budgets_legacy")
    if db.execute("SELECT COUNT(*) FROM transactions WHERE user_id IS NULL").fetchone()[0] == 0:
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
        db.executemany("INSERT INTO transactions (transaction_date, description, category, account, transaction_type, amount, user_id) VALUES (?, ?, ?, ?, ?, ?, NULL)", seed)
        month = date.today().strftime("%Y-%m")
        db.executemany("INSERT OR IGNORE INTO budgets (month, category, limit_amount, user_id) VALUES (?, ?, ?, NULL)", [(month, "Food", 500), (month, "Shopping", 300), (month, "Transport", 250), (month, "Entertainment", 350), (month, "Bills", 250)])
    latest_month = db.execute("SELECT MAX(substr(transaction_date, 1, 7)) FROM transactions WHERE user_id IS NULL").fetchone()[0]
    if latest_month and db.execute("SELECT COUNT(*) FROM budgets WHERE month = ? AND user_id IS NULL", (latest_month,)).fetchone()[0] == 0:
        db.executemany("INSERT OR IGNORE INTO budgets (month, category, limit_amount, user_id) VALUES (?, ?, ?, NULL)", [(latest_month, "Food", 200), (latest_month, "Entertainment", 250), (latest_month, "Transport", 150)])
    db.commit()


def update_registration_report():
    rows = get_db().execute("SELECT id, name, email, created_at FROM users ORDER BY created_at DESC").fetchall()
    report = pd.DataFrame([dict(row) for row in rows], columns=["id", "name", "email", "created_at"])
    report.to_excel(REGISTRATION_REPORT, index=False, sheet_name="Registrations")


def notify_owner_of_registration(name, email):
    smtp_host = os.environ.get("FINTRACK_SMTP_HOST")
    smtp_port = int(os.environ.get("FINTRACK_SMTP_PORT", "587"))
    smtp_user = os.environ.get("FINTRACK_SMTP_USER")
    smtp_password = os.environ.get("FINTRACK_SMTP_PASSWORD")
    owner_email = os.environ.get("FINTRACK_OWNER_EMAIL", os.environ.get("FINTRACK_ADMIN_EMAIL"))
    if not all((smtp_host, smtp_user, smtp_password, owner_email)):
        return
    message = EmailMessage()
    message["Subject"] = "New FinTrack registration"
    message["From"] = smtp_user
    message["To"] = owner_email
    message.set_content(f"A new user registered for FinTrack.\n\nName: {name}\nEmail: {email}\n\nThe registrations.xlsx file was updated in the FinTrack folder.")
    try:
        with smtplib.SMTP(smtp_host, smtp_port, timeout=15) as server:
            server.starttls()
            server.login(smtp_user, smtp_password)
            server.send_message(message)
    except (OSError, smtplib.SMTPException):
        app.logger.exception("Registration email could not be sent")


def admin_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        credentials = request.authorization
        admin_email = os.environ.get("FINTRACK_ADMIN_EMAIL")
        admin_password = os.environ.get("FINTRACK_ADMIN_PASSWORD")
        if not credentials or not admin_email or not admin_password or credentials.username != admin_email or credentials.password != admin_password:
            return ("Owner authentication required.", 401, {"WWW-Authenticate": 'Basic realm="FinTrack owner"'})
        return view(*args, **kwargs)
    return wrapped_view


@app.before_request
def load_logged_in_user():
    user_id = session.get("user_id")
    g.user = get_db().execute("SELECT id, name, email FROM users WHERE id = ?", (user_id,)).fetchone() if user_id else None


def login_required(view):
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if g.user is None:
            flash("Please register or log in to manage your own finances.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped_view


def data_owner_clause():
    return ("user_id IS NULL", ()) if g.user is None else ("user_id = ?", (g.user["id"],))


def current_month():
    selected = request.args.get("month")
    if selected:
        return selected
    owner_sql, owner_params = data_owner_clause()
    latest = get_db().execute(f"SELECT MAX(substr(transaction_date, 1, 7)) FROM transactions WHERE {owner_sql}", owner_params).fetchone()[0]
    return latest or date.today().strftime("%Y-%m")


def money(value):
    return f"₹{float(value or 0):,.2f}"


def load_dashboard(month):
    db = get_db()
    owner_sql, owner_params = data_owner_clause()
    rows = db.execute(f"SELECT * FROM transactions WHERE {owner_sql} AND substr(transaction_date, 1, 7) = ? ORDER BY transaction_date DESC, id DESC", owner_params + (month,)).fetchall()
    totals = db.execute("""SELECT
        COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount END), 0) income,
        COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount END), 0) expenses,
        COALESCE(SUM(CASE WHEN transaction_type = 'investment' THEN amount END), 0) investments
        FROM transactions WHERE """ + owner_sql + " AND substr(transaction_date, 1, 7) = ?", owner_params + (month,)).fetchone()
    category_rows = [dict(row) for row in db.execute("SELECT category, SUM(amount) amount FROM transactions WHERE " + owner_sql + " AND transaction_type = 'expense' AND substr(transaction_date, 1, 7) = ? GROUP BY category ORDER BY amount DESC", owner_params + (month,)).fetchall()]
    budget_query = ("SELECT b.category, b.limit_amount, COALESCE(SUM(t.amount), 0) spent "
        "FROM budgets b LEFT JOIN transactions t ON t.category = b.category "
        "AND t.transaction_type = 'expense' AND substr(t.transaction_date, 1, 7) = b.month AND "
        + owner_sql.replace("user_id", "t.user_id") + " WHERE b." + owner_sql
        + " AND b.month = ? GROUP BY b.id ORDER BY spent DESC")
    budgets = db.execute(budget_query, owner_params + owner_params + (month,)).fetchall()
    trend = [dict(row) for row in db.execute("""SELECT substr(transaction_date, 1, 7) month,
        COALESCE(SUM(CASE WHEN transaction_type = 'income' THEN amount END), 0) income,
        COALESCE(SUM(CASE WHEN transaction_type = 'expense' THEN amount END), 0) expenses
        FROM transactions WHERE """ + owner_sql + " GROUP BY month ORDER BY month", owner_params).fetchall()]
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


@app.route("/register", methods=["GET", "POST"])
def register():
    if g.user:
        return redirect(url_for("index"))
    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        if not name or not email or len(password) < 8:
            flash("Enter your name, email, and a password of at least 8 characters.", "error")
        else:
            try:
                db = get_db()
                cursor = db.execute("INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)", (name, email, generate_password_hash(password)))
                db.commit()
                update_registration_report()
                notify_owner_of_registration(name, email)
                session.clear()
                session["user_id"] = cursor.lastrowid
                return redirect(url_for("index"))
            except sqlite3.IntegrityError:
                flash("An account with that email already exists.", "error")
    return render_template("auth.html", mode="register")


@app.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("index"))
    if request.method == "POST":
        user = get_db().execute("SELECT * FROM users WHERE email = ? COLLATE NOCASE", (request.form.get("email", "").strip(),)).fetchone()
        if user is None or not check_password_hash(user["password_hash"], request.form.get("password", "")):
            flash("Incorrect email or password.", "error")
        else:
            session.clear()
            session["user_id"] = user["id"]
            return redirect(url_for("index"))
    return render_template("auth.html", mode="login")


@app.get("/admin/registrations")
@admin_required
def admin_registrations():
    return app.response_class(REGISTRATION_REPORT.read_bytes(), mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=registrations.xlsx"})


@app.post("/logout")
def logout():
    session.clear()
    return redirect(url_for("index"))


@app.post("/add")
@login_required
def add_transaction():
    form = request.form
    try:
        amount = float(form["amount"])
        if amount <= 0:
            raise ValueError
        db = get_db()
        db.execute("INSERT INTO transactions (transaction_date, description, category, account, transaction_type, amount, notes, user_id) VALUES (?, ?, ?, ?, ?, ?, ?, ?)", (form["transaction_date"], form["description"].strip(), form["category"], form["account"].strip() or "Main account", form["transaction_type"], amount, form.get("notes", "").strip(), g.user["id"]))
        db.commit()
        flash("Transaction added successfully.", "success")
    except (ValueError, KeyError):
        flash("Please enter a description and a valid positive amount.", "error")
    return redirect(url_for("index", month=form.get("transaction_date", date.today().isoformat())[:7]))


@app.post("/budget")
@login_required
def add_budget():
    try:
        db = get_db()
        values = (request.form["month"], request.form["category"], float(request.form["limit_amount"]), g.user["id"])
        existing = db.execute("SELECT id FROM budgets WHERE month = ? AND category = ? AND user_id = ?", values[:2] + values[3:]).fetchone()
        if existing:
            db.execute("UPDATE budgets SET limit_amount = ? WHERE id = ? AND user_id = ?", (values[2], existing["id"], g.user["id"]))
        else:
            db.execute("INSERT INTO budgets (month, category, limit_amount, user_id) VALUES (?, ?, ?, ?)", values)
        db.commit()
        flash("Budget plan saved.", "success")
    except (ValueError, KeyError):
        flash("Enter a valid budget amount.", "error")
    return redirect(url_for("index", month=request.form.get("month", current_month())))


@app.post("/import")
@login_required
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
        db.executemany("INSERT INTO transactions (transaction_date, description, category, account, transaction_type, amount, user_id) VALUES (?, ?, ?, ?, ?, ?, ?)", [(row.transaction_date, str(row.description), str(row.category), str(getattr(row, "account", "Main account")), row.transaction_type, float(row.amount), g.user["id"]) for row in frame.itertuples()])
        db.commit()
        flash(f"Imported {len(frame)} transactions.", "success")
    except (ValueError, KeyError, pd.errors.ParserError) as error:
        flash(str(error), "error")
    return redirect(url_for("index"))


with app.app_context():
    init_db()
    update_registration_report()

if __name__ == "__main__":
    app.run(debug=False, port=5001)
