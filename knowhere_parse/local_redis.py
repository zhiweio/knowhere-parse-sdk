"""In-process Redis shim for local SDK usage.

The upstream worker reuses production Redis helpers (MinerU quota, optional task
status keys). This module patches ``redis.Redis`` to ``fakeredis.FakeRedis`` so
the SDK never opens a TCP connection to a real Redis server.

Pattern adapted from ``shared.testing.contract_runtime`` in knowhere-shared.
"""

from __future__ import annotations

import sys
from typing import Any, cast

import fakeredis
import redis as redis_sync

_fake_server: fakeredis.FakeServer | None = None
_installed: bool = False


class _LocalFakeSyncRedis(fakeredis.FakeRedis):
    """Drop connection-pool kwargs and route all clients to one FakeServer."""

    def __init__(self, *args: object, **kwargs: object) -> None:
        kwargs.pop("connection_pool", None)
        kwargs.setdefault("decode_responses", True)
        redis_kwargs: dict[str, Any] = cast(dict[str, Any], kwargs)
        super().__init__(
            *args,
            server=_get_fake_server(),
            **redis_kwargs,
        )

    @classmethod
    def from_url(
        cls,
        url: str,
        *args: object,
        **kwargs: object,
    ) -> fakeredis.FakeRedis:
        kwargs.setdefault("decode_responses", True)
        redis_kwargs: dict[str, Any] = cast(dict[str, Any], kwargs)
        return fakeredis.FakeRedis.from_url(
            url,
            *args,
            server=_get_fake_server(),
            **redis_kwargs,
        )


def _get_fake_server() -> fakeredis.FakeServer:
    global _fake_server
    if _fake_server is None:
        _fake_server = fakeredis.FakeServer()
    return _fake_server


def _reset_redis_service_factory() -> None:
    redis_factory_module = sys.modules.get("shared.services.redis.redis_sync_service")
    if redis_factory_module is None:
        return
    factory = getattr(redis_factory_module, "SyncRedisServiceFactory", None)
    reset = getattr(factory, "reset", None)
    if callable(reset):
        reset()


def _reset_quota_manager_singletons() -> None:
    for module_name in (
        "app.services.document_parser.providers.mineru.quota_manager",
        "shared.services.ai.ali_quota_manager",
    ):
        module = sys.modules.get(module_name)
        if module is not None and hasattr(module, "_quota_manager"):
            module._quota_manager = None


def install_local_redis() -> None:
    """Patch sync Redis clients to use an in-process FakeServer.

    Idempotent: safe to call multiple times. Must run before the first
    ``SyncRedisServiceFactory.get_service()`` call in the process.
    """
    global _installed

    if _installed:
        return

    redis_sync.Redis = _LocalFakeSyncRedis  # type: ignore[misc,assignment]
    redis_sync.from_url = _LocalFakeSyncRedis.from_url  # type: ignore[attr-defined]
    _reset_redis_service_factory()
    _reset_quota_manager_singletons()
    _installed = True


def reset_local_redis_state() -> None:
    """Clear the shared FakeServer (mainly for tests)."""
    global _fake_server
    _fake_server = fakeredis.FakeServer()
    _reset_redis_service_factory()
    _reset_quota_manager_singletons()
