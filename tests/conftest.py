"""Shared test setup. moto imitates DynamoDB in memory, so tests never touch AWS."""

import boto3
import pytest
from moto import mock_aws

from app import create_app
from app.database import Database

CONFIG = {
    "AWS_REGION": "us-east-1",
    "EXPENSES_TABLE": "test-expenses",
    "BUDGETS_TABLE": "test-budgets",
    "CURRENCY": "EUR",
}


def create_table(client, name, keys):
    client.create_table(
        TableName=name,
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[{"AttributeName": key, "AttributeType": "S"} for key in keys],
        KeySchema=[
            {"AttributeName": key, "KeyType": key_type}
            for key, key_type in zip(keys, ("HASH", "RANGE"))
        ],
    )


@pytest.fixture
def database(monkeypatch):
    for name in ("AWS_ACCESS_KEY_ID", "AWS_SECRET_ACCESS_KEY"):
        monkeypatch.setenv(name, "testing")
    with mock_aws():
        client = boto3.client("dynamodb", region_name="us-east-1")
        create_table(client, "test-expenses", ["month", "expense_id"])
        create_table(client, "test-budgets", ["category"])
        yield Database("us-east-1", "test-expenses", "test-budgets")


@pytest.fixture
def client(database):
    app = create_app(config=CONFIG, database=database)
    return app.test_client()
