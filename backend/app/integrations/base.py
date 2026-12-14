from abc import ABC
from dataclasses import dataclass, field
from datetime import datetime, timezone
import time
from typing import Any

import httpx


@dataclass
class ProviderResult:
    provider: str
    dataset_name: str
    status: str  # available | not_configured | temporarily_unavailable | rate_limited | no_data
    records: list[dict[str, Any]] = field(default_factory=list)
    metadata: dict[str, Any] = field(default_factory=dict)
    attribution: str = ""
    license: str = ""
    fetched_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    error_message: str | None = None


class ProviderAdapter(ABC):
    provider_name: str = "generic"
    default_timeout: float = 15.0
    max_retries: int = 2

    def _request_with_retry(
        self,
        method: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        json_body: dict[str, Any] | None = None,
        timeout: float | None = None,
    ) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(timeout=timeout or self.default_timeout) as client:
                    resp = client.request(method, url, params=params, headers=headers, json=json_body)
                if resp.status_code == 429 and attempt < self.max_retries:
                    retry_after = float(resp.headers.get("Retry-After", 1.0 * (attempt + 1)))
                    time.sleep(min(retry_after, 5.0))
                    continue
                if resp.status_code >= 500 and attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
                    continue
                return resp
            except httpx.RequestError as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(0.5 * (attempt + 1))
        assert last_exc is not None
        raise last_exc
