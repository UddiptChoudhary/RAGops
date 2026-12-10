"""API key authentication dependency."""

import hmac

from fastapi import Header, HTTPException, Request, status


def verify_api_key(
    request: Request,
    x_api_key: str | None = Header(default=None, alias="X-API-Key"),
) -> None:
    """Validate X-API-Key header when API_KEY is configured on app settings."""
    expected = request.app.state.settings.api_key.strip()
    if not expected:
        return
    if not x_api_key or not hmac.compare_digest(x_api_key, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API key",
        )
