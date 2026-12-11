"""Utilidades para fabricar JWT (válidos o maliciosos) en las pruebas."""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from typing import Any

import jwt

from tests.conftest import PRIVATE_PEM


def b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def claims(**overrides: Any) -> dict[str, Any]:
    now = int(time.time())
    base: dict[str, Any] = {
        "iss": "users-service",
        "sub": str(uuid.uuid4()),
        "aud": ["users-service", "community-service"],
        "iat": now,
        "exp": now + 1800,
        "jti": uuid.uuid4().hex,
    }
    base.update(overrides)
    return {k: v for k, v in base.items() if v is not None}


def sign(payload: dict[str, Any], key: str = PRIVATE_PEM, alg: str = "RS256") -> str:
    return jwt.encode(payload, key, algorithm=alg)


def forge_hs256_with_public_key(payload: dict[str, Any], public_pem: str) -> str:
    """Ataque clásico de confusión de algoritmo: HS256 usando la clave pública como secreto."""
    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    body = b64(json.dumps(payload).encode())
    signing_input = f"{header}.{body}".encode()
    signature = hmac.new(public_pem.encode(), signing_input, hashlib.sha256).digest()
    return f"{header}.{body}.{b64(signature)}"


def forge_alg_none(payload: dict[str, Any]) -> str:
    header = b64(json.dumps({"alg": "none", "typ": "JWT"}).encode())
    return f"{header}.{b64(json.dumps(payload).encode())}."
