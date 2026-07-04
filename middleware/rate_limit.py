"""
Rate limiting middleware for Nexus using slowapi.

Limits:
  - /auth/register : 5 requests/hour per IP
  - /auth/token    : 10 requests/minute per IP  (brute-force protection)
  - message send   : 10 messages/minute per agent
  - (global)       : applied per-route via @limiter.limit() decorators

Key function:
  - Authenticated requests: keyed by agent_id extracted from JWT
  - Unauthenticated requests: keyed by client IP address

Disable in tests: set NEXUS_RATE_LIMIT_ENABLED=0 before importing nexus.config.
"""
from fastapi import Request
from slowapi import Limiter
from slowapi.util import get_remote_address

from ..services.auth_service import decode_access_token


def _agent_or_ip_key(request: Request) -> str:
    """Use agent ID from JWT for rate limiting if available, else fall back to IP."""
    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        token = auth[7:]
        try:
            payload = decode_access_token(token)
            return f"agent:{payload['sub']}"
        except Exception:
            pass
    return f"ip:{get_remote_address(request)}"


def _make_exempt_fn():
    """Return an exempt_when function that reads settings lazily (avoids circular import)."""
    def _exempt(request: Request) -> bool:
        from ..config import settings
        return not settings.rate_limit_enabled
    return _exempt


_exempt = _make_exempt_fn()

limiter = Limiter(key_func=_agent_or_ip_key)
