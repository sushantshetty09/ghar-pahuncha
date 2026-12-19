import boto3
import pytest
from moto import mock_aws

from local_tables import create_tables_from_template

@pytest.fixture(autouse=True)
def aws_env(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.delenv("DYNAMODB_ENDPOINT", raising=False)
    monkeypatch.delenv("DEMO_FOG_OVERRIDE", raising=False)
    monkeypatch.delenv("DEMO_TIME_SCALE", raising=False)
    for name in ("SNS_ENABLED", "SNS_ENDPOINT", "APP_URL", "MODEL_API_KEY", "GEMINI_API_KEY", "AGENT_TIMEOUT_S", "GEMINI_THINKING", "GOOGLE_API_KEY"):
        monkeypatch.delenv(name, raising=False)


@pytest.fixture(autouse=True)
def no_real_weather(monkeypatch):
    """Tests never call Open-Meteo. Weather is "unavailable" unless a test stubs fetch_forecast."""
    from common import fog

    def offline(lat, lng):
        raise OSError("network disabled in tests")

    monkeypatch.setattr(fog, "fetch_forecast", offline)
    fog.clear_cache()
    yield
    fog.clear_cache()


@pytest.fixture
def repo():
    from common.db import Repository

    with mock_aws():
        # Create the tables exactly as template.yaml defines them, so tests catch drift.
        create_tables_from_template(boto3.client("dynamodb"))
        yield Repository(groups_table="GroupsTable", members_table="MembersTable", trips_table="TripsTable")


@pytest.fixture
def api(repo, monkeypatch):
    """Calls handlers the way API Gateway would, against the moto tables."""
    import json

    from common import db

    monkeypatch.setattr(db, "get_repository", lambda: repo)
    from common import http

    monkeypatch.setattr(http, "get_repository", lambda: repo)

    def call(module: str, method="GET", path_params=None, body=None, token=None, query=None):
        import importlib

        handler = importlib.import_module(f"handlers.{module}.app").handler
        headers = {"content-type": "application/json"}
        if token:
            headers["authorization"] = f"Bearer {token}"
        event = {
            "requestContext": {"http": {"method": method}},
            "pathParameters": path_params or {},
            "queryStringParameters": query,
            "headers": headers,
            "body": json.dumps(body) if body is not None else None,
        }
        res = handler(event, None)
        return res["statusCode"], json.loads(res["body"])

    return call
