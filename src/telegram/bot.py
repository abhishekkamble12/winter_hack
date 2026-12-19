"""Telegram transport and private-chat volunteer registration."""

import http.client
import json

from common.config import get_table_name
from common.dynamo import get_item, put_item
from common.parameters import secret
from parser.locations import get_approved_locations


def telegram(method, **payload):
    return telegram_request(secret("TELEGRAM_BOT_TOKEN"), method, **payload)


def telegram_request(token, method, **payload):
    if not token:
        raise RuntimeError("Bot token missing")
    conn = http.client.HTTPSConnection("api.telegram.org", timeout=4)
    try:
        conn.request(
            "POST",
            f"/bot{token}/{method}",
            json.dumps(payload),
            {"Content-Type": "application/json"},
        )
        response = conn.getresponse()
        result = json.loads(response.read())
        if response.status != 200 or not result.get("ok"):
            raise RuntimeError("Telegram request rejected")
        return result["result"]
    except (OSError, ValueError, http.client.HTTPException):
        raise RuntimeError("Telegram request failed") from None
    finally:
        conn.close()


def send(chat, text, buttons=()):
    args = {"chat_id": chat, "text": text}
    if buttons:
        args["reply_markup"] = {
            "inline_keyboard": [[{"text": title, "callback_data": data}] for title, data in buttons]
        }
    message = telegram("sendMessage", **args)
    if buttons and isinstance(message, dict):
        keyboard = message.get("reply_markup", {}).get("inline_keyboard", [])
        actual = [[(b.get("text"), b.get("callback_data")) for b in row] for row in keyboard]
        if actual != [[button] for button in buttons]:
            raise RuntimeError("Unexpected Telegram keyboard")
        print("Telegram keyboard verified")


def register(client, message, area_id=None):
    chat = message.get("chat") or {}
    if chat.get("type") != "private" or not chat.get("id"):
        return
    user = str(chat["id"])
    table = get_table_name("Volunteers")
    key = {"volunteerId": user}
    text = str(message.get("text", "")).strip()
    areas = {loc.locationId: loc.name for loc in get_approved_locations() if loc.kind == "area"}
    if area_id is not None:
        if area_id in areas:
            put_item(client, table, {**key, "areaId": area_id, "regState": "name", "active": False})
            send(user, "Reply with the display name you want to use.")
    elif text == "/start":
        send(
            user,
            "Choose your pickup area.",
            [(name, "v1|regarea|" + loc) for loc, name in areas.items()],
        )
    elif text == "/stop":
        put_item(client, table, {**key, "active": False})
        send(user, "You will no longer receive new pickup offers.")
    elif text and not text.startswith("/"):
        row = get_item(client, table, key)
        if row and row.get("regState") == "name":
            put_item(
                client, table, {**row, "regState": "complete", "active": False, "name": text[:48]}
            )
            send(
                user,
                "Awaiting coordinator approval for "
                + areas[row["areaId"]]
                + ". Your volunteer ID is "
                + user
                + ". Use /stop to pause offers.",
            )
