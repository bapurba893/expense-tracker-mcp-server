from fastmcp import FastMCP
import sqlite3
import json
import csv
import os
from datetime import datetime

mcp = FastMCP("ExpenseTracker")

BASE_DIR = os.path.dirname(__file__)

DB_PATH = os.path.join(BASE_DIR, "expenses.db")
CATEGORIES_PATH = os.path.join(BASE_DIR, "categories.json")
EXPORT_DIR = os.path.join(BASE_DIR, "exports")

os.makedirs(EXPORT_DIR, exist_ok=True)


# -------------------------
# DATABASE INITIALIZATION
# -------------------------

def init_db():
    with sqlite3.connect(DB_PATH) as conn:

        conn.execute("""
        CREATE TABLE IF NOT EXISTS expenses(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            amount REAL NOT NULL,
            category TEXT NOT NULL,
            subcategory TEXT DEFAULT '',
            note TEXT DEFAULT ''
        )
        """)

        conn.execute("""
        CREATE TABLE IF NOT EXISTS budgets(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            category TEXT UNIQUE NOT NULL,
            monthly_limit REAL NOT NULL
        )
        """)

        conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_expense_date
        ON expenses(date)
        """)

        conn.execute("""
        CREATE INDEX IF NOT EXISTS idx_expense_category
        ON expenses(category)
        """)


init_db()


# -------------------------
# CATEGORY VALIDATION
# -------------------------

with open(CATEGORIES_PATH, "r", encoding="utf-8") as f:
    CATEGORY_DATA = json.load(f)


def validate_category(category: str, subcategory: str = ""):

    if category not in CATEGORY_DATA:
        raise ValueError(
            f"Invalid category. Valid categories: {list(CATEGORY_DATA.keys())}"
        )

    if subcategory:

        valid_subs = CATEGORY_DATA[category]

        if subcategory not in valid_subs:
            raise ValueError(
                f"Invalid subcategory for {category}"
            )


def validate_date(date_str: str):

    datetime.strptime(date_str, "%Y-%m-%d")


# -------------------------
# ADD EXPENSE
# -------------------------

@mcp.tool()
def add_expense(
    date: str,
    amount: float,
    category: str,
    subcategory: str = "",
    note: str = ""
):
    """
    Record a new expense transaction.
    """

    validate_date(date)

    if amount <= 0:
        raise ValueError("Amount must be positive")

    validate_category(category, subcategory)

    with sqlite3.connect(DB_PATH) as conn:

        cur = conn.execute(
            """
            INSERT INTO expenses
            (date, amount, category, subcategory, note)
            VALUES (?, ?, ?, ?, ?)
            """,
            (date, amount, category, subcategory, note)
        )

        return {
            "status": "success",
            "expense_id": cur.lastrowid
        }


# -------------------------
# LIST EXPENSES
# -------------------------

@mcp.tool()
def list_expenses(
    start_date: str,
    end_date: str
):

    with sqlite3.connect(DB_PATH) as conn:

        cur = conn.execute(
            """
            SELECT *
            FROM expenses
            WHERE date BETWEEN ? AND ?
            ORDER BY date
            """,
            (start_date, end_date)
        )

        cols = [d[0] for d in cur.description]

        return [
            dict(zip(cols, row))
            for row in cur.fetchall()
        ]


# -------------------------
# UPDATE EXPENSE
# -------------------------

@mcp.tool()
def update_expense(
    expense_id: int,
    amount: float = None,
    category: str = None,
    subcategory: str = None,
    note: str = None
):

    with sqlite3.connect(DB_PATH) as conn:

        cur = conn.execute(
            """
            SELECT *
            FROM expenses
            WHERE id = ?
            """,
            (expense_id,)
        )

        row = cur.fetchone()

        if not row:
            return {"error": "Expense not found"}

        updates = []
        values = []

        if amount is not None:
            updates.append("amount=?")
            values.append(amount)

        if category is not None:
            updates.append("category=?")
            values.append(category)

        if subcategory is not None:
            updates.append("subcategory=?")
            values.append(subcategory)

        if note is not None:
            updates.append("note=?")
            values.append(note)

        if not updates:
            return {"message": "Nothing to update"}

        values.append(expense_id)

        conn.execute(
            f"""
            UPDATE expenses
            SET {', '.join(updates)}
            WHERE id=?
            """,
            values
        )

        return {"status": "updated"}


# -------------------------
# DELETE EXPENSE
# -------------------------

@mcp.tool()
def delete_expense(expense_id: int):

    with sqlite3.connect(DB_PATH) as conn:

        conn.execute(
            """
            DELETE FROM expenses
            WHERE id=?
            """,
            (expense_id,)
        )

        return {"status": "deleted"}


# -------------------------
# SEARCH
# -------------------------

@mcp.tool()
def search_expenses(keyword: str):

    with sqlite3.connect(DB_PATH) as conn:

        cur = conn.execute(
            """
            SELECT *
            FROM expenses
            WHERE note LIKE ?
            """,
            (f"%{keyword}%",)
        )

        cols = [d[0] for d in cur.description]

        return [
            dict(zip(cols, row))
            for row in cur.fetchall()
        ]


# -------------------------
# SUMMARY
# -------------------------

@mcp.tool()
def summarize(
    start_date: str,
    end_date: str
):

    with sqlite3.connect(DB_PATH) as conn:

        cur = conn.execute(
            """
            SELECT
                category,
                SUM(amount) as total
            FROM expenses
            WHERE date BETWEEN ? AND ?
            GROUP BY category
            ORDER BY total DESC
            """,
            (start_date, end_date)
        )

        cols = [d[0] for d in cur.description]

        return [
            dict(zip(cols, row))
            for row in cur.fetchall()
        ]


# -------------------------
# MONTHLY REPORT
# -------------------------

@mcp.tool()
def monthly_report(month: str):
    """
    month format: YYYY-MM
    """

    with sqlite3.connect(DB_PATH) as conn:

        cur = conn.execute(
            """
            SELECT
                SUM(amount),
                COUNT(*)
            FROM expenses
            WHERE substr(date,1,7)=?
            """,
            (month,)
        )

        total, count = cur.fetchone()

        return {
            "month": month,
            "total_spend": total or 0,
            "expense_count": count or 0
        }
@mcp.tool()
def spending_insights(month: str):
    """
    Generate spending insights for a month.

    Args:
        month: Month in YYYY-MM format
               Example: 2026-06

    Returns:
        Summary statistics and spending patterns.
    """

    with sqlite3.connect(DB_PATH) as conn:

        # Overall statistics
        cur = conn.execute(
            """
            SELECT
                COUNT(*) as transaction_count,
                COALESCE(SUM(amount), 0) as total_spend,
                COALESCE(AVG(amount), 0) as average_spend,
                COALESCE(MAX(amount), 0) as largest_expense
            FROM expenses
            WHERE substr(date,1,7) = ?
            """,
            (month,)
        )

        stats = cur.fetchone()

        transaction_count = stats[0]
        total_spend = round(stats[1], 2)
        average_spend = round(stats[2], 2)
        largest_expense = round(stats[3], 2)

        # Highest spending category
        cur = conn.execute(
            """
            SELECT
                category,
                SUM(amount) as total
            FROM expenses
            WHERE substr(date,1,7) = ?
            GROUP BY category
            ORDER BY total DESC
            LIMIT 1
            """,
            (month,)
        )

        highest_category = cur.fetchone()

        # Lowest spending category
        cur = conn.execute(
            """
            SELECT
                category,
                SUM(amount) as total
            FROM expenses
            WHERE substr(date,1,7) = ?
            GROUP BY category
            ORDER BY total ASC
            LIMIT 1
            """,
            (month,)
        )

        lowest_category = cur.fetchone()

        # Largest transaction details
        cur = conn.execute(
            """
            SELECT
                id,
                date,
                amount,
                category,
                subcategory,
                note
            FROM expenses
            WHERE substr(date,1,7) = ?
            ORDER BY amount DESC
            LIMIT 1
            """,
            (month,)
        )

        largest_transaction = cur.fetchone()

        largest_transaction_dict = None

        if largest_transaction:
            largest_transaction_dict = {
                "id": largest_transaction[0],
                "date": largest_transaction[1],
                "amount": largest_transaction[2],
                "category": largest_transaction[3],
                "subcategory": largest_transaction[4],
                "note": largest_transaction[5]
            }

        # Top 5 expenses
        cur = conn.execute(
            """
            SELECT
                id,
                date,
                amount,
                category,
                note
            FROM expenses
            WHERE substr(date,1,7) = ?
            ORDER BY amount DESC
            LIMIT 5
            """,
            (month,)
        )

        top_expenses = []

        for row in cur.fetchall():
            top_expenses.append({
                "id": row[0],
                "date": row[1],
                "amount": row[2],
                "category": row[3],
                "note": row[4]
            })

        return {
            "month": month,

            "summary": {
                "total_spend": total_spend,
                "transaction_count": transaction_count,
                "average_transaction": average_spend,
                "largest_expense": largest_expense
            },

            "highest_spending_category": {
                "category": highest_category[0] if highest_category else None,
                "amount": round(highest_category[1], 2) if highest_category else 0
            },

            "lowest_spending_category": {
                "category": lowest_category[0] if lowest_category else None,
                "amount": round(lowest_category[1], 2) if lowest_category else 0
            },

            "largest_transaction": largest_transaction_dict,

            "top_5_expenses": top_expenses
        }

# -------------------------
# BUDGETS
# -------------------------

@mcp.tool()
def set_budget(
    category: str,
    monthly_limit: float
):

    validate_category(category)

    with sqlite3.connect(DB_PATH) as conn:

        conn.execute(
            """
            INSERT OR REPLACE INTO budgets
            (category, monthly_limit)
            VALUES (?,?)
            """,
            (category, monthly_limit)
        )

        return {
            "status": "budget_set"
        }


@mcp.tool()
def get_budget_status(
    category: str,
    month: str
):

    with sqlite3.connect(DB_PATH) as conn:

        cur = conn.execute(
            """
            SELECT monthly_limit
            FROM budgets
            WHERE category=?
            """,
            (category,)
        )

        budget_row = cur.fetchone()

        if not budget_row:
            return {"error": "Budget not found"}

        budget = budget_row[0]

        cur = conn.execute(
            """
            SELECT COALESCE(SUM(amount),0)
            FROM expenses
            WHERE category=?
            AND substr(date,1,7)=?
            """,
            (category, month)
        )

        spent = cur.fetchone()[0]

        return {
            "budget": budget,
            "spent": spent,
            "remaining": budget - spent
        }


# -------------------------
# EXPORT CSV
# -------------------------

@mcp.tool()
def export_csv(
    start_date: str,
    end_date: str
):

    filename = f"{start_date}_{end_date}.csv"
    path = os.path.join(EXPORT_DIR, filename)

    with sqlite3.connect(DB_PATH) as conn:

        cur = conn.execute(
            """
            SELECT *
            FROM expenses
            WHERE date BETWEEN ? AND ?
            """,
            (start_date, end_date)
        )

        rows = cur.fetchall()
        cols = [d[0] for d in cur.description]

    with open(
        path,
        "w",
        newline="",
        encoding="utf-8"
    ) as f:

        writer = csv.writer(f)

        writer.writerow(cols)

        writer.writerows(rows)

    return {
        "status": "exported",
        "file": path
    }


# -------------------------
# RESOURCE
# -------------------------

@mcp.resource(
    "expense://categories",
    mime_type="application/json"
)
def categories():

    with open(
        CATEGORIES_PATH,
        "r",
        encoding="utf-8"
    ) as f:
        return f.read()


if __name__ == "__main__":
    mcp.run()