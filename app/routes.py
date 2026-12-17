"""Web pages. Each function handles one address (URL) of the application."""

import os
from datetime import date

from botocore.exceptions import BotoCoreError, ClientError
from flask import (
    Blueprint,
    Response,
    abort,
    current_app,
    redirect,
    render_template,
    request,
    url_for,
)

from app import reports
from app.validation import (
    CATEGORIES,
    CATEGORY_CHOICES,
    category_label,
    is_valid_month,
    parse_amount,
    validate_expense,
)

bp = Blueprint("main", __name__)

# After a change the app redirects to a page with ?message=<key>.
MESSAGES = {
    "created": "Expense added.",
    "updated": "Expense updated.",
    "deleted": "Expense deleted.",
    "budget_saved": "Budget saved.",
    "budget_deleted": "Budget removed.",
}


def database():
    return current_app.extensions["database"]


def selected_month():
    """Month from the address (?month=2026-12), or the current month."""
    month = request.args.get("month", "")
    return month if is_valid_month(month) else date.today().strftime("%Y-%m")


@bp.app_context_processor
def add_message():
    """Make {{ message }} available in every template."""
    return {"message": MESSAGES.get(request.args.get("message", ""))}


# ---------- Dashboard ----------


@bp.get("/")
def dashboard():
    month = selected_month()
    expenses = database().list_expenses(month)
    by_category = reports.totals_by("category", expenses)

    # Totals of the last six months, oldest first.
    months = [reports.shift_month(month, offset) for offset in range(-5, 1)]
    monthly_totals = [
        reports.total(expenses if item == month else database().list_expenses(item))
        for item in months
    ]

    chart_data = {
        "currency": current_app.config["CURRENCY"],
        "categories": {
            "labels": [category for category, _ in by_category],
            "values": [float(amount) for _, amount in by_category],
        },
        "months": {
            "labels": [reports.month_label(item) for item in months],
            "values": [float(amount) for amount in monthly_totals],
        },
    }
    return render_template(
        "dashboard.html",
        month=month,
        expenses=expenses,
        total=monthly_totals[-1],
        previous_total=monthly_totals[-2],
        by_category=by_category,
        investments=reports.totals_by("subcategory", expenses),
        budgets=reports.budget_status(expenses, database().list_budgets()),
        chart_data=chart_data,
    )


# ---------- Expenses ----------


@bp.get("/expenses")
def expenses():
    month = selected_month()
    category = request.args.get("category", "")
    search = request.args.get("search", "")
    all_expenses = database().list_expenses(month)
    shown = reports.filter_expenses(all_expenses, category, search)
    return render_template(
        "expenses.html",
        month=month,
        category=category,
        search=search,
        categories=CATEGORY_CHOICES,
        expenses=shown,
        total=reports.total(shown),
        has_expenses=bool(all_expenses),
        budgets=reports.budget_status(all_expenses, database().list_budgets()),
    )


@bp.route("/expenses/new", methods=["GET", "POST"])
def new_expense():
    if request.method == "GET":
        return render_expense_form({"date": date.today().isoformat()})

    data, errors = validate_expense(request.form)
    if errors:
        return render_expense_form(request.form, errors), 400
    item = database().create_expense(data)
    return redirect(url_for("main.expenses", month=item["month"], message="created"))


@bp.route("/expenses/<month>/<expense_id>/edit", methods=["GET", "POST"])
def edit_expense(month, expense_id):
    if request.method == "GET":
        expense = database().get_expense(month, expense_id)
        if expense is None:
            abort(404)
        label = category_label(expense["category"], expense["subcategory"])
        return render_expense_form({**expense, "category": label}, editing=True)

    data, errors = validate_expense(request.form)
    if errors:
        return render_expense_form(request.form, errors, editing=True), 400
    item = database().update_expense(month, expense_id, data)
    if item is None:
        abort(404)
    return redirect(url_for("main.expenses", month=item["month"], message="updated"))


@bp.post("/expenses/<month>/<expense_id>/delete")
def delete_expense(month, expense_id):
    database().delete_expense(month, expense_id)
    return redirect(url_for("main.expenses", month=month, message="deleted"))


def render_expense_form(values, errors=None, editing=False):
    return render_template(
        "expense_form.html",
        values=values,
        errors=errors or {},
        editing=editing,
        categories=CATEGORY_CHOICES,
    )


@bp.get("/expenses/export")
def export_expenses():
    """Download the selected month, with the current filters, as a CSV file."""
    month = selected_month()
    rows = reports.filter_expenses(
        database().list_expenses(month),
        request.args.get("category", ""),
        request.args.get("search", ""),
    )
    content = reports.expenses_to_csv(rows, current_app.config["CURRENCY"])
    return Response(
        content.encode("utf-8-sig"),  # the "sig" marker helps Excel read UTF-8
        mimetype="text/csv",
        headers={"Content-Disposition": f"attachment; filename=spendwise-{month}.csv"},
    )


# ---------- Budgets ----------


@bp.route("/budgets", methods=["GET", "POST"])
def budgets():
    error = None
    category = request.form.get("category", "")
    amount_text = request.form.get("amount", "")

    if request.method == "POST":
        amount = parse_amount(amount_text)
        if category not in CATEGORIES:
            error = "Choose a category from the list."
        elif amount is None:
            error = "Enter a limit greater than 0, for example 200."
        else:
            database().save_budget(category, amount)
            return redirect(url_for("main.budgets", message="budget_saved"))

    month = date.today().strftime("%Y-%m")
    rows = reports.budget_status(database().list_expenses(month), database().list_budgets())
    page = render_template(
        "budgets.html",
        month=month,
        budgets=rows,
        categories=CATEGORIES,
        error=error,
        selected_category=category,
        amount=amount_text,
    )
    return page, 400 if error else 200


@bp.post("/budgets/<category>/delete")
def delete_budget(category):
    database().delete_budget(category)
    return redirect(url_for("main.budgets", message="budget_deleted"))


# ---------- Status ----------


@bp.get("/status")
def status():
    """Show where the app runs and whether the database answers."""
    try:
        database().list_budgets()
        database().list_expenses(date.today().strftime("%Y-%m"))
        connected = True
    except (ClientError, BotoCoreError) as error:
        current_app.logger.error("Status check failed: %s", error)
        connected = False

    # Fargate sets this variable inside every container it runs.
    on_fargate = os.environ.get("AWS_EXECUTION_ENV") == "AWS_ECS_FARGATE"
    page = render_template(
        "status.html",
        connected=connected,
        runtime="Amazon ECS on AWS Fargate" if on_fargate else "Local computer",
    )
    return page, 200 if connected else 503


@bp.get("/health")
def health():
    """Simple check that the web server is running. Does not use the database."""
    return {"status": "ok"}
