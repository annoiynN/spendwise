"""Application settings. Every value comes from an environment variable."""

import os

REQUIRED_SETTINGS = ("AWS_REGION", "EXPENSES_TABLE", "BUDGETS_TABLE", "CURRENCY")


def load_config():
    """Read the settings and stop with a clear message if one is missing."""
    missing = [name for name in REQUIRED_SETTINGS if not os.environ.get(name)]
    if missing:
        raise RuntimeError("Missing environment variables: " + ", ".join(missing))
    return {name: os.environ[name] for name in REQUIRED_SETTINGS}
