"""cost_api: returns the saved cost reports to the dashboard.

Behind API Gateway (HTTP API) route GET /reports, protected by a Cognito JWT authorizer.
"""
import json
import os
import boto3
from decimal import Decimal

table = boto3.resource("dynamodb").Table(os.environ.get("TABLE_NAME", "cost_reports"))


def to_json(value):
    if isinstance(value, Decimal):
        return float(value)
    raise TypeError


def lambda_handler(event, context):
    items = table.scan().get("Items", [])
    items.sort(key=lambda r: r["report_date"], reverse=True)  # newest first
    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(items, default=to_json),
    }
