"""All communication with Amazon DynamoDB happens in this file.

Expenses table: partition key "month" (for example 2026-12), sort key "expense_id".
Budgets table:  partition key "category".

Grouping expenses by month lets the app load one month with a fast Query
instead of reading the whole table.
"""

import uuid

import boto3
from boto3.dynamodb.conditions import Key
from botocore.config import Config
from botocore.exceptions import ClientError


class Database:
    def __init__(self, region, expenses_table, budgets_table):
        self.expenses_table = expenses_table
        self.budgets_table = budgets_table
        # No credentials here: boto3 finds them itself. On ECS they come from
        # the task role, on a laptop from the AWS CLI configuration.
        # This client converts Python values to DynamoDB types automatically
        # and is safe to share between threads.
        self.client = boto3.resource(
            "dynamodb",
            region_name=region,
            config=Config(connect_timeout=3, read_timeout=5, retries={"max_attempts": 3}),
        ).meta.client

    # ---------- Expenses ----------

    def list_expenses(self, month):
        """Return all expenses of one month, newest first."""
        request = {
            "TableName": self.expenses_table,
            "KeyConditionExpression": Key("month").eq(month),
            "ConsistentRead": True,
        }
        items = []
        while True:
            response = self.client.query(**request)
            items.extend(response["Items"])
            # DynamoDB returns large results in pages.
            if "LastEvaluatedKey" not in response:
                break
            request["ExclusiveStartKey"] = response["LastEvaluatedKey"]
        return sorted(items, key=lambda item: (item["date"], item["expense_id"]), reverse=True)

    def get_expense(self, month, expense_id):
        """Return one expense, or None if it does not exist."""
        response = self.client.get_item(
            TableName=self.expenses_table,
            Key={"month": month, "expense_id": expense_id},
            ConsistentRead=True,
        )
        return response.get("Item")

    def create_expense(self, data):
        item = self._build_item(data, str(uuid.uuid4()))
        self.client.put_item(TableName=self.expenses_table, Item=item)
        return item

    def update_expense(self, month, expense_id, data):
        """Update an expense. Return the new item, or None if it no longer exists."""
        item = self._build_item(data, expense_id)
        try:
            if item["month"] == month:
                self.client.put_item(
                    TableName=self.expenses_table,
                    Item=item,
                    ConditionExpression="attribute_exists(expense_id)",
                )
            else:
                # The month is part of the key and a key cannot be changed, so the
                # expense moves: delete the old item and add the new one. The
                # transaction guarantees that both steps happen, or neither.
                self.client.transact_write_items(
                    TransactItems=[
                        {
                            "Delete": {
                                "TableName": self.expenses_table,
                                "Key": {"month": month, "expense_id": expense_id},
                                "ConditionExpression": "attribute_exists(expense_id)",
                            }
                        },
                        {"Put": {"TableName": self.expenses_table, "Item": item}},
                    ]
                )
        except ClientError as error:
            if _condition_failed(error):
                return None
            raise
        return item

    def delete_expense(self, month, expense_id):
        self.client.delete_item(
            TableName=self.expenses_table,
            Key={"month": month, "expense_id": expense_id},
        )

    @staticmethod
    def _build_item(data, expense_id):
        return {
            "month": data["date"][:7],
            "expense_id": expense_id,
            "date": data["date"],
            "description": data["description"],
            "category": data["category"],
            "subcategory": data["subcategory"],
            "amount": data["amount"],
        }

    # ---------- Budgets ----------

    def list_budgets(self):
        """Return budgets as a dictionary: {category: monthly limit}."""
        # The table holds at most one item per category, so a Scan is fine here.
        response = self.client.scan(TableName=self.budgets_table, ConsistentRead=True)
        return {item["category"]: item["amount"] for item in response["Items"]}

    def save_budget(self, category, amount):
        self.client.put_item(
            TableName=self.budgets_table,
            Item={"category": category, "amount": amount},
        )

    def delete_budget(self, category):
        self.client.delete_item(TableName=self.budgets_table, Key={"category": category})


def _condition_failed(error):
    """True if DynamoDB rejected a write because the item does not exist."""
    if error.response["Error"]["Code"] == "ConditionalCheckFailedException":
        return True
    reasons = error.response.get("CancellationReasons", [])
    return any(reason.get("Code") == "ConditionalCheckFailed" for reason in reasons)
