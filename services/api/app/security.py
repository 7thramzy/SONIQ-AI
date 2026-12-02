import secrets
from fastapi import Header, HTTPException
from .config import settings
async def require_api_key(authorization: str | None = Header(default=None)):
    if not settings.api_key: return
    supplied = authorization.removeprefix('Bearer ').strip() if authorization else ''
    if not secrets.compare_digest(supplied, settings.api_key):
        raise HTTPException(status_code=401, detail='Invalid or missing bearer token')
