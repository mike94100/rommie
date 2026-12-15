"""OIDC client implementation."""

import base64
import hashlib
import math
import secrets
import time
from typing import Any, cast
from urllib.parse import urlencode

import httpx
from joserfc import jwk, jwt
from joserfc.errors import MissingKeyError
from joserfc.jwk import KeySetSerialization

from rommie.config import Settings, get_settings


def _numeric_date(claims: dict[str, Any], name: str) -> int | float:
    """Return a NumericDate claim, rejecting bools and non-numeric values."""
    value = claims[name]
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ValueError(f"Invalid {name} claim")
    if isinstance(value, float) and not math.isfinite(value):
        raise ValueError(f"Invalid {name} claim")
    return value


def _check_id_token_claims(
    claims: dict[str, Any],
    *,
    issuer: str,
    client_id: str,
    expected_nonce: str | None = None,
    now: int | None = None,
) -> None:
    """Validate standard ID-token claims (signature is checked by jwt.decode).

    joserfc's ``jwt.decode`` verifies the signature but does not validate
    the NumericDate claims (unlike the previous library's
    ``claims.validate()``), so ``exp``/``iat``/``nbf`` are enforced here:
    ``exp`` is required, and any present NumericDate must be an int or
    float (never a bool or a numeric string).
    """
    if claims.get("iss") != issuer:
        raise ValueError("Invalid issuer")

    aud = claims.get("aud")
    audiences = [aud] if isinstance(aud, str) else list(aud or [])
    if client_id not in audiences:
        raise ValueError("Invalid audience")

    current = now if now is not None else int(time.time())

    if "exp" not in claims:
        raise ValueError("ID token missing exp claim")
    exp = _numeric_date(claims, "exp")
    if exp <= current:
        raise ValueError("ID token expired")

    if "nbf" in claims and _numeric_date(claims, "nbf") > current:
        raise ValueError("ID token not yet valid")

    if "iat" in claims and _numeric_date(claims, "iat") > current:
        raise ValueError("ID token iat is in the future")

    if expected_nonce is not None and claims.get("nonce") != expected_nonce:
        raise ValueError("Invalid nonce")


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
            async with httpx.AsyncClient(timeout=30.0) as client:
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

            async with httpx.AsyncClient(timeout=30.0) as client:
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

    async def build_authorization_url(
        self,
        code_challenge: str,
        state: str,
        nonce: str | None = None,
    ) -> str:
        """Build OIDC authorization URL (async discovery — never block the loop)."""
        discovery = await self.get_discovery_document()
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
        if nonce:
            params["nonce"] = nonce

        return f"{auth_endpoint}?{urlencode(params)}"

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

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.post(token_endpoint, data=data)
            response.raise_for_status()
            return cast("dict[str, Any]", response.json())

    async def get_user_info(self, access_token: str) -> dict[str, Any]:
        """Get user info from OIDC provider."""
        discovery = await self.get_discovery_document()
        userinfo_endpoint = discovery.get("userinfo_endpoint")
        if not userinfo_endpoint:
            raise ValueError("No userinfo endpoint in discovery document")

        async with httpx.AsyncClient(timeout=30.0) as client:
            response = await client.get(
                userinfo_endpoint,
                headers={"Authorization": f"Bearer {access_token}"},
            )
            response.raise_for_status()
            return cast("dict[str, Any]", response.json())

    async def validate_id_token(
        self, id_token: str, expected_nonce: str | None = None
    ) -> dict[str, Any]:
        """Validate ID token signature (via JWKS) and standard claims."""
        jwks = await self.get_jwks()
        if not (jwks.get("keys") or []):
            raise ValueError("OIDC provider JWKS has no keys")
        try:
            # import_key_set skips entries with unknown kty (RFC 7517 §5).
            key_set = jwk.KeySet.import_key_set(cast(KeySetSerialization, jwks))
        except MissingKeyError as exc:
            raise ValueError("OIDC provider JWKS has no keys") from exc

        token = jwt.decode(
            id_token,
            key_set,
            algorithms=[
                "HS256",
                "HS384",
                "HS512",
                "RS256",
                "RS384",
                "RS512",
                "PS256",
                "PS384",
                "PS512",
                "ES256",
                "ES384",
                "ES512",
                "EdDSA",
            ],
        )  # signature/header check; explicit allowlist excludes "none"
        result = dict(token.claims)
        _check_id_token_claims(
            result,
            issuer=self.issuer,
            client_id=self.client_id,
            expected_nonce=expected_nonce,
        )
        return result
