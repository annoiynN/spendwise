"""SpendWise application package."""

import logging

from botocore.exceptions import BotoCoreError, ClientError
from flask import Flask, render_template

from app.config import load_config
from app.database import Database
from app.reports import format_money, month_label, shift_month
from app.routes import bp
from app.validation import category_label


def create_app(config=None, database=None):
    """Build the Flask application.

    Tests can pass their own config and database. In normal use both are
    created from environment variables.
    """
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    app = Flask(__name__)
    app.config.update(config or load_config())
    app.extensions["database"] = database or Database(
        region=app.config["AWS_REGION"],
        expenses_table=app.config["EXPENSES_TABLE"],
        budgets_table=app.config["BUDGETS_TABLE"],
    )

    # Filters for templates, for example {{ amount|money }}.
    app.add_template_filter(lambda value: format_money(value, app.config["CURRENCY"]), "money")
    app.add_template_filter(month_label)
    app.add_template_filter(shift_month)
    app.add_template_filter(category_label)

    app.register_blueprint(bp)
    register_error_handlers(app)
    return app


def register_error_handlers(app):
    @app.errorhandler(404)
    def not_found(_error):
        return render_template(
            "error.html",
            title="Page not found",
            message="This page or expense does not exist. It may have been deleted.",
        ), 404

    @app.errorhandler(ClientError)
    @app.errorhandler(BotoCoreError)
    def database_error(error):
        # The full error goes to the logs (CloudWatch on AWS), not to the user.
        app.logger.error("DynamoDB error: %s", error)
        return render_template(
            "error.html",
            title="Database unavailable",
            message="SpendWise could not reach the database. Please try again in a moment.",
        ), 503
