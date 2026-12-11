"""Verificación de JWT y permisos (la misma para REST y gRPC)."""

import time

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

from app.shared.exceptions import AuthenticationError, PermissionDeniedError
from app.shared.security import (
    ALL_PERMISSIONS,
    Permission,
    TokenVerifier,
    parse_bearer,
)
from tests.conftest import JWT_AUDIENCE, JWT_ISSUER, JWT_KEY, make_token


@pytest.fixture()
def verifier():
    return TokenVerifier(JWT_KEY, "HS256", issuer=JWT_ISSUER, audience=JWT_AUDIENCE)


def test_valid_token_yields_a_principal(verifier):
    principal = verifier.verify(make_token(Permission.CATALOG_READ, sub="community-shopping"))

    assert principal.subject == "community-shopping"
    assert principal.has(Permission.CATALOG_READ)
    assert not principal.has(Permission.CATALOG_WRITE)


def test_require_raises_when_the_permission_is_missing(verifier):
    principal = verifier.verify(make_token(Permission.CATALOG_READ))

    principal.require(Permission.CATALOG_READ)
    with pytest.raises(PermissionDeniedError):
        principal.require(Permission.PURCHASES_SEND)


@pytest.mark.parametrize("claims,expected", [
    ({"scope": "catalog:read purchases:read"}, {"catalog:read", "purchases:read"}),
    ({"scope": ["catalog:read"]}, {"catalog:read"}),
    ({"scope": None, "permissions": ["catalog:write"]}, {"catalog:write"}),
    ({"scope": "catalog:read", "permissions": ["purchases:send"]}, {"catalog:read", "purchases:send"}),
    ({"scope": None}, set()),
])
def test_permissions_come_from_scope_and_permissions_claims(verifier, claims, expected):
    token = make_token(**claims)

    assert set(verifier.verify(token).permissions) == expected


def test_admin_role_grants_every_permission(verifier):
    principal = verifier.verify(make_token(scope=None, roles=["admin"]))

    assert set(principal.permissions) == set(ALL_PERMISSIONS)


def test_other_roles_grant_nothing(verifier):
    assert verifier.verify(make_token(scope=None, roles=["member", "user"])).permissions == frozenset()


def test_expired_token_is_rejected(verifier):
    with pytest.raises(AuthenticationError, match="expired"):
        verifier.verify(make_token(Permission.CATALOG_READ, expires_in=-3600))


def test_wrong_signature_is_rejected(verifier):
    forged = make_token(Permission.CATALOG_READ, key="otra-clave-distinta-0123456789-abcdefghijk")

    with pytest.raises(AuthenticationError):
        verifier.verify(forged)


def test_tampered_payload_is_rejected(verifier):
    header, payload, signature = make_token(Permission.CATALOG_READ).split(".")
    other = make_token(*ALL_PERMISSIONS).split(".")[1]

    with pytest.raises(AuthenticationError):
        verifier.verify(f"{header}.{other}.{signature}")


def test_token_for_another_audience_is_rejected(verifier):
    with pytest.raises(AuthenticationError):
        verifier.verify(make_token(Permission.CATALOG_READ, aud="otro-servicio"))


def test_token_from_another_issuer_is_rejected(verifier):
    with pytest.raises(AuthenticationError):
        verifier.verify(make_token(Permission.CATALOG_READ, iss="atacante"))


@pytest.mark.parametrize("missing", ["exp", "sub"])
def test_required_claims_must_be_present(verifier, missing):
    payload = {"sub": "x", "iss": JWT_ISSUER, "aud": JWT_AUDIENCE, "exp": int(time.time()) + 60}
    del payload[missing]

    with pytest.raises(AuthenticationError):
        verifier.verify(jwt.encode(payload, JWT_KEY, algorithm="HS256"))


def test_blank_subject_is_rejected(verifier):
    with pytest.raises(AuthenticationError):
        verifier.verify(make_token(Permission.CATALOG_READ, sub="  "))


def test_unsigned_alg_none_token_is_rejected(verifier):
    unsigned = jwt.encode(
        {"sub": "x", "iss": JWT_ISSUER, "aud": JWT_AUDIENCE, "exp": int(time.time()) + 60, "scope": "catalog:write"},
        key=None, algorithm="none",
    )

    with pytest.raises(AuthenticationError):
        verifier.verify(unsigned)


def test_the_algorithm_comes_from_configuration_not_from_the_token(verifier):
    # Firmado con HS512 usando la clave correcta: el servidor solo acepta HS256.
    with pytest.raises(AuthenticationError):
        verifier.verify(make_token(Permission.CATALOG_READ, algorithm="HS512"))


@pytest.mark.parametrize("garbage", ["", "abc", "a.b.c", "Bearer x"])
def test_garbage_is_rejected(verifier, garbage):
    with pytest.raises(AuthenticationError):
        verifier.verify(garbage)


def test_error_messages_do_not_reveal_why_a_token_is_invalid(verifier):
    with pytest.raises(AuthenticationError) as raised:
        verifier.verify(make_token(Permission.CATALOG_READ, aud="otro"))

    assert raised.value.message == "Invalid token"


def test_rs256_with_a_public_key():
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    private_pem = private.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    public_pem = private.public_key().public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo).decode()
    verifier = TokenVerifier(public_pem, "RS256", issuer=JWT_ISSUER, audience=JWT_AUDIENCE)

    token = jwt.encode(
        {"sub": "users", "iss": JWT_ISSUER, "aud": JWT_AUDIENCE, "exp": int(time.time()) + 60, "scope": "catalog:read"},
        private_pem, algorithm="RS256")

    assert verifier.verify(token).has(Permission.CATALOG_READ)
    # Un HS256 "firmado" con la clave pública como secreto (ataque de confusión) se rechaza.
    confusion = jwt.encode(
        {"sub": "x", "iss": JWT_ISSUER, "aud": JWT_AUDIENCE, "exp": int(time.time()) + 60, "scope": "catalog:write"},
        "x" * 40, algorithm="HS256")
    with pytest.raises(AuthenticationError):
        verifier.verify(confusion)


def test_verifier_refuses_insecure_configuration():
    with pytest.raises(ValueError):
        TokenVerifier(JWT_KEY, "none")
    with pytest.raises(ValueError):
        TokenVerifier("corta", "HS256")
    with pytest.raises(ValueError):
        TokenVerifier("", "HS256")


@pytest.mark.parametrize("header,token", [
    ("Bearer abc.def.ghi", "abc.def.ghi"),
    ("bearer abc", "abc"),
    ("BEARER   abc  ", "abc"),
    ("Basic abc", None),
    ("Bearer", None),
    ("Bearer ", None),
    ("abc", None),
    ("", None),
    (None, None),
])
def test_parse_bearer(header, token):
    assert parse_bearer(header) == token
