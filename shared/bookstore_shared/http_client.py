"""Internal HTTP client with per-contract timeout and retry (MICROSERVICES_ARCHITECTURE.md section 5).

Rules enforced here:
 - every call carries X-Request-ID (current request, or a new one), X-Service-Name and X-Internal-Token;
 - timeout and retry come from the named contract, never from the call site;
 - retry happens only for contracts marked idempotent, and only on timeout / connection error / 5xx;
   a 4xx is an answer, never retried;
 - a non-idempotent write that times out is NOT retried: the caller gets UPSTREAM_TIMEOUT and must reconcile.
"""
import asyncio
from dataclasses import dataclass, field
from typing import Any

import httpx

from .errors import ApiError
from .internal_auth import CALLER_HEADER, TOKEN_HEADER
from .request_context import HEADER as REQUEST_ID_HEADER, get_request_id, new_request_id


@dataclass(frozen=True)
class Contract:
    name: str
    timeout_s: float
    retries: int = 0
    backoff_s: tuple = ()
    idempotent: bool = False

    def __post_init__(self):
        if self.retries and not self.idempotent:
            raise ValueError(f"contract {self.name}: retries require an idempotent operation")
        if self.retries and len(self.backoff_s) < self.retries:
            raise ValueError(f"contract {self.name}: one backoff value per retry")

    @property
    def max_duration_s(self) -> float:
        """Upper bound of one call() including retries and backoff (each attempt is cut at timeout_s in total)."""
        return (self.retries + 1) * self.timeout_s + sum(self.backoff_s[: self.retries])


@dataclass
class Reply:
    status_code: int
    body: Any
    attempts: int
    headers: dict = field(default_factory=dict)


class InternalClient:
    """One pooled httpx.AsyncClient per service (creating a client per call costs a TLS context and a new TCP
    connection each time). Timeout is applied per call from the contract. Call aclose() on shutdown."""

    def __init__(self, service_name: str, internal_token: str, transport: httpx.AsyncBaseTransport | None = None):
        self.service_name = service_name
        self._token = internal_token
        self._transport = transport
        self._client: httpx.AsyncClient | None = None

    def _http(self) -> httpx.AsyncClient:
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(transport=self._transport, limits=httpx.Limits(max_connections=20, max_keepalive_connections=10))
        return self._client

    async def aclose(self) -> None:
        if self._client is not None:
            await self._client.aclose()

    def headers(self, extra: dict | None = None) -> dict:
        h = {REQUEST_ID_HEADER: get_request_id() or new_request_id(), CALLER_HEADER: self.service_name, TOKEN_HEADER: self._token}
        h.update(extra or {})
        return h

    async def call(self, contract: Contract, method: str, url: str, *, json: Any = None, headers: dict | None = None,
                   upstream: str = "upstream") -> Reply:
        attempts = 0
        last_exc: Exception | None = None
        while True:
            attempts += 1
            try:
                # httpx timeouts apply per phase (connect/read/write/pool); wait_for caps the WHOLE attempt, so a peer that
                # trickles bytes cannot keep a call (and an outbox lease) alive past the contract.
                r = await asyncio.wait_for(
                    self._http().request(method, url, json=json, headers=self.headers(headers), timeout=contract.timeout_s),
                    timeout=contract.timeout_s)
                if r.status_code < 500:
                    try:
                        body = r.json()
                    except ValueError:
                        body = r.text
                    return Reply(r.status_code, body, attempts, dict(r.headers))
                last_exc = ApiError(502, "UPSTREAM_ERROR", f"{upstream} gặp lỗi xử lý")
            except (httpx.TimeoutException, asyncio.TimeoutError):
                last_exc = ApiError(504, "UPSTREAM_TIMEOUT", f"{upstream} phản hồi quá thời gian chờ")
            except httpx.RequestError:
                last_exc = ApiError(503, "UPSTREAM_UNAVAILABLE", f"Không thể kết nối tới {upstream}")
            if attempts > contract.retries:
                raise last_exc
            await asyncio.sleep(contract.backoff_s[attempts - 1])
