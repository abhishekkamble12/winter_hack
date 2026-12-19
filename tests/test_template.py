"""Offline contract checks for the SAM template."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml

from common.config import DEFAULT_TABLE_PREFIX, TABLE_ENTITIES, get_table_name, get_table_names

TEMPLATE_PATH = Path(__file__).resolve().parents[1] / "template.yaml"


class _CfnLoader(yaml.SafeLoader):
    """Load CloudFormation short-form intrinsic tags as plain mappings."""


def _construct_cfn_tag(loader: _CfnLoader, tag_suffix: str, node: yaml.Node) -> dict[str, Any]:
    if isinstance(node, yaml.ScalarNode):
        value: Any = loader.construct_scalar(node)
    elif isinstance(node, yaml.SequenceNode):
        value = loader.construct_sequence(node, deep=True)
    else:
        value = loader.construct_mapping(node, deep=True)
    return {f"!{tag_suffix}": value}


_CfnLoader.add_multi_constructor("!", _construct_cfn_tag)


def _load_template() -> dict[str, Any]:
    with TEMPLATE_PATH.open(encoding="utf-8") as template_file:
        return yaml.load(template_file, Loader=_CfnLoader)


def _resources_by_type(template: dict[str, Any], resource_type: str) -> dict[str, Any]:
    return {
        logical_id: resource
        for logical_id, resource in template["Resources"].items()
        if resource["Type"] == resource_type
    }


def _key_schema(schema: list[dict[str, str]]) -> list[tuple[str, str]]:
    return [(entry["AttributeName"], entry["KeyType"]) for entry in schema]


EXPECTED_TABLE_SHAPES: dict[str, tuple[list[tuple[str, str]], dict[str, list[tuple[str, str]]]]] = {
    "Items": (
        [("itemId", "HASH")],
        {
            "status-window-index": [("status", "HASH"), ("windowEnd", "RANGE")],
        },
    ),
    "Tasks": (
        [("taskId", "HASH")],
        {
            "status-lease-index": [("status", "HASH"), ("leaseExpiresAt", "RANGE")],
            "offer-id-index": [("offerId", "HASH")],
            "request-id-index": [("requestId", "HASH")],
        },
    ),
    "Volunteers": (
        [("volunteerId", "HASH")],
        {
            "area-index": [("areaId", "HASH"), ("volunteerId", "RANGE")],
        },
    ),
    "Locations": ([("locationId", "HASH")], {}),
    "Stats": ([("counterName", "HASH")], {}),
    "ProcessedUpdates": ([("dedupeKey", "HASH")], {}),
}

EXPECTED_DASHBOARD_ROUTES = {
    "POST /ingest",
    "PATCH /items/{itemId}",
    "POST /items/{itemId}/approve",
    "POST /items/{itemId}/reject",
    "POST /match/run",
    "POST /tasks/{taskId}/dispatch",
    "PATCH /tasks/{taskId}",
    "POST /tasks/{taskId}/cancel",
    "GET /board",
    "GET /stats",
}


def test_template_parameters_use_canonical_config_names() -> None:
    template = _load_template()
    parameters = template["Parameters"]

    assert template["Transform"] == "AWS::Serverless-2016-10-31"
    assert parameters["SecretPrefix"]["Default"] == "/blanket-run"
    assert parameters["DemoSpeed"]["AllowedValues"] == ["0", "1"]
    assert parameters["DemoSpeed"]["Default"] == "0"
    assert parameters["TablePrefix"]["Default"] == DEFAULT_TABLE_PREFIX

    functions = _resources_by_type(template, "AWS::Serverless::Function")
    function_env = next(iter(functions.values()))["Properties"]["Environment"]["Variables"]
    assert function_env["DEMO_SPEED"] == {"!Ref": "DemoSpeed"}
    assert function_env["TABLE_PREFIX"] == {"!Ref": "TablePrefix"}
    assert "AWS_REGION" not in function_env  # reserved by the Lambda runtime
    assert template["Outputs"]["ApiEndpoint"]["Value"] == {
        "!Sub": "https://${BoardHttpApi}.execute-api.${AWS::Region}.${AWS::URLSuffix}"
    }


def test_six_tables_match_data_model_keys_and_gsis() -> None:
    template = _load_template()
    tables = _resources_by_type(template, "AWS::DynamoDB::Table")
    assert len(tables) == 6

    resolved_names = {table_name: entity for entity, table_name in get_table_names().items()}
    assert set(resolved_names) == {get_table_name(entity) for entity in TABLE_ENTITIES}

    seen_entities: set[str] = set()
    for table in tables.values():
        props = table["Properties"]
        assert props["BillingMode"] == "PAY_PER_REQUEST"
        assert "ProvisionedThroughput" not in props
        table_name_expr = props["TableName"]["!Sub"]
        assert table_name_expr.startswith("${TablePrefix}-")
        entity = table_name_expr.removeprefix("${TablePrefix}-")
        assert entity in EXPECTED_TABLE_SHAPES
        assert props["TableName"] == {"!Sub": f"${{TablePrefix}}-{entity}"}
        seen_entities.add(entity)

        expected_keys, expected_gsis = EXPECTED_TABLE_SHAPES[entity]
        assert _key_schema(props["KeySchema"]) == expected_keys
        attribute_types = {
            attr["AttributeName"]: attr["AttributeType"] for attr in props["AttributeDefinitions"]
        }
        assert all(attr_type == "S" for attr_type in attribute_types.values())

        gsis = {gsi["IndexName"]: gsi for gsi in props.get("GlobalSecondaryIndexes", [])}
        assert set(gsis) == set(expected_gsis)
        used_attributes = {name for name, _ in expected_keys}
        for index_name, expected_schema in expected_gsis.items():
            gsi = gsis[index_name]
            assert _key_schema(gsi["KeySchema"]) == expected_schema
            assert gsi["Projection"] == {"ProjectionType": "ALL"}
            used_attributes.update(name for name, _ in expected_schema)
        assert set(attribute_types) == used_attributes

    assert seen_entities == set(EXPECTED_TABLE_SHAPES)


def test_http_api_isolates_dashboard_webhook_and_workflow() -> None:
    template = _load_template()
    apis = _resources_by_type(template, "AWS::Serverless::HttpApi")
    functions = _resources_by_type(template, "AWS::Serverless::Function")
    state_machines = _resources_by_type(template, "AWS::Serverless::StateMachine")

    assert len(apis) == 1
    assert set(functions) == {"ApiFunction", "TelegramFunction", "WorkflowFunction"}
    machine = state_machines["DeliveryWorkflow"]["Properties"]
    assert machine["Type"] == "STANDARD"
    assert machine["DefinitionUri"] == "workflow.asl.json"
    assert functions["ApiFunction"]["Properties"]["Environment"]["Variables"][
        "STATE_MACHINE_ARN"
    ] == {"!Ref": "DeliveryWorkflow"}
    webhook = functions["TelegramFunction"]["Properties"]["Events"]["TelegramRoute"]["Properties"]
    assert webhook["Path"] == "/telegram/webhook" and webhook["Method"] == "POST"
    assert "Events" not in functions["WorkflowFunction"]["Properties"]

    api_logical_id = next(iter(apis))
    function = next(iter(functions.values()))
    props = function["Properties"]
    assert props["Runtime"] == "python3.12"
    assert props["Handler"] == "api.handler.lambda_handler"
    assert props["CodeUri"] == "src/"

    routes: set[str] = set()
    for event in props["Events"].values():
        assert event["Type"] == "HttpApi"
        event_props = event["Properties"]
        assert event_props["ApiId"] == {"!Ref": api_logical_id}
        assert event_props["PayloadFormatVersion"] == "2.0"
        routes.add(f"{event_props['Method']} {event_props['Path']}")

    assert routes == EXPECTED_DASHBOARD_ROUTES
    assert "POST /telegram/webhook" not in routes


def test_api_role_is_least_privilege_with_no_wildcard_actions_or_resources() -> None:
    template = _load_template()
    roles = _resources_by_type(template, "AWS::IAM::Role")
    log_groups = _resources_by_type(template, "AWS::Logs::LogGroup")
    assert len(roles) == 1
    assert len(log_groups) == 1

    log_group_id, log_group = next(iter(log_groups.items()))
    assert log_group["Properties"]["LogGroupName"] == {"!Sub": "/aws/lambda/${AWS::StackName}-api"}
    assert log_group["Properties"]["RetentionInDays"] > 0

    role = next(iter(roles.values()))
    statements = [
        statement
        for policy in role["Properties"]["Policies"]
        for statement in policy["PolicyDocument"]["Statement"]
    ]
    actions: set[str] = set()
    for statement in statements:
        statement_actions = statement["Action"]
        if isinstance(statement_actions, str):
            statement_actions = [statement_actions]
        resources = statement["Resource"]
        if not isinstance(resources, list):
            resources = [resources]
        for action in statement_actions:
            assert "*" not in action
            actions.add(action)
        for resource in resources:
            assert resource != "*"
            if isinstance(resource, dict):
                assert all(value != "*" for value in resource.values())

    assert "dynamodb:DeleteItem" not in actions
    assert "dynamodb:Scan" not in actions
    assert not any(action.startswith("dynamodb:Delete") for action in actions)
    assert actions == {
        "dynamodb:GetItem",
        "dynamodb:Query",
        "dynamodb:UpdateItem",
        "states:StartExecution",
        "ssm:GetParameter",
        "dynamodb:PutItem",
        "logs:CreateLogStream",
        "logs:PutLogEvents",
    }

    trust_policy = role["Properties"]["AssumeRolePolicyDocument"]["Statement"]
    assert len(trust_policy) == 1
    assert trust_policy[0]["Action"] == "sts:AssumeRole"
    assert trust_policy[0]["Principal"] == {"Service": "lambda.amazonaws.com"}

    logs_statements = [
        statement for statement in statements if "logs:CreateLogStream" in statement["Action"]
    ]
    assert len(logs_statements) == 1
    assert logs_statements[0]["Resource"] == [{"!Sub": f"${{{log_group_id}.Arn}}:*"}]
