"""ID-token claim checks + login response must not leak the PKCE verifier."""

import pytest

from rommie.auth.oidc import _check_id_token_claims
from rommie.schemas.auth import LoginResponse

ISSUER = "https://idp.example.com"
CLIENT_ID = "rommie"
NOW = 1_700_000_000


def _claims(**overrides):
    base = {
        "iss": ISSUER,
        "aud": CLIENT_ID,
        "exp": NOW + 3600,
        "nonce": "n-123",
        "sub": "user-1",
    }
    base.update(overrides)
    return base


def test_valid_claims_pass():
    _check_id_token_claims(
        _claims(), issuer=ISSUER, client_id=CLIENT_ID, expected_nonce="n-123", now=NOW
    )


def test_audience_list_containing_client_passes():
    _check_id_token_claims(
        _claims(aud=["other-app", CLIENT_ID]),
        issuer=ISSUER,
        client_id=CLIENT_ID,
        expected_nonce="n-123",
        now=NOW,
    )


@pytest.mark.parametrize(
    "claims,match",
    [
        ({"iss": "https://evil.example.com"}, "issuer"),
        ({"aud": "someone-else"}, "audience"),
        ({"exp": NOW - 1}, "expired"),
        ({"nonce": "wrong"}, "nonce"),
    ],
)
def test_invalid_claims_rejected(claims, match):
    with pytest.raises(ValueError, match=match):
        _check_id_token_claims(
            _claims(**claims),
            issuer=ISSUER,
            client_id=CLIENT_ID,
            expected_nonce="n-123",
            now=NOW,
        )


def test_missing_nonce_rejected_when_expected():
    claims = _claims()
    del claims["nonce"]
    with pytest.raises(ValueError, match="nonce"):
        _check_id_token_claims(
            claims, issuer=ISSUER, client_id=CLIENT_ID, expected_nonce="n-123", now=NOW
        )


def test_missing_exp_rejected():
    claims = _claims()
    del claims["exp"]
    with pytest.raises(ValueError, match="exp"):
        _check_id_token_claims(claims, issuer=ISSUER, client_id=CLIENT_ID, now=NOW)


@pytest.mark.parametrize("bad_exp", ["not-a-number", ["not", "int"], True])
def test_non_int_exp_rejected(bad_exp):
    with pytest.raises(ValueError, match="exp"):
        _check_id_token_claims(_claims(exp=bad_exp), issuer=ISSUER, client_id=CLIENT_ID, now=NOW)


def test_future_nbf_rejected():
    with pytest.raises(ValueError, match="not yet valid"):
        _check_id_token_claims(_claims(nbf=NOW + 3600), issuer=ISSUER, client_id=CLIENT_ID, now=NOW)


def test_past_nbf_passes():
    _check_id_token_claims(_claims(nbf=NOW - 3600), issuer=ISSUER, client_id=CLIENT_ID, now=NOW)


def test_numeric_string_exp_rejected():
    with pytest.raises(ValueError, match="exp"):
        _check_id_token_claims(
            _claims(exp=str(NOW + 3600)), issuer=ISSUER, client_id=CLIENT_ID, now=NOW
        )


def test_float_exp_in_future_passes():
    _check_id_token_claims(_claims(exp=NOW + 3600.5), issuer=ISSUER, client_id=CLIENT_ID, now=NOW)


def test_null_nbf_rejected():
    with pytest.raises(ValueError, match="nbf"):
        _check_id_token_claims(_claims(nbf=None), issuer=ISSUER, client_id=CLIENT_ID, now=NOW)


def test_future_iat_rejected():
    with pytest.raises(ValueError, match="iat"):
        _check_id_token_claims(_claims(iat=NOW + 3600), issuer=ISSUER, client_id=CLIENT_ID, now=NOW)


def test_garbage_iat_rejected():
    with pytest.raises(ValueError, match="iat"):
        _check_id_token_claims(_claims(iat="soon"), issuer=ISSUER, client_id=CLIENT_ID, now=NOW)


def test_past_iat_passes():
    _check_id_token_claims(_claims(iat=NOW - 3600), issuer=ISSUER, client_id=CLIENT_ID, now=NOW)


def test_nonce_ignored_when_not_expected():
    # Legacy sessions stored before nonce support: no nonce in token is OK.
    claims = _claims()
    del claims["nonce"]
    _check_id_token_claims(claims, issuer=ISSUER, client_id=CLIENT_ID, now=NOW)


def test_login_response_has_no_code_verifier():
    assert "code_verifier" not in LoginResponse.model_fields
