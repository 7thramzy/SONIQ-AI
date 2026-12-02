import asyncio

import pytest
from fastapi import HTTPException

from app import security


def test_api_key_guard_fails_closed_when_secret_is_unset(monkeypatch):
    monkeypatch.setattr(security.settings, "api_key", "")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(security.require_api_key(None))
    assert exc.value.status_code == 503


@pytest.mark.parametrize("header", [None, "", "token", "Basic abc", "Bearer"])
def test_api_key_guard_rejects_missing_or_malformed_bearer_header(monkeypatch, header):
    monkeypatch.setattr(security.settings, "api_key", "test-secret")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(security.require_api_key(header))
    assert exc.value.status_code == 401


def test_api_key_guard_rejects_wrong_token(monkeypatch):
    monkeypatch.setattr(security.settings, "api_key", "test-secret")
    with pytest.raises(HTTPException) as exc:
        asyncio.run(security.require_api_key("Bearer wrong-secret"))
    assert exc.value.status_code == 401


def test_api_key_guard_accepts_correct_bearer_token(monkeypatch):
    monkeypatch.setattr(security.settings, "api_key", "test-secret")
    assert asyncio.run(security.require_api_key("Bearer test-secret")) is None
