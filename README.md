# SpendWise

SpendWise is a small expense tracker for students. You record what you spend,
set a monthly limit for each category, and get a warning before you go over it.

It is a mini-project for a Cloud Computing course. The application is packaged
as a Docker image, runs on Amazon ECS and stores its data in Amazon DynamoDB.

## Features

- Add, edit and delete expenses
- Ten categories, with Stocks and Crypto inside Investments
- Filter by month, category and description
- Monthly budgets, with a warning at 80% and another above the limit
- Charts of spending by category and over the last six months
- CSV export
- A status page that shows the configuration and the database connection

There is no login, so anyone who can open the address can change the data.
Do not enter real personal information.

## Architecture

```mermaid
flowchart LR
    Browser --> ECS["ECS Service on Fargate<br>Flask + Gunicorn"]
    ECR["Amazon ECR<br>Docker image"] --> ECS
    TD["Task Definition<br>environment variables"] --> ECS
    ECS <--> DB["Amazon DynamoDB"]
    ECS --> Logs["CloudWatch Logs"]
```

| Technology | Purpose |
|---|---|
| Python, Flask, Gunicorn | Web application and web server |
| Bootstrap, Chart.js | Page layout and charts (loaded from a CDN) |
| Amazon DynamoDB | Stores expenses and budgets |
| Docker, Amazon ECR | Package the application and store its image |
| Amazon ECS, AWS Fargate | Run the container without managing servers |

## Configuration

All settings are environment variables. The application does not start if one is missing.

| Variable | Example | Meaning |
|---|---|---|
| `AWS_REGION` | `us-east-1` | Region of the DynamoDB tables |
| `EXPENSES_TABLE` | `spendwise-expenses` | Table with expenses |
| `BUDGETS_TABLE` | `spendwise-budgets` | Table with monthly limits |
| `CURRENCY` | `EUR` | Currency shown next to amounts |

There are no passwords or AWS keys in the code. On ECS, the application gets
access to DynamoDB from its IAM task role.

## Database

| Table | Partition key | Sort key |
|---|---|---|
| `spendwise-expenses` | `month` (String) | `expense_id` (String) |
| `spendwise-budgets` | `category` (String) | none |

Expenses are grouped by month, so the application can load one month with a
single query instead of reading the whole table.

Create the tables with the AWS CLI (or in the AWS Console):

```
aws dynamodb create-table --region us-east-1 --table-name spendwise-expenses --billing-mode PAY_PER_REQUEST --attribute-definitions AttributeName=month,AttributeType=S AttributeName=expense_id,AttributeType=S --key-schema AttributeName=month,KeyType=HASH AttributeName=expense_id,KeyType=RANGE

aws dynamodb create-table --region us-east-1 --table-name spendwise-budgets --billing-mode PAY_PER_REQUEST --attribute-definitions AttributeName=category,AttributeType=S --key-schema AttributeName=category,KeyType=HASH
```

## Run locally

You need Docker, the two DynamoDB tables and AWS credentials in `~/.aws`.

1. Copy `.env.example` to `.env`.
2. Build the image:

   ```
   docker build --platform linux/amd64 -t spendwise .
   ```

3. Start the container:

   ```
   docker run --rm -p 8080:8080 --env-file .env -v ~/.aws:/home/appuser/.aws:ro spendwise
   ```

4. Open <http://localhost:8080/status>. It should say "Connected to Amazon DynamoDB."

## Tests

The tests use an imitation of DynamoDB, so they need no AWS account.

```
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
python -m pytest
```

## Project structure

```
spendwise/
├── app/
│   ├── __init__.py      creates the Flask application
│   ├── config.py        reads the environment variables
│   ├── database.py      all DynamoDB operations
│   ├── reports.py       totals, budget levels, CSV
│   ├── routes.py        web pages
│   ├── validation.py    checks user input
│   ├── static/          CSS and JavaScript
│   └── templates/       HTML pages
├── tests/               automated tests
├── wsgi.py              entry point for Gunicorn
├── requirements.txt     dependencies of the application
├── requirements-dev.txt dependencies of the tests
├── Dockerfile
├── .dockerignore
├── .env.example
└── .gitignore
```
