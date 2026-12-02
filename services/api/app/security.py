import secrets

from fastapi import Header, HTTPException

from .config import settings


async def require_api_key(authorization: str | None = Header(default=None)) -> None:
    """Fail closed when the shared API key is missing or the supplied token is invalid.

    Health/readiness endpoints intentionally do not depend on this function.
    """
    configured = settings.api_key.strip()
    if not configured:
        raise HTTPException(
            status_code=503,
            detail="API authentication is not configured; set API_KEY before using protected endpoints",
        )

    scheme, separator, token = (authorization or "").partition(" ")
    if not separator or scheme.lower() != "bearer" or not token.strip():
        raise HTTPException(status_code=401, detail="A bearer token is required")

    if not secrets.compare_digest(token.strip(), configured):
        raise HTTPException(status_code=401, detail="Invalid bearer token")
