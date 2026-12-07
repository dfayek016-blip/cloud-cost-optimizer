"""Unit tests that run in GitHub Actions without touching AWS."""
import importlib.util
import json
import os
import sys
from decimal import Decimal
from unittest import mock

HERE = os.path.dirname(__file__)
os.environ.setdefault("AWS_DEFAULT_REGION", "eu-north-1")


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(HERE, "..", path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def test_api_returns_reports_newest_first():
    api = load("lambdas/cost_api/lambda_function.py", "cost_api")
    fake_items = [
        {"report_date": "2026-12-01", "month_to_date_usd": Decimal("1.5")},
        {"report_date": "2026-12-07", "month_to_date_usd": Decimal("2.2")},
    ]
    with mock.patch.object(api.table, "scan", return_value={"Items": fake_items}):
        response = api.lambda_handler({}, None)

    assert response["statusCode"] == 200
    body = json.loads(response["body"])
    assert [r["report_date"] for r in body] == ["2026-12-07", "2026-12-01"]
    assert body[0]["month_to_date_usd"] == 2.2


def test_api_handles_no_reports():
    api = load("lambdas/cost_api/lambda_function.py", "cost_api")
    with mock.patch.object(api.table, "scan", return_value={"Items": []}):
        response = api.lambda_handler({}, None)
    assert json.loads(response["body"]) == []
