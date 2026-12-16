from __future__ import annotations

import pytest
from fastapi import HTTPException

from src.api import auth


def test_current_user_id_defaults_to_local_user_in_dev_mode(monkeypatch) -> None:
    monkeypatch.delenv("INTERNLENS_AUTH_MODE", raising=False)

    assert auth.current_user_id(authorization=None, x_internlens_user_id=None) == "local_user"
    assert auth.current_user_id(authorization=None, x_internlens_user_id=" user-a ") == "user-a"


def test_current_user_id_requires_bearer_token_in_cognito_mode(monkeypatch) -> None:
    monkeypatch.setenv("INTERNLENS_AUTH_MODE", "cognito")

    try:
        auth.current_user_id(authorization=None, x_internlens_user_id=None)
    except HTTPException as exc:
        assert exc.status_code == 401
        assert "Missing bearer" in exc.detail
    else:
        raise AssertionError("Expected missing Cognito token to be rejected.")


@pytest.mark.parametrize("mode", ["cogntio", " "])
def test_unknown_auth_mode_does_not_enable_development_headers(monkeypatch, mode: str) -> None:
    monkeypatch.setenv("INTERNLENS_AUTH_MODE", mode)
    with pytest.raises(HTTPException) as error:
        auth.current_user_id(authorization=None, x_internlens_user_id="user-a")
    assert error.value.status_code == 500
    assert "authentication mode" in error.value.detail


def test_cognito_verifier_returns_token_subject(monkeypatch) -> None:
    settings = auth.AuthSettings(
        mode="cognito",
        cognito_region="us-east-2",
        cognito_user_pool_id="us-east-2_example",
        cognito_app_client_id="client_123",
    )

    class FakeJwksClient:
        def get_signing_key_from_jwt(self, token):
            class SigningKey:
                key = "test-key"

            assert token == "token-value"
            return SigningKey()

    monkeypatch.setattr(auth, "PyJWKClient", lambda url: FakeJwksClient())
    monkeypatch.setattr(
        auth.jwt,
        "decode",
        lambda token, key, algorithms, issuer, options: {
            "sub": "cognito-sub-123",
            "token_use": "access",
            "client_id": "client_123",
        },
    )

    verifier = auth.CognitoTokenVerifier()

    assert verifier.verify("token-value", settings) == "cognito-sub-123"


def test_dev_mode_does_not_map_signed_in_users_to_a_shared_account(monkeypatch) -> None:
    monkeypatch.setenv("INTERNLENS_AUTH_MODE", "dev")
    with pytest.raises(HTTPException) as error:
        auth.current_user_id(authorization="Bearer token", x_internlens_user_id=None)
    assert error.value.status_code == 409


def test_cognito_requires_an_explicit_app_client() -> None:
    settings = auth.AuthSettings("cognito", "us-east-2", "us-east-2_example", "")
    with pytest.raises(HTTPException) as error:
        auth.CognitoTokenVerifier().verify("token", settings)
    assert error.value.status_code == 500
