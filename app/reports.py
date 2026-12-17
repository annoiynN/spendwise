"""Calculations for the dashboard, the budget warnings and the CSV file.

These functions do not use the database or Flask, so they are easy to test.
"""

import csv
import io
from datetime import datetime
from decimal import Decimal

from app.validation import category_label

WARNING_PERCENT = 80


def format_money(amount, currency):
    return f"{amount:,.2f} {currency}"


def month_label(month):
    """2026-12 -> December 2026"""
    return datetime.strptime(month, "%Y-%m").strftime("%B %Y")


def shift_month(month, offset):
    """Move forwards or backwards by a number of months: ('2026-01', -1) -> '2025-12'"""
    year, number = map(int, month.split("-"))
    index = year * 12 + (number - 1) + offset
    return f"{index // 12:04d}-{index % 12 + 1:02d}"


def total(expenses):
    return sum((expense["amount"] for expense in expenses), Decimal("0"))


def totals_by(field, expenses):
    """Return [(name, total)] for "category" or "subcategory", largest first."""
    totals = {}
    for expense in expenses:
        name = expense[field]
        if name:
            totals[name] = totals.get(name, Decimal("0")) + expense["amount"]
    return sorted(totals.items(), key=lambda pair: pair[1], reverse=True)


def budget_status(expenses, budgets):
    """Compare spending with the limit of every category that has a budget."""
    spent_by_category = dict(totals_by("category", expenses))
    result = []
    for category, limit in budgets.items():
        spent = spent_by_category.get(category, Decimal("0"))
        # Compare exact values, not the rounded percentage.
        if spent > limit:
            level = "over"
        elif spent * 100 >= limit * WARNING_PERCENT:
            level = "warning"
        else:
            level = "ok"
        result.append(
            {
                "category": category,
                "limit": limit,
                "spent": spent,
                "difference": abs(limit - spent),
                "percent": int(spent * 100 / limit),
                "level": level,
            }
        )
    return sorted(result, key=lambda row: row["percent"], reverse=True)


def filter_expenses(expenses, category="", search=""):
    """Keep matching expenses. "Investments" also matches "Investments / Stocks"."""
    search = search.strip().lower()
    return [
        expense
        for expense in expenses
        if category
        in ("", expense["category"], category_label(expense["category"], expense["subcategory"]))
        and (not search or search in expense["description"].lower())
    ]


def expenses_to_csv(expenses, currency):
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["Date", "Description", "Category", "Subcategory", f"Amount ({currency})"])
    for expense in expenses:
        writer.writerow(
            [
                expense["date"],
                _safe_cell(expense["description"]),
                expense["category"],
                expense["subcategory"],
                f"{expense['amount']:.2f}",
            ]
        )
    return output.getvalue()


def _safe_cell(text):
    """Stop Excel from running a description that starts like a formula."""
    return "'" + text if text.startswith(("=", "+", "-", "@", "\t", "\r")) else text
