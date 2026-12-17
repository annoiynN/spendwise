"""Checks user input before it reaches the database."""

import re
from datetime import datetime
from decimal import Decimal

# Category -> its subcategories. Change this list to change the menus.
CATEGORIES = {
    "Food": (),
    "Housing": (),
    "Transport": (),
    "Health": (),
    "Entertainment": (),
    "Bad habits": (),
    "Shopping": (),
    "Investments": ("Stocks", "Crypto"),
    "Unexpected": (),
    "Other": (),
}


def category_label(category, subcategory=""):
    """Investments + Stocks -> 'Investments / Stocks'"""
    return f"{category} / {subcategory}" if subcategory else category


# Every line of the category menu: {label: (category, subcategory)}.
CATEGORY_CHOICES = {
    category_label(category, subcategory): (category, subcategory)
    for category, subcategories in CATEGORIES.items()
    for subcategory in ("", *subcategories)
}

MAX_DESCRIPTION_LENGTH = 100
AMOUNT_PATTERN = re.compile(r"[0-9]{1,7}([.,][0-9]{1,2})?")
MONTH_PATTERN = re.compile(r"20[0-9]{2}-(0[1-9]|1[0-2])")


def parse_amount(text):
    """Turn '23.50' or '23,50' into a Decimal. Return None if it is not valid.

    Decimal is used instead of float because float cannot store money exactly
    (0.1 + 0.2 is not 0.3), and DynamoDB does not accept float.
    """
    text = text.strip()
    if not AMOUNT_PATTERN.fullmatch(text):
        return None
    amount = Decimal(text.replace(",", "."))
    return amount if amount > 0 else None


def is_valid_month(text):
    return bool(MONTH_PATTERN.fullmatch(text))


def validate_expense(form):
    """Return (clean data, errors). Errors are grouped by field name."""
    errors = {}

    description = form.get("description", "").strip()
    if not description:
        errors["description"] = "Enter a description."
    elif len(description) > MAX_DESCRIPTION_LENGTH:
        errors["description"] = f"Use at most {MAX_DESCRIPTION_LENGTH} characters."

    category, subcategory = CATEGORY_CHOICES.get(form.get("category", ""), ("", ""))
    if not category:
        errors["category"] = "Choose a category from the list."

    amount = parse_amount(form.get("amount", ""))
    if amount is None:
        errors["amount"] = "Enter an amount greater than 0, for example 23.50."

    date = ""
    try:
        date = datetime.strptime(form.get("date", ""), "%Y-%m-%d").date().isoformat()
    except ValueError:
        pass
    if not is_valid_month(date[:7]):
        errors["date"] = "Enter a valid date between 2000 and 2099."

    data = {
        "description": description,
        "category": category,
        "subcategory": subcategory,
        "amount": amount,
        "date": date,
    }
    return data, errors
