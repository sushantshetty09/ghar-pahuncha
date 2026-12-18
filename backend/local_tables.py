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


def create_tables_from_template(client: Any, existing_ok: bool = False) -> list[str]:
    """Creates each table under its logical name (GroupsTable, ...)."""
    existing = set(client.list_tables()["TableNames"]) if existing_ok else set()
    created = []
    for name, props in table_definitions().items():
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
