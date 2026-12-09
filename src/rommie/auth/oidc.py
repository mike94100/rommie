"""OIDC client implementation."""

import base64
import hashlib
import secrets
from typing import Any, cast
from urllib.parse import urlencode

import httpx
from authlib.jose import JsonWebKey, jwt

from rommie.config import Settings, get_settings


class OIDCClient:
    """OIDC client for authentication."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()
        self._jwks_cache: dict | None = None
        self._discovery_cache: dict | None = None

    @property
    def issuer(self) -> str:
        return self.settings.auth.oidc.issuer

    @property
    def client_id(self) -> str:
        return self.settings.auth.oidc.client_id

    @property
    def client_secret(self) -> str:
        return self.settings.auth.oidc.client_secret

    @property
    def redirect_uri(self) -> str:
        configured = self.settings.auth.oidc.redirect_uri
        if configured:
            return configured
        # Default to the backend callback (it completes login server-side and
        # redirects to "/"); an empty redirect_uri is rejected by providers.
        return f"{self.settings.app.base_url.rstrip('/')}/auth/callback"

    @property
    def scopes(self) -> list[str]:
        return self.settings.auth.oidc.scopes

    async def get_discovery_document(self) -> dict:
        """Get OIDC discovery document."""
        if self._discovery_cache is None:
            async with httpx.AsyncClient() as client:
                response = await client.get(
                    f"{self.issuer.rstrip('/')}/.well-known/openid-configuration"
                )
                response.raise_for_status()
                self._discovery_cache = response.json()
        return self._discovery_cache

    async def get_jwks(self) -> dict:
        """Get JSON Web Key Set."""
        if self._jwks_cache is None:
            discovery = await self.get_discovery_document()
            jwks_uri = discovery.get("jwks_uri")
            if not jwks_uri:
                raise ValueError("No JWKS URI in discovery document")

            async with httpx.AsyncClient() as client:
                response = await client.get(jwks_uri)
                response.raise_for_status()
                self._jwks_cache = response.json()
        return self._jwks_cache

    def generate_code_verifier(self) -> str:
        """Generate PKCE code verifier."""
        return secrets.token_urlsafe(32)

    def generate_code_challenge(self, code_verifier: str) -> str:
        """Generate PKCE code challenge from verifier."""
        digest = hashlib.sha256(code_verifier.encode()).digest()
        return base64.urlsafe_b64encode(digest).decode().rstrip("=")

    def build_authorization_url(
        self,
        code_challenge: str,
        state: str,
    ) -> str:
        """Build OIDC authorization URL."""
        discovery = self.get_discovery_document_sync()
        auth_endpoint = discovery.get("authorization_endpoint")
        if not auth_endpoint:
            raise ValueError("No authorization endpoint in discovery document")

        params = {
            "response_type": "code",
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "scope": " ".join(self.scopes),
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
        }

        return f"{auth_endpoint}?{urlencode(params)}"

    def get_discovery_document_sync(self) -> dict:
        """Get discovery document synchronously (for building URL)."""
        import httpx

        response = httpx.get(
            f"{self.issuer.rstrip('/')}/.well-known/openid-configuration",
            timeout=10.0,
        )
        response.raise_for_status()
        return cast("dict[str, Any]", response.json())

    async def exchange_code_for_tokens(
        self,
        code: str,
        code_verifier: str,
    ) -> dict[str, Any]:
        """Exchange authorization code for tokens."""
        discovery = await self.get_discovery_document()
        token_endpoint = discovery.get("token_endpoint")
        if not token_endpoint:
            raise ValueError("No token endpoint in discovery document")

        data = {
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": self.redirect_uri,
            "client_id": self.client_id,
            "client_secret": self.client_secret,
            "code_verifier": code_verifier,
        }

        async with httpx.AsyncClient() as client:
            response = await client.post(token_endpoint, data=data)
            response.raise_for_status()
            return cast("dict[str, Any]", response.json())

    async def get_user_info(self, access_token: str) -> dict[str, Any]:
        """Get user info from OIDC provider."""
        discovery = await self.get_discovery_document()
        userinfo_endpoint = discovery.get("userinfo_endpoint")
        if not userinfo_endpoint:
            raise ValueError("No userinfo endpoint in discovery document")

        async with httpx.AsyncClient() as client:
            response = await client.get(
                userinfo_endpoint,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            response.raise_for_status()
            return cast("dict[str, Any]", response.json())

    async def validate_id_token(self, id_token: str) -> dict[str, Any]:
        """Validate ID token."""
        jwks = await self.get_jwks()
        key = JsonWebKey.import_key_set(jwks)

        claims = jwt.decode(id_token, key)
        claims.validate()

        # Verify issuer and audience
        if claims.get("iss") != self.issuer:
            raise ValueError("Invalid issuer")
        if claims.get("aud") != self.client_id:
            raise ValueError("Invalid audience")

        return dict(claims)
