"""Tests for the scoped in-process Redis shim."""

from __future__ import annotations

import redis as redis_sync

import knowhere_parse.runtime as rt
from knowhere_parse.local_redis import local_redis_scope, reset_local_redis_state
from knowhere_parse.runtime import bootstrap_runtime


def test_local_redis_scope_uses_fakeredis(monkeypatch) -> None:
    """MinerU quota manager must work without a real Redis TCP connection."""
    monkeypatch.setattr(rt, "_BOOTSTRAPPED", False)
    monkeypatch.setenv("MINERU_API_KEYS", "local-redis-test-key")
    reset_local_redis_state()

    bootstrap_runtime()

    with local_redis_scope():
        from app.services.document_parser.providers.mineru.quota_manager import (
            get_mineru_quota_manager,
        )

        lease = get_mineru_quota_manager().acquire_request(operation="test")
        assert lease.api_key == "local-redis-test-key"


def test_local_redis_scope_does_not_patch_redis_class(monkeypatch) -> None:
    """``redis.Redis`` must remain the real client class outside the scope."""
    monkeypatch.setattr(rt, "_BOOTSTRAPPED", False)
    reset_local_redis_state()
    bootstrap_runtime()

    original_redis_cls = redis_sync.Redis

    with local_redis_scope():
        from shared.services.redis.redis_sync_service import SyncRedisServiceFactory

        service = SyncRedisServiceFactory.get_service()
        assert service.set("sdk:test", "ok", ttl=60) is True
        assert service.get("sdk:test") == "ok"
        assert redis_sync.Redis is original_redis_cls

    assert redis_sync.Redis is original_redis_cls


def test_local_redis_scope_restores_factory(monkeypatch) -> None:
    """Factory state must be restored after the scope exits."""
    monkeypatch.setattr(rt, "_BOOTSTRAPPED", False)
    reset_local_redis_state()
    bootstrap_runtime()

    from shared.services.redis.redis_sync_service import SyncRedisServiceFactory

    with local_redis_scope():
        scoped_service = SyncRedisServiceFactory.get_service()
        scoped_service.set("scoped:key", "scoped", ttl=60)

    # After restore, a previously cached real instance (if any) is returned;
    # scoped writes must not leak into a fresh factory when none was cached.
    assert SyncRedisServiceFactory._instance is None or (
        SyncRedisServiceFactory.get_service().get("scoped:key") is None
    )
