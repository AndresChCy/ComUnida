"""Configuración: variables de entorno, arranque seguro y TLS."""

import dataclasses

import pytest

from app import composition
from app.grpc_server.server import build_credentials
from app.modules.notifications.service import PurchaseOrderEmailNotifier
from app.shared.config import get_settings
from app.shared.security import Permission
from tests.conftest import make_token


@pytest.fixture()
def settings():
    return get_settings()


@pytest.fixture(autouse=True)
def _fresh_caches():
    composition.get_token_verifier.cache_clear()
    composition.get_notifier.cache_clear()
    yield
    composition.get_token_verifier.cache_clear()
    composition.get_notifier.cache_clear()
    get_settings.cache_clear()


def _use(monkeypatch, settings):
    monkeypatch.setattr(composition, "get_settings", lambda: settings)


def test_the_service_refuses_to_run_without_a_jwt_key(monkeypatch, settings):
    _use(monkeypatch, dataclasses.replace(settings, jwt_verification_key=None))

    with pytest.raises(RuntimeError, match="JWT_VERIFICATION_KEY"):
        composition.get_token_verifier()


def test_a_too_short_hmac_secret_is_rejected_at_startup(monkeypatch, settings):
    _use(monkeypatch, dataclasses.replace(settings, jwt_verification_key="corta"))

    with pytest.raises(ValueError):
        composition.get_token_verifier()


def test_the_verifier_is_built_from_the_settings(settings):
    verifier = composition.get_token_verifier()

    assert verifier.verify(make_token(Permission.CATALOG_READ)).has(Permission.CATALOG_READ)
    assert composition.get_token_verifier() is verifier               # una sola instancia compartida


def test_the_notifier_is_built_from_the_smtp_settings(monkeypatch, settings):
    _use(monkeypatch, dataclasses.replace(settings, smtp_host="mailpit", smtp_port=1025, mail_from="x@y.cl"))

    notifier = composition.get_notifier()

    assert isinstance(notifier, PurchaseOrderEmailNotifier)
    assert (notifier._sender._host, notifier._sender._port) == ("mailpit", 1025)
    assert composition.get_notifier() is notifier


def test_environment_variables_are_read(monkeypatch):
    monkeypatch.setenv("GRPC_PORT", "6000")
    monkeypatch.setenv("GRPC_ENABLED", "false")
    monkeypatch.setenv("SMTP_STARTTLS", "yes")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_ISSUER", "   ")                      # vacío = no configurado
    monkeypatch.delenv("GRPC_TLS_CERT_FILE", raising=False)
    get_settings.cache_clear()

    settings = get_settings()

    assert settings.grpc_port == 6000
    assert settings.grpc_enabled is False
    assert settings.smtp_starttls is True
    assert settings.is_production is True
    assert settings.jwt_issuer is None
    assert settings.grpc_tls_cert_file is None


def test_defaults_are_safe(monkeypatch):
    for name in ("GRPC_PORT", "GRPC_ENABLED", "SMTP_STARTTLS", "SMTP_USE_SSL", "APP_ENV", "SMTP_PORT"):
        monkeypatch.delenv(name, raising=False)
    get_settings.cache_clear()

    settings = get_settings()

    assert (settings.grpc_port, settings.grpc_enabled, settings.smtp_port) == (50051, True, 1025)
    assert settings.smtp_starttls is False and settings.is_production is False


# ------------------------------------------------------------------- TLS gRPC

def test_without_tls_files_the_server_is_plain(settings):
    assert build_credentials(dataclasses.replace(
        settings, grpc_tls_cert_file=None, grpc_tls_key_file=None, grpc_tls_client_ca_file=None)) is None


@pytest.mark.parametrize("cert,key", [("server.crt", None), (None, "server.key")])
def test_half_configured_tls_fails_loudly(settings, cert, key):
    broken = dataclasses.replace(settings, grpc_tls_cert_file=cert, grpc_tls_key_file=key)

    with pytest.raises(RuntimeError, match="must be set together"):
        build_credentials(broken)
