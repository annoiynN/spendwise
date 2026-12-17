"""Tests for the pages, the database code and the calculations."""

from datetime import date
from decimal import Decimal

import pytest

from app import reports
from app.config import load_config
from app.validation import parse_amount

# What the browser sends.
EXPENSE = {
    "description": "Groceries",
    "category": "Food",
    "amount": "23.50",
    "date": "2026-12-10",
}


def add(database, amount="23.50", **changes):
    """Save an expense directly in the database."""
    return database.create_expense(
        {**EXPENSE, "subcategory": "", "amount": Decimal(amount), **changes}
    )


def test_create_and_show_expense(client, database):
    response = client.post("/expenses/new", data=EXPENSE, follow_redirects=True)
    assert b"Expense added." in response.data
    assert b"23.50 EUR" in response.data
    assert database.list_expenses("2026-12")[0]["amount"] == Decimal("23.50")


@pytest.mark.parametrize(
    "field, value",
    [
        ("description", "  "),
        ("description", "x" * 101),
        ("category", "Unknown"),
        ("category", "Study"),
        ("amount", "0"),
        ("amount", "-5"),
        ("amount", "1.999"),
        ("amount", "NaN"),
        ("date", "2026-02-30"),
        ("date", "1999-12-31"),
        ("date", ""),
    ],
)
def test_invalid_expense_is_rejected(client, database, field, value):
    response = client.post("/expenses/new", data={**EXPENSE, field: value})
    assert response.status_code == 400
    assert b"is-invalid" in response.data
    assert database.list_expenses("2026-12") == []


def test_edit_expense(client, database):
    item = add(database)
    address = f"/expenses/2026-12/{item['expense_id']}/edit"
    assert b'value="23.50"' in client.get(address).data

    client.post(address, data={**EXPENSE, "amount": "30"})
    saved = database.list_expenses("2026-12")
    assert [row["amount"] for row in saved] == [Decimal("30")]


def test_edit_can_move_expense_to_another_month(client, database):
    item = add(database)
    client.post(
        f"/expenses/2026-12/{item['expense_id']}/edit", data={**EXPENSE, "date": "2026-11-30"}
    )
    assert database.list_expenses("2026-12") == []
    assert len(database.list_expenses("2026-11")) == 1


@pytest.mark.parametrize("new_date", ["2026-12-11", "2026-11-11"])
def test_edit_missing_expense_returns_404(client, database, new_date):
    assert client.get("/expenses/2026-12/missing/edit").status_code == 404
    response = client.post("/expenses/2026-12/missing/edit", data={**EXPENSE, "date": new_date})
    assert response.status_code == 404
    assert database.list_expenses(new_date[:7]) == []


def test_delete_expense(client, database):
    item = add(database)
    client.post(f"/expenses/2026-12/{item['expense_id']}/delete")
    assert database.list_expenses("2026-12") == []


def test_filters_and_csv_export(client, database):
    add(database)
    add(database, "9", description="=1+1", category="Other")
    page = client.get("/expenses?month=2026-12&search=GROC")
    assert b"Groceries" in page.data and b"=1+1" not in page.data

    response = client.get("/expenses/export?month=2026-12&category=Other")
    assert response.headers["Content-Disposition"].endswith("spendwise-2026-12.csv")
    assert response.data.decode("utf-8-sig").splitlines() == [
        "Date,Description,Category,Subcategory,Amount (EUR)",
        "2026-12-10,'=1+1,Other,,9.00",
    ]


def test_investment_subcategories(client, database):
    for name, amount in (("Stocks", "100"), ("Crypto", "50")):
        form = {**EXPENSE, "category": f"Investments / {name}", "amount": amount}
        client.post("/expenses/new", data=form)

    # Both count towards Investments, and the dashboard shows the split.
    database.save_budget("Investments", Decimal("150"))
    page = client.get("/?month=2026-12").data
    assert b"Investments has used 100% of its budget." in page
    assert b"Stocks 100.00 EUR, Crypto 50.00 EUR" in page

    # The parent category finds both, the subcategory finds only one.
    assert b"150.00 EUR</td>" in client.get("/expenses?month=2026-12&category=Investments").data
    page = client.get("/expenses?month=2026-12&category=Investments+/+Crypto").data
    assert b"50.00 EUR</td>" in page and b"100.00 EUR</td>" not in page

    # The edit form remembers the subcategory.
    item = next(row for row in database.list_expenses("2026-12") if row["subcategory"] == "Crypto")
    page = client.get(f"/expenses/2026-12/{item['expense_id']}/edit").data
    assert b"<option selected>Investments / Crypto</option>" in page


def test_budget_warning_appears(client, database):
    today = date.today().isoformat()
    client.post("/budgets", data={"category": "Food", "amount": "200"})
    add(database, "150", date=today)
    assert b"of its budget" not in client.get("/").data

    client.post("/expenses/new", data={**EXPENSE, "date": today, "amount": "20"})
    assert b"Food has used 85% of its budget." in client.get("/").data

    client.post("/expenses/new", data={**EXPENSE, "date": today, "amount": "30.01"})
    assert b"Food is over budget." in client.get("/").data


def test_budget_validation_and_delete(client, database):
    assert client.post("/budgets", data={"category": "Food", "amount": "0"}).status_code == 400
    client.post("/budgets", data={"category": "Food", "amount": "200"})
    client.post("/budgets/Food/delete")
    assert database.list_budgets() == {}


@pytest.mark.parametrize(
    "spent, level", [("79.99", "ok"), ("80", "warning"), ("100", "warning"), ("100.01", "over")]
)
def test_budget_levels(spent, level):
    expenses = [{"category": "Food", "amount": Decimal(spent)}]
    assert reports.budget_status(expenses, {"Food": Decimal("100")})[0]["level"] == level


def test_database_error_shows_friendly_page(client, database):
    database.expenses_table = "missing-table"
    response = client.get("/")
    assert response.status_code == 503
    assert b"Database unavailable" in response.data
    assert client.get("/status").status_code == 503
    assert client.get("/health").status_code == 200


def test_user_text_is_escaped(client, database):
    add(database, description="<script>alert(1)</script>")
    assert b"<script>alert(1)" not in client.get("/expenses?month=2026-12").data


def test_helpers():
    assert reports.shift_month("2026-01", -1) == "2025-12"
    assert reports.shift_month("2026-12", 1) == "2027-01"
    assert parse_amount("23,50") == Decimal("23.50")


def test_missing_setting_stops_the_app(monkeypatch):
    for name in ("AWS_REGION", "BUDGETS_TABLE", "CURRENCY"):
        monkeypatch.setenv(name, "value")
    monkeypatch.delenv("EXPENSES_TABLE", raising=False)
    with pytest.raises(RuntimeError, match="EXPENSES_TABLE"):
        load_config()
