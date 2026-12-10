import subprocess

import pytest
from app.core.config import Settings
from app.providers.akshare import AKShareProvider
from app.providers.base import Call, FetchError

CALL = Call("profile", "测试", "fixture", {"symbol": "000001"})


def test_timeout_retries_at_most_once_and_does_not_cache(monkeypatch, tmp_path):
    calls = []

    def time_out(*args, **kwargs):
        calls.append(kwargs["timeout"])
        raise subprocess.TimeoutExpired("test stub", 1)

    monkeypatch.setattr(subprocess, "run", time_out)
    monkeypatch.setattr("app.providers.akshare.time.sleep", lambda _: None)
    provider = AKShareProvider(Settings(data_dir=tmp_path, http_timeout=1))
    with pytest.raises(FetchError, match="超过 1 秒"):
        provider.fetch(CALL)
    assert calls == [1.0, 1.0]
    assert not list(provider.cache.glob("*.json"))


def test_cached_response_keeps_retrieval_time(monkeypatch, tmp_path):
    provider = AKShareProvider(Settings(data_dir=tmp_path))
    requests = []

    def receive(call):
        requests.append(call)
        return {"version": "test-only", "rows": [{"example": 1}]}

    monkeypatch.setattr(provider, "_request", receive)
    fresh = provider.fetch(CALL)
    cached = provider.fetch(CALL)
    assert not fresh.cached and cached.cached and cached.retrieved_at == fresh.retrieved_at
    assert requests == [CALL]
