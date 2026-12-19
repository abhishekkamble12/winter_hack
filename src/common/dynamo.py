"""Shared low-level DynamoDB operations for the API and workflow."""

import os
from decimal import Decimal

import boto3
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

# Remove transient callback material in the same transaction as the terminal status.
CLEAR_CALLBACKS = " REMOVE tokens, nonce, claimNonce, releaseCode, releaseFor, lastCallback"

_writer = TypeSerializer()
_reader = TypeDeserializer()


def get_dynamodb_client(client=None):
    if client is not None:
        return client
    return boto3.client("dynamodb", region_name=os.environ.get("AWS_REGION"))


def serialize_item(record):
    return {
        key: _writer.serialize(Decimal(str(value)) if isinstance(value, float) else value)
        for key, value in record.items()
        if value is not None
    }


def deserialize_item(record):
    row = {key: _reader.deserialize(value) for key, value in record.items()}
    if row.get("windowEnd") == "~":
        row.pop("windowEnd")
    return row


def put_item(client, table, record, **options):
    # A missing sort key would hide undated items from the status index.
    if "itemId" in record and not record.get("windowEnd"):
        record = {**record, "windowEnd": "~"}
    client.put_item(TableName=table, Item=serialize_item(record), **options)


def get_item(client, table, key):
    row = client.get_item(TableName=table, Key=serialize_item(key), ConsistentRead=True)
    return deserialize_item(row["Item"]) if "Item" in row else None


def rows_by_status(client, table, index, status):
    pages = client.get_paginator("query").paginate(
        TableName=table,
        IndexName=index,
        KeyConditionExpression="#s = :s",
        ExpressionAttributeNames={"#s": "status"},
        ExpressionAttributeValues={":s": {"S": status}},
    )
    for page in pages:
        for row in page["Items"]:
            yield deserialize_item(row)
