# Small official Python image.
FROM python:3.13-slim

# Show logs immediately and do not write .pyc files.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /srv/spendwise

# Install dependencies first. Docker reuses this layer while
# requirements.txt stays the same, so later builds are faster.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy only what the application needs to run.
COPY wsgi.py .
COPY app ./app

# Run as a normal user instead of root.
RUN useradd --uid 1000 --create-home appuser
USER appuser

EXPOSE 8080

# Gunicorn is a production web server for Python applications.
CMD ["gunicorn", "--bind", "0.0.0.0:8080", "--workers", "2", "--threads", "4", "--access-logfile", "-", "wsgi:app"]
