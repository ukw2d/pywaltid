"""
Low-level async HTTP foundation for all Walt.id API adapters.

Provides a persistent connection pool, configurable timeouts, and
exponential-backoff retry on transient failures (5xx, connection errors).
"""

import asyncio
import logging
from typing import Any

import httpx

logger = logging.getLogger(__name__)

_RETRY_BASE_DELAY = 1.0  # seconds; doubled each attempt


class WaltidError(Exception):
    def __init__(self, api: str, status: int, body: str) -> None:
        super().__init__(f"walt.id {api} -> HTTP {status}: {body[:200]}")
        self.status = status


class BaseAPI:
    """
    Shared async HTTP adapter base class for Walt.id services.

    Manages a single persistent AsyncClient (connection pooling, keep-alive)
    and retries transient failures with exponential backoff.

    Not abstract — no @abstractmethod decorators. Subclass to add service-
    specific paths and operations; satisfy the corresponding Protocol so
    callers remain decoupled from concrete types.
    """

    def __init__(
        self,
        base_url: str,
        *,
        timeout: float = 30.0,
        max_retries: int = 3,
        mock: bool = False,
    ) -> None:
        self._base_url = base_url
        self._timeout = timeout
        self._max_retries = max_retries
        self._mock = mock
        self._http: httpx.AsyncClient | None = None

    async def __aenter__(self) -> "BaseAPI":
        self._http = httpx.AsyncClient(base_url=self._base_url, timeout=self._timeout)
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._http:
            await self._http.aclose()
            self._http = None

    @property
    def is_mock(self) -> bool:
        return self._mock

    async def _call(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        content: bytes | None = None,
        headers: dict | None = None,
    ) -> Any:
        if self._http is None:
            raise RuntimeError("use as an async context manager")

        last_exc: Exception | None = None
        delay = _RETRY_BASE_DELAY

        for attempt in range(1, self._max_retries + 2):  # +1 for the initial try
            try:
                logger.debug("-> %s %s (attempt %d)", method, path, attempt)
                r = await self._http.request(
                    method, path, json=json, content=content, headers=headers
                )
                logger.debug("<- HTTP %d", r.status_code)

                if r.status_code >= 500 and attempt <= self._max_retries:
                    last_exc = WaltidError(path, r.status_code, r.text)
                    logger.warning("Transient %d on %s; retry in %.0fs", r.status_code, path, delay)
                    await asyncio.sleep(delay)
                    delay *= 2
                    continue

                if r.status_code not in (200, 201):
                    raise WaltidError(path, r.status_code, r.text)

                try:
                    return r.json()
                except Exception:
                    return r.text

            except httpx.ConnectError as exc:
                if attempt > self._max_retries:
                    raise
                last_exc = exc
                logger.warning("ConnectError on %s; retry in %.0fs: %s", path, delay, exc)
                await asyncio.sleep(delay)
                delay *= 2

        raise last_exc  # type: ignore[misc]

    async def _get(self, path: str) -> Any:
        return await self._call("GET", path)

    async def _post(self, path: str, body: Any) -> Any:
        return await self._call("POST", path, json=body)
