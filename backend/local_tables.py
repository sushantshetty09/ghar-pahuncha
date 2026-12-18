"""Create the DynamoDB tables defined in template.yaml (for tests and the local API)."""

from pathlib import Path
from typing import Any

import yaml

TEMPLATE = Path(__file__).resolve().parent / "template.yaml"


class _CfnLoader(yaml.SafeLoader):
    """Reads template.yaml, ignoring CloudFormation tags like !Ref and !Sub."""


_CfnLoader.add_multi_constructor("!", lambda loader, suffix, node: None)


def table_definitions() -> dict[str, dict[str, Any]]:
    resources = yaml.load(TEMPLATE.read_text(), Loader=_CfnLoader)["Resources"]
    return {
        name: res["Properties"]
        for name, res in resources.items()
        if res["Type"] == "AWS::DynamoDB::Table"
    }


#: The env var each handler reads for a table's name (see template.yaml's Globals).
TABLE_ENV = {"GroupsTable": "GROUPS_TABLE", "MembersTable": "MEMBERS_TABLE", "TripsTable": "TRIPS_TABLE"}


def create_tables_from_template(client: Any, existing_ok: bool = False) -> list[str]:
    """Creates each table under the name the handlers will use: GROUPS_TABLE etc. if set (e.g. from
    backend/.env), otherwise its logical name (GroupsTable, ...)."""
    import os

    existing = set(client.list_tables()["TableNames"]) if existing_ok else set()
    created = []
    for logical, props in table_definitions().items():
        name = (os.environ.get(TABLE_ENV.get(logical, "")) or "").strip() or logical
        if name in existing:
            continue
        kwargs: dict[str, Any] = {
            "TableName": name,
            "BillingMode": props["BillingMode"],
            "AttributeDefinitions": props["AttributeDefinitions"],
            "KeySchema": props["KeySchema"],
        }
        if "GlobalSecondaryIndexes" in props:
            kwargs["GlobalSecondaryIndexes"] = props["GlobalSecondaryIndexes"]
        client.create_table(**kwargs)
        created.append(name)
    return created


if __name__ == "__main__":
    # Create the tables in LocalStack / DynamoDB Local, e.g. before `sam local start-api`.
    import argparse
    import os

    import boto3

    parser = argparse.ArgumentParser(description="Create template.yaml's DynamoDB tables locally")
    parser.add_argument("--endpoint", default=os.environ.get("DYNAMODB_ENDPOINT", "http://localhost:4566"))
    args = parser.parse_args()
    client = boto3.client(
        "dynamodb",
        endpoint_url=args.endpoint,
        region_name=os.environ.get("AWS_REGION", "ap-south-1"),
        aws_access_key_id=os.environ.get("AWS_ACCESS_KEY_ID", "local"),
        aws_secret_access_key=os.environ.get("AWS_SECRET_ACCESS_KEY", "local"),
    )
    created = create_tables_from_template(client, existing_ok=True)
    print(f"Created: {', '.join(created)}" if created else "Tables already exist")
