"""API-key authentication and production guards for RegOps AI.

Defaults:
- ENVIRONMENT=production -> AUTH_ENABLED defaults to true, ALLOW_DEMO_ENDPOINTS defaults to false.
- ENVIRONMENT=development (default) -> AUTH_ENABLED defaults to false, ALLOW_DEMO_ENDPOINTS defaults to true.

When AUTH_ENABLED=true, configure comma-separated keys in:
- REGOPS_API_KEYS (standard reviewer/operator access)
- REGOPS_ADMIN_KEYS (admin access, also accepted as standard API keys)
"""
import hmac
import os
from fastapi import Header, HTTPException


def is_production() -> bool:
    return os.environ.get("ENVIRONMENT", "development").strip().lower() == "production"


def is_auth_enabled() -> bool:
    raw = os.environ.get("AUTH_ENABLED")
    if raw is not None:
        return raw.strip().lower() in ("1", "true", "yes")
    return is_production()


def are_demo_endpoints_allowed() -> bool:
    raw = os.environ.get("ALLOW_DEMO_ENDPOINTS")
    if raw is not None:
        return raw.strip().lower() in ("1", "true", "yes")
    return not is_production()


def _parse_keys(env_var: str) -> list[str]:
    raw = os.environ.get(env_var, "")
    return [k.strip() for k in raw.split(",") if k.strip()]


def _extract_token(x_api_key: str | None, authorization: str | None) -> str | None:
    if x_api_key and x_api_key.strip():
        return x_api_key.strip()
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    return None


def _matches_any(token: str, allowed_keys: list[str]) -> bool:
    return any(hmac.compare_digest(token, key) for key in allowed_keys)


def require_api_key(
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> str:
    """Validate an API key when AUTH_ENABLED=true; returns role ('dev' | 'user' | 'admin')."""
    if not is_auth_enabled():
        return "dev"

    admin_keys = _parse_keys("REGOPS_ADMIN_KEYS")
    user_keys = _parse_keys("REGOPS_API_KEYS")
    if not admin_keys and not user_keys:
        raise HTTPException(
            status_code=503,
            detail="Authentication is enabled but no API keys are configured.",
        )

    token = _extract_token(x_api_key, authorization)
    if not token:
        raise HTTPException(status_code=401, detail="Missing API key.")

    if _matches_any(token, admin_keys):
        return "admin"
    if _matches_any(token, user_keys):
        return "user"

    raise HTTPException(status_code=403, detail="Invalid API key.")


def require_admin_key(
    x_api_key: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> str:
    """Validate an admin API key when AUTH_ENABLED=true."""
    if not is_auth_enabled():
        return "dev"

    admin_keys = _parse_keys("REGOPS_ADMIN_KEYS")
    if not admin_keys:
        raise HTTPException(
            status_code=503,
            detail="Admin authentication is enabled but REGOPS_ADMIN_KEYS is not configured.",
        )

    token = _extract_token(x_api_key, authorization)
    if not token:
        raise HTTPException(status_code=401, detail="Missing admin API key.")

    if _matches_any(token, admin_keys):
        return "admin"

    raise HTTPException(status_code=403, detail="Admin privileges required.")


def ensure_demo_allowed() -> None:
    if not are_demo_endpoints_allowed():
        raise HTTPException(
            status_code=403,
            detail="Demo endpoints are disabled in production. Set ALLOW_DEMO_ENDPOINTS=true to override.",
        )
