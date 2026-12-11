"""Token de servicio con el que Community Shopping se presenta ante Suppliers."""

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.shared.service_auth import ServiceTokenProvider

KEY = "una-clave-de-prueba-de-al-menos-32-caracteres!!"
SCOPES = ("catalog:read", "purchases:write")


def _provider(**overrides):
    data = dict(key=KEY, subject="community_shopping", scopes=SCOPES, audience="suppliers", ttl_seconds=60)
    data.update(overrides)

    return ServiceTokenProvider(**data)


def test_token_carries_identity_scopes_audience_and_a_short_expiry():
    claims = jwt.decode(_provider().token(), KEY, algorithms=["HS256"], audience="suppliers")

    assert claims["sub"] == "community_shopping"
    assert claims["scope"] == "catalog:read purchases:write"
    assert claims["aud"] == "suppliers"
    assert claims["exp"] - claims["iat"] == 60                 # corta duración


def test_issuer_is_included_only_when_configured():
    assert "iss" not in jwt.decode(_provider().token(), KEY, algorithms=["HS256"], audience="suppliers")

    claims = jwt.decode(_provider(issuer="community_shopping").token(), KEY, algorithms=["HS256"], audience="suppliers")
    assert claims["iss"] == "community_shopping"


def test_a_token_signed_with_another_key_does_not_verify():
    token = _provider(key="otra-clave-distinta-0123456789-abcdefghijkl").token()

    with pytest.raises(jwt.InvalidSignatureError):
        jwt.decode(token, KEY, algorithms=["HS256"], audience="suppliers")


def test_rs256_is_supported_with_a_private_key():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    ).decode()
    public = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    )

    token = _provider(key=pem, algorithm="RS256").token()

    assert jwt.decode(token, public, algorithms=["RS256"], audience="suppliers")["sub"] == "community_shopping"


@pytest.mark.parametrize("overrides", [
    {"algorithm": "none"},
    {"algorithm": "HS1"},
    {"key": ""},
    {"ttl_seconds": 0},
    {"ttl_seconds": -5},
])
def test_insecure_configuration_is_refused(overrides):
    with pytest.raises(ValueError):
        _provider(**overrides)
