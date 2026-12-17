"""CDSE (Copernicus Data Space Ecosystem) Authentication Provider.

Provides OAuth2 token management for CDSE API access.
Supports both client credentials (client_id/secret) and resource owner password (username/password) flows.
"""

import time
from dataclasses import dataclass
from typing import Optional
import httpx

from app.core.config import get_settings


@dataclass
class CDSEToken:
    """CDSE access token with expiry tracking."""
    access_token: str
    token_type: str = "Bearer"
    expires_in: int = 1800  # default 30 minutes
    obtained_at: float = 0.0

    def is_expired(self, buffer_seconds: int = 60) -> bool:
        """Check if token is expired (with buffer)."""
        if self.obtained_at == 0:
            return True
        return (time.time() - self.obtained_at) >= (self.expires_in - buffer_seconds)

    def auth_header(self) -> str:
        """Return Authorization header value."""
        return f"{self.token_type} {self.access_token}"


class CDSEAuthProvider:
    """Manages CDSE OAuth2 authentication.

    Supports two authentication flows:
    1. Client Credentials (client_id + client_secret) - preferred for server-to-server
    2. Resource Owner Password (username + password) - fallback for user contexts
    """

    def __init__(self):
        self.settings = get_settings()
        self._token: Optional[CDSEToken] = None
        self._token_url = "https://identity.dataspace.copernicus.eu/auth/realms/CDSE/protocol/openid-connect/token"

    def _has_client_credentials(self) -> bool:
        return bool(self.settings.cdse_client_id and self.settings.cdse_client_secret)

    def _has_user_credentials(self) -> bool:
        return bool(self.settings.cdse_username and self.settings.cdse_password)

    async def get_token(self) -> Optional[CDSEToken]:
        """Get valid access token, refreshing if needed."""
        if self._token and not self._token.is_expired():
            return self._token

        # Try client credentials first
        if self._has_client_credentials():
            self._token = await self._fetch_client_credentials_token()
            if self._token:
                return self._token

        # Fallback to username/password
        if self._has_user_credentials():
            self._token = await self._fetch_password_token()
            if self._token:
                return self._token

        return None

    async def _fetch_client_credentials_token(self) -> Optional[CDSEToken]:
        """Fetch token using client credentials flow."""
        data = {
            "grant_type": "client_credentials",
            "client_id": self.settings.cdse_client_id,
            "client_secret": self.settings.cdse_client_secret,
        }
        return await self._request_token(data)

    async def _fetch_password_token(self) -> Optional[CDSEToken]:
        """Fetch token using resource owner password flow."""
        data = {
            "grant_type": "password",
            "client_id": "cdse-public",
            "username": self.settings.cdse_username,
            "password": self.settings.cdse_password,
        }
        return await self._request_token(data)

    async def _request_token(self, data: dict) -> Optional[CDSEToken]:
        """Make token request to CDSE identity provider."""
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.post(self._token_url, data=data)
                if resp.status_code != 200:
                    return None
                token_data = resp.json()
                return CDSEToken(
                    access_token=token_data.get("access_token", ""),
                    token_type=token_data.get("token_type", "Bearer"),
                    expires_in=token_data.get("expires_in", 1800),
                    obtained_at=time.time(),
                )
        except Exception:
            return None

    async def get_auth_header(self) -> Optional[str]:
        """Get Authorization header for API requests."""
        token = await self.get_token()
        if token:
            return token.auth_header()
        return None


# Global auth provider instance
_cdse_auth: Optional[CDSEAuthProvider] = None


def get_cdse_auth() -> CDSEAuthProvider:
    """Get or create global CDSE auth provider."""
    global _cdse_auth
    if _cdse_auth is None:
        _cdse_auth = CDSEAuthProvider()
    return _cdse_auth