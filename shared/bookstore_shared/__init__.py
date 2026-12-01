"""BookStore3P shared foundation (P6-01).

Small, dependency-light building blocks reused by every service:
request context / correlation id, uniform API errors, internal-call authentication,
JWT/role/ownership helpers, an internal HTTP client with per-contract timeout and retry,
and the transactional outbox (writer + lease-based worker).
"""
__version__ = "0.1.0"
