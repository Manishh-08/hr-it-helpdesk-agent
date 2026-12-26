"""Shared runtime API client pools to keep TLS/HTTP connections warm across requests."""

from __future__ import annotations

import asyncio
import weakref
from functools import lru_cache
from typing import Any

from openai import AsyncOpenAI, OpenAI
from qdrant_client import QdrantClient

from src.config import get_settings

# Key AsyncOpenAI instances by running event loop so FastAPI shares a single warm pool
# while standalone scripts using sequential asyncio.run() calls never hit closed loops.
_async_openai_clients: weakref.WeakKeyDictionary[asyncio.AbstractEventLoop, AsyncOpenAI] = (
    weakref.WeakKeyDictionary()
)


def _openai_client_kwargs() -> dict[str, Any]:
    settings = get_settings()
    kwargs: dict[str, Any] = {"api_key": settings.llm_api_key}
    if settings.effective_base_url:
        kwargs["base_url"] = settings.effective_base_url
    return kwargs


def get_async_openai_client() -> AsyncOpenAI:
    loop = asyncio.get_running_loop()
    client = _async_openai_clients.get(loop)
    if client is None:
        client = AsyncOpenAI(**_openai_client_kwargs())
        _async_openai_clients[loop] = client
    return client


@lru_cache(maxsize=1)
def get_sync_openai_client() -> OpenAI:
    return OpenAI(**_openai_client_kwargs())


@lru_cache(maxsize=1)
def get_qdrant_client() -> QdrantClient:
    settings = get_settings()
    return QdrantClient(url=settings.qdrant_url, check_compatibility=False)
