"""Tests for the in-process Redis shim."""

from __future__ import annotations

import knowhere_parse.runtime as rt
from knowhere_parse.local_redis import install_local_redis, reset_local_redis_state
from knowhere_parse.runtime import bootstrap_runtime


def test_install_local_redis_uses_fakeredis(monkeypatch) -> None:
    """MinerU quota manager must work without a real Redis TCP connection."""
    monkeypatch.setattr(rt, "_BOOTSTRAPPED", False)
    monkeypatch.setenv("MINERU_API_KEYS", "local-redis-test-key")
    reset_local_redis_state()

    bootstrap_runtime()

    from app.services.document_parser.providers.mineru.quota_manager import (
        get_mineru_quota_manager,
    )

    lease = get_mineru_quota_manager().acquire_request(operation="test")
    assert lease.api_key == "local-redis-test-key"


def test_install_local_redis_is_idempotent(monkeypatch) -> None:
    """Repeated installs must not break an already-patched client."""
    monkeypatch.setattr(rt, "_BOOTSTRAPPED", False)
    reset_local_redis_state()

    install_local_redis()
    install_local_redis()

    from shared.services.redis.redis_sync_service import SyncRedisServiceFactory

    service = SyncRedisServiceFactory.get_service()
    assert service.set("sdk:test", "ok", ttl=60) is True
    assert service.get("sdk:test") == "ok"
