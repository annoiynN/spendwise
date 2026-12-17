"""Entry point. Gunicorn loads the "app" object from this file."""

from dotenv import load_dotenv

from app import create_app

# Reads a local .env file if there is one. On ECS there is no such file, and
# the variables come from the Task Definition.
load_dotenv()

app = create_app()
