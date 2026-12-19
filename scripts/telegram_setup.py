"""Provision a dedicated bot or register the webhook from the deployed stack outputs."""

import argparse
import os
import re
import secrets
import sys
from getpass import getpass
from pathlib import Path

import boto3

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from common.parameters import secret
from telegram.bot import telegram


def provision(ssm):
    token = getpass("Dedicated BotFather token (hidden): ").strip()
    key = getpass("New coordinator key (at least 20 characters, hidden): ").strip()
    if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token) or len(key) < 20 or not key.isascii():
        raise SystemExit("Invalid token format or coordinator key.")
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
    parser.add_argument("action", choices=["provision", "connect"])
    parser.add_argument("--stack", default="blanket-run")
    args = parser.parse_args()
    if args.action == "provision":
        provision(boto3.client("ssm"))
    else:
        connect(args.stack)
