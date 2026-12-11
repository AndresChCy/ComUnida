from dataclasses import replace

import pytest


def test_startup_fails_without_required_settings(settings):
    for field in ("users_url", "community_url", "suppliers_url", "jwt_public_key"):
        with pytest.raises(RuntimeError):
            replace(settings, **{field: None}).validate_runtime()


def test_private_key_is_refused(settings):
    with pytest.raises(RuntimeError, match="NUNCA"):
        replace(settings, jwt_public_key="-----BEGIN PRIVATE KEY-----\nabc\n-----END PRIVATE KEY-----").validate_runtime()


def test_weak_hmac_key_and_wildcard_cors_in_production_are_refused(settings):
    with pytest.raises(RuntimeError):
        replace(settings, suppliers_jwt_key="short").validate_runtime()

    with pytest.raises(RuntimeError, match="CORS"):
        replace(settings, environment="production", cors_allowed_origins=("*",)).validate_runtime()

    replace(settings, environment="production", cors_allowed_origins=("https://app.example",)).validate_runtime()
