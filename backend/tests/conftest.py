from pathlib import Path

import boto3
import pytest
import yaml
from moto import mock_aws

TEMPLATE = Path(__file__).resolve().parents[1] / "template.yaml"
TABLES = ("GroupsTable", "MembersTable", "TripsTable")


class _CfnLoader(yaml.SafeLoader):
    """Reads template.yaml, ignoring CloudFormation tags like !Ref and !Sub."""


_CfnLoader.add_multi_constructor("!", lambda loader, suffix, node: None)


def _table_definitions() -> dict[str, dict]:
    resources = yaml.load(TEMPLATE.read_text(), Loader=_CfnLoader)["Resources"]
    return {name: resources[name]["Properties"] for name in TABLES}


@pytest.fixture(autouse=True)
def aws_env(monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.setenv("AWS_DEFAULT_REGION", "ap-south-1")
    monkeypatch.setenv("AWS_REGION", "ap-south-1")
    monkeypatch.delenv("DYNAMODB_ENDPOINT", raising=False)


@pytest.fixture
def repo():
    from common.db import Repository

    with mock_aws():
        client = boto3.client("dynamodb")
        # Create the tables exactly as template.yaml defines them, so tests catch drift.
        for name, props in _table_definitions().items():
            kwargs = {
                "TableName": name,
                "BillingMode": props["BillingMode"],
                "AttributeDefinitions": props["AttributeDefinitions"],
                "KeySchema": props["KeySchema"],
            }
            if "GlobalSecondaryIndexes" in props:
                kwargs["GlobalSecondaryIndexes"] = props["GlobalSecondaryIndexes"]
            client.create_table(**kwargs)
        yield Repository(groups_table="GroupsTable", members_table="MembersTable", trips_table="TripsTable")
