"""
Proxy pool manager with rotation and failure handling.
Used by the data ingestion service for outbound HTTP requests.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, field
from typing import Callable

logger = logging.getLogger(__name__)


@dataclass
class ProxyEndpoint:
    host: str
    port: int
    failures: int = 0
    last_used: float = 0.0
    disabled: bool = False


class ProxyRotationManager:
    """Round-robin proxy rotation with automatic failure quarantine."""

    def __init__(
        self,
        proxies: list[ProxyEndpoint],
        *,
        max_failures: int = 3,
        cooldown_seconds: float = 60.0,
    ) -> None:
        self._proxies = proxies
        self._max_failures = max_failures
        self._cooldown_seconds = cooldown_seconds
        self._index = 0

    def get_next_proxy(self) -> ProxyEndpoint | None:
        """Return the next healthy proxy using round-robin selection."""
        active = [p for p in self._proxies if not p.disabled]
        if not active:
            logger.warning("No active proxies available in pool")
            return None

        proxy = active[self._index % len(active)]
        self._index = (self._index + 1) % len(active)
        proxy.last_used = time.time()
        return proxy

    def report_failure(self, proxy: ProxyEndpoint, error: Exception | None = None) -> None:
        """
        Record a proxy failure. After max_failures the proxy is disabled
        until cooldown elapses, then it may be re-enabled automatically.
        """
        proxy.failures += 1
        logger.error(
            "Proxy failure %s:%s (count=%s): %s",
            proxy.host,
            proxy.port,
            proxy.failures,
            error,
        )
        if proxy.failures >= self._max_failures:
            proxy.disabled = True
            logger.warning(
                "Proxy %s:%s quarantined after %d failures",
                proxy.host,
                proxy.port,
                proxy.failures,
            )

    def report_success(self, proxy: ProxyEndpoint) -> None:
        """Reset failure counter on successful request."""
        proxy.failures = 0
        if proxy.disabled:
            proxy.disabled = False
            logger.info("Proxy %s:%s re-enabled after success", proxy.host, proxy.port)

    def release_expired_quarantine(self) -> None:
        """Re-enable proxies whose cooldown period has passed."""
        now = time.time()
        for proxy in self._proxies:
            if proxy.disabled and (now - proxy.last_used) >= self._cooldown_seconds:
                proxy.disabled = False
                proxy.failures = 0
                logger.info("Proxy %s:%s released from quarantine", proxy.host, proxy.port)


def execute_with_proxy_retry(
    manager: ProxyRotationManager,
    request_fn: Callable[[ProxyEndpoint], bool],
    *,
    max_attempts: int = 5,
) -> bool:
    """
    Execute request_fn against rotating proxies until success or attempts exhausted.
    Implements failure handling: rotate proxy, quarantine on repeated errors.
    """
    manager.release_expired_quarantine()

    for attempt in range(max_attempts):
        proxy = manager.get_next_proxy()
        if proxy is None:
            logger.error("Proxy pool exhausted on attempt %d", attempt + 1)
            return False

        try:
            if request_fn(proxy):
                manager.report_success(proxy)
                return True
            manager.report_failure(proxy, RuntimeError("request_fn returned False"))
        except Exception as exc:
            manager.report_failure(proxy, exc)

    logger.error("All proxy attempts failed after %d tries", max_attempts)
    return False
