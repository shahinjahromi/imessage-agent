from __future__ import annotations

from fastapi import HTTPException, Security
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

security = HTTPBearer(auto_error=False)


def verify_bearer(expected_token: str, credentials: HTTPAuthorizationCredentials | None) -> None:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Missing bearer token")
    if not expected_token or credentials.credentials != expected_token:
        raise HTTPException(status_code=403, detail="Invalid token")


def bearer_dependency(expected_token: str):
    async def dep(credentials: HTTPAuthorizationCredentials | None = Security(security)) -> None:
        verify_bearer(expected_token, credentials)

    return dep
