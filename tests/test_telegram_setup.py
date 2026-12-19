"""Bot setup must fail closed before saving a token or changing a webhook."""

from unittest.mock import Mock

import pytest

from scripts import telegram_setup as setup


@pytest.mark.parametrize(
    "info,answer,allowed",
    [
        ({"url": "https://example.org"}, "yes", False),
        ({"url": "", "pending_update_count": 1}, "yes", False),
        ({"url": ""}, "no", False),
        ({"url": ""}, "yes", True),
    ],
)
def test_add_bot(monkeypatch, capsys, info, answer, allowed):
    ssm = Mock()
    token = "test-only-placeholder"
    monkeypatch.setattr(setup, "read_token", lambda: token)
    request = Mock(side_effect=[{"is_bot": True, "username": "demo_bot"}, info])
    monkeypatch.setattr(setup, "telegram_request", request)
    monkeypatch.setattr("builtins.input", lambda _: answer)
    if allowed:
        setup.add_bot(ssm)
        ssm.put_parameter.assert_called_once_with(
            Name="/blanket-run/telegram-bot-token", Type="SecureString", Value=token, Overwrite=False
        )
    else:
        with pytest.raises(SystemExit):
            setup.add_bot(ssm)
        ssm.put_parameter.assert_not_called()
    assert token not in capsys.readouterr().out
    assert [call.args[1] for call in request.call_args_list] == ["getMe", "getWebhookInfo"]
