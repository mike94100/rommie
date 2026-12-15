"""Signed ID-token validation via joserfc (HS256 OctKey + module-scope RSA2048)."""

import base64
import json
import time
from types import SimpleNamespace

import pytest
from joserfc import jwk, jwt
from joserfc.errors import JoseError

from rommie.auth.oidc import OIDCClient

ISSUER = "https://idp.example.com"
CLIENT_ID = "rommie"

SECRET = b"0123456789abcdef0123456789abcdef0123456789abcdef"  # 48 bytes
KEY = jwk.OctKey.import_key(SECRET)
JWKS = {"keys": [{**KEY.as_dict(), "kid": "test-key"}]}

RSA_KEY = jwk.RSAKey.generate_key(2048)
RSA_JWKS = {"keys": [{**RSA_KEY.as_dict(private=False), "kid": "rsa-test"}]}


def _claims(**overrides):
    now = int(time.time())
    base = {
        "iss": ISSUER,
        "aud": CLIENT_ID,
        "sub": "user-1",
        "exp": now + 3600,
    }
    base.update(overrides)
    return base


def _sign(claims, kid="test-key"):
    return jwt.encode({"alg": "HS256", "kid": kid, "typ": "JWT"}, claims, KEY)


def _sign_rsa(claims, alg):
    return jwt.encode(
        {"alg": alg, "kid": "rsa-test", "typ": "JWT"},
        claims,
        RSA_KEY,
        algorithms=[alg],
    )


def _b64_json(value):
    encoded = json.dumps(value, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(encoded).decode().rstrip("=")


@pytest.fixture
def make_client(monkeypatch):
    def _make(jwks=JWKS):
        client = object.__new__(OIDCClient)
        client.settings = SimpleNamespace(
            auth=SimpleNamespace(oidc=SimpleNamespace(issuer=ISSUER, client_id=CLIENT_ID))
        )

        async def fake_get_jwks():
            return jwks

        monkeypatch.setattr(client, "get_jwks", fake_get_jwks)
        return client

    return _make


async def test_valid_signed_token_returns_claims(make_client):
    client = make_client()
    result = await client.validate_id_token(_sign(_claims()))
    assert result["sub"] == "user-1"
    assert result["iss"] == ISSUER


async def test_tampered_signature_raises_jose_error(make_client):
    client = make_client()
    token = _sign(_claims())
    header, payload, signature = token.split(".")
    flipped = ("A" if signature[0] != "A" else "B") + signature[1:]
    tampered = f"{header}.{payload}.{flipped}"
    with pytest.raises(JoseError):
        await client.validate_id_token(tampered)


async def test_unknown_kid_raises_jose_error(make_client):
    client = make_client()
    token = _sign(_claims(), kid="unknown-key")
    with pytest.raises(JoseError):
        await client.validate_id_token(token)


async def test_expired_token_raises_value_error(make_client):
    client = make_client()
    now = int(time.time())
    token = _sign(_claims(exp=now - 10))
    with pytest.raises(ValueError, match="expired"):
        await client.validate_id_token(token)


async def test_missing_exp_raises_value_error(make_client):
    client = make_client()
    claims = _claims()
    del claims["exp"]
    token = _sign(claims)
    with pytest.raises(ValueError, match="exp"):
        await client.validate_id_token(token)


async def test_future_nbf_raises_value_error(make_client):
    client = make_client()
    now = int(time.time())
    token = _sign(_claims(nbf=now + 3600))
    with pytest.raises(ValueError, match="not yet valid"):
        await client.validate_id_token(token)


async def test_empty_jwks_raises_value_error(make_client):
    client = make_client({"keys": []})
    with pytest.raises(ValueError, match="no keys"):
        await client.validate_id_token(_sign(_claims()))


async def test_jwks_with_unknown_kty_skipped(make_client):
    jwks = {"keys": [{"kty": "unknown-kty", "kid": "bogus"}, *JWKS["keys"]]}
    client = make_client(jwks)
    result = await client.validate_id_token(_sign(_claims()))
    assert result["sub"] == "user-1"


async def test_jwks_with_only_unknown_kty_raises_value_error(make_client):
    client = make_client({"keys": [{"kty": "unknown-kty", "kid": "bogus"}]})
    with pytest.raises(ValueError, match="no keys"):
        await client.validate_id_token(_sign(_claims()))


@pytest.mark.parametrize("alg", ["RS256", "RS384", "PS256"])
async def test_rsa_signed_token_returns_claims(make_client, alg):
    client = make_client(RSA_JWKS)
    result = await client.validate_id_token(_sign_rsa(_claims(), alg))
    assert result["sub"] == "user-1"
    assert result["iss"] == ISSUER


async def test_alg_none_token_raises_jose_error(make_client):
    client = make_client(RSA_JWKS)
    header = _b64_json({"alg": "none", "kid": "rsa-test", "typ": "JWT"})
    payload = _b64_json(_claims())
    token = f"{header}.{payload}."
    with pytest.raises(JoseError):
        await client.validate_id_token(token)


async def test_hs256_against_rsa_jwks_raises_jose_error(make_client):
    # Key-confusion attempt: HS256/oct token naming the RSA kid.
    client = make_client(RSA_JWKS)
    token = _sign(_claims(), kid="rsa-test")
    with pytest.raises(JoseError):
        await client.validate_id_token(token)
