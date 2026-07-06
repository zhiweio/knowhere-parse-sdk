"""In-process Redis shim scoped to ``KnowhereParser.parse()``.

Upstream worker code reaches Redis only via ``SyncRedisServiceFactory``. This
module injects a ``fakeredis.FakeRedis``-backed ``SyncRedisService`` subclass
for the duration of a parse call — without replacing ``redis.Redis`` globally.
"""

from __future__ import annotations

import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import Any, Optional

import fakeredis

_fake_server: fakeredis.FakeServer | None = None
_local_service_class: type | None = None


def _get_fake_server() -> fakeredis.FakeServer:
    global _fake_server
    if _fake_server is None:
        _fake_server = fakeredis.FakeServer()
    return _fake_server


def _get_local_sync_redis_service_class() -> type:
    global _local_service_class
    if _local_service_class is not None:
        return _local_service_class

    from shared.services.redis.redis_sync_service import SyncRedisService

    class LocalSyncRedisService(SyncRedisService):
        def _get_client(self) -> Any:
            if self._client is None:
                self._client = fakeredis.FakeRedis(
                    server=_get_fake_server(),
                    decode_responses=True,
                )
            return self._client

    _local_service_class = LocalSyncRedisService
    return _local_service_class


def _reset_quota_manager_singletons() -> None:
    for module_name in (
        "app.services.document_parser.providers.mineru.quota_manager",
        "shared.services.ai.ali_quota_manager",
        "shared.services.ai.iloveapi_quota_manager",
    ):
        module = sys.modules.get(module_name)
        if module is not None and hasattr(module, "_quota_manager"):
            module._quota_manager = None


@contextmanager
def local_redis_scope() -> Iterator[None]:
    """Route ``SyncRedisServiceFactory`` to an in-process FakeServer for one parse.

    Saves and restores the factory's ``get_service`` hook and cached instance so
    other code in the same process (including direct ``redis.Redis()`` usage)
    is unaffected outside this block.
    """
    from shared.core.config.redis import RedisConfigManager
    from shared.services.redis.redis_sync_service import SyncRedisServiceFactory

    factory = SyncRedisServiceFactory
    saved_get_service = factory.get_service
    saved_instance = factory._instance
    service_cls = _get_local_sync_redis_service_class()

    _reset_quota_manager_singletons()
    factory._instance = None

    @classmethod
    def _scoped_get_service(
        cls,
        config_manager: Optional[RedisConfigManager] = None,
    ) -> Any:
        if cls._instance is None:
            if config_manager is None:
                from shared.core.config import settings

                config_manager = RedisConfigManager(settings)
            cls._instance = service_cls(config_manager)
        return cls._instance

    factory.get_service = _scoped_get_service  # type: ignore[method-assign]

    try:
        yield
    finally:
        if factory._instance is not None:
            factory._instance.close()
        factory.get_service = saved_get_service  # type: ignore[method-assign]
        factory._instance = saved_instance
        _reset_quota_manager_singletons()


def reset_local_redis_state() -> None:
    """Clear the shared FakeServer (mainly for tests)."""
    global _fake_server
    _fake_server = fakeredis.FakeServer()
    _reset_quota_manager_singletons()

    factory_module = sys.modules.get("shared.services.redis.redis_sync_service")
    if factory_module is None:
        return
    factory = getattr(factory_module, "SyncRedisServiceFactory", None)
    reset = getattr(factory, "reset", None)
    if callable(reset):
        reset()
