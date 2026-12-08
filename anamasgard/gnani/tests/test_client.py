from unittest.mock import MagicMock

import pytest
from dify_plugin.errors.model import InvokeAuthorizationError, InvokeRateLimitError

from provider import client


def reply(status, payload=None, headers=None):
    response = MagicMock(status_code=status, headers=headers or {})
    response.__enter__.return_value = response
    response.json.return_value = payload or {}
    return response


def test_authentication_and_backoff(monkeypatch):
    post = MagicMock(side_effect=[reply(429, headers={"Retry-After": "2"}), reply(200)])
    sleep = MagicMock()
    monkeypatch.setattr(client.requests, "post", post)
    monkeypatch.setattr(client.time, "sleep", sleep)
    with client.post("demo-key", "/stt/v3"):
        pass
    assert post.call_count == 2
    assert post.call_args.kwargs["headers"] == {"X-API-Key-ID": "demo-key"}
    assert not post.call_args.kwargs["allow_redirects"]
    sleep.assert_any_call(2)


@pytest.mark.parametrize(
    "code", ["daily_token_quota_exceeded", "DAILY_TOKEN_QUOTA_EXCEEDED"]
)
def test_daily_quota_and_invalid_credentials(monkeypatch, code):
    post = MagicMock(
        side_effect=[reply(429, {"detail": {"error_code": code}}), reply(401)]
    )
    monkeypatch.setattr(client.requests, "post", post)
    with (
        pytest.raises(InvokeRateLimitError, match="midnight"),
        client.post("quota-key", "/v1/chat/completions"),
    ):
        pytest.fail()
    with pytest.raises(InvokeAuthorizationError), client.post("invalid-key", "/stt/v3"):
        pytest.fail()
    assert post.call_count == 2
