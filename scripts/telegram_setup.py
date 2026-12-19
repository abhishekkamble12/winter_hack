"""Provision a dedicated bot or register the webhook from the deployed stack outputs."""

import argparse
import os
import re
import secrets
import sys
import warnings
from getpass import GetPassWarning, getpass
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from common.config import get_table_name
from common.parameters import secret
from telegram.bot import telegram, telegram_request


def hidden_input(prompt):
    if not sys.stdin.isatty():
        raise SystemExit("Use an interactive terminal for hidden input.")
    with warnings.catch_warnings():
        warnings.simplefilter("error", GetPassWarning)
        return getpass(prompt).strip()


def read_token():
    token = hidden_input("Dedicated BotFather token (hidden): ")
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
        raise SystemExit("Invalid token format.")
    return token


def add_bot(ssm):
    token = read_token()
    identity = telegram_request(token, "getMe")
    current = telegram_request(token, "getWebhookInfo")
    if not identity.get("is_bot") or current.get("url") or current.get("pending_update_count"):
        raise SystemExit("Use a new dedicated bot with no webhook or pending updates.")
    print("Verified bot @" + identity["username"])
    if input("Connect this bot to Blanket Run? Type yes to continue: ").strip().lower() != "yes":
        raise SystemExit("Cancelled. No token was stored.")
    ssm.put_parameter(
        Name="/blanket-run/telegram-bot-token", Type="SecureString", Value=token, Overwrite=False
    )
    print("Created encrypted bot token.")


def approve(db, volunteer_id):
    if not volunteer_id or not volunteer_id.isdecimal():
        raise SystemExit("Supply --volunteer-id from the verified private chat.")
    db.update_item(
        TableName=get_table_name("Volunteers"),
        Key={"volunteerId": {"S": volunteer_id}},
        UpdateExpression="SET active = :yes",
        ConditionExpression="regState = :complete",
        ExpressionAttributeValues={":yes": {"BOOL": True}, ":complete": {"S": "complete"}},
    )
    print("Volunteer approved.")


def provision(ssm):
    token = read_token()
    key = hidden_input("New coordinator key (at least 20 characters, hidden): ")
    if len(key) < 20 or not key.isascii() or not key.isprintable():
        raise SystemExit("Invalid coordinator key.")
    for name, value in [
        ("coordinator-key", key),
        ("telegram-bot-token", token),
        ("telegram-webhook-secret", secrets.token_urlsafe(32)),
    ]:
        ssm.put_parameter(
            Name="/blanket-run/" + name, Type="SecureString", Value=value, Overwrite=False
        )
    print("Created three encrypted parameters.")


def connect(stack_name):
    stack = boto3.client("cloudformation").describe_stacks(StackName=stack_name)["Stacks"][0]
    outputs = {o["OutputKey"]: o["OutputValue"] for o in stack["Outputs"]}
    url = outputs["WebhookUrl"]
    region = stack["StackId"].split(":")[3]
    expected = f"https://{outputs['ApiId']}.execute-api.{region}.amazonaws.com/telegram/webhook"
    if url != expected:
        raise SystemExit("Unexpected webhook endpoint. Check stack outputs.")
    prefix = next(
        p["ParameterValue"] for p in stack["Parameters"] if p["ParameterKey"] == "SecretPrefix"
    )
    os.environ["TELEGRAM_BOT_TOKEN_PARAMETER"] = prefix + "/telegram-bot-token"
    os.environ["TELEGRAM_WEBHOOK_SECRET_PARAMETER"] = prefix + "/telegram-webhook-secret"
    current = telegram("getWebhookInfo")
    if current["url"] not in ("", url):
        raise SystemExit("This bot already has a different webhook. Use a dedicated bot.")
    telegram(
        "setWebhook",
        url=url,
        secret_token=secret("TELEGRAM_WEBHOOK_SECRET"),
        allowed_updates=["message", "callback_query"],
    )
    if telegram("getWebhookInfo")["url"] != url:
        raise SystemExit("Webhook verification failed.")
    print("Verified webhook registration for", stack_name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["provision", "connect", "add-bot", "approve"])
    parser.add_argument("--stack", default="blanket-run")
    parser.add_argument("--volunteer-id")
    args = parser.parse_args()
    if args.action == "provision":
        provision(boto3.client("ssm"))
    elif args.action == "add-bot":
        add_bot(boto3.client("ssm"))
    elif args.action == "approve":
        approve(boto3.client("dynamodb"), args.volunteer_id)
    else:
        connect(args.stack)
