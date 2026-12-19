"""Temporary local tables with the same keys and indexes as the SAM template."""

import os
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import yaml
from moto import mock_aws

from common.dynamo import get_dynamodb_client


@contextmanager
def local_tables():
    settings = {
        "AWS_REGION": "ap-south-1",
        "PARSER_MODE": "fallback",
        "COORDINATOR_KEY": "local",
        "TABLE_PREFIX": "blanket-local",
        "STATE_MACHINE_ARN": "",
        "LOCAL_SIMULATION": "1",
    }
    template = Path(__file__).resolve().parents[1] / "template.yaml"
    resources = yaml.load(template.read_text(encoding="utf8"), Loader=yaml.BaseLoader)["Resources"]
    with patch.dict(os.environ, settings), mock_aws():
        client = get_dynamodb_client()
        for resource in resources.values():
            if resource["Type"] == "AWS::DynamoDB::Table":
                props = resource["Properties"]
                props["TableName"] = props["TableName"].replace(
                    "${TablePrefix}", settings["TABLE_PREFIX"]
                )
                props.pop("TimeToLiveSpecification", None)
                client.create_table(**props)
        yield client
