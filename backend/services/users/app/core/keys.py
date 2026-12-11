"""Utilidades para claves RSA (solo Users Service las usa; la clave privada nunca sale de aquí)."""

from __future__ import annotations

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa

MIN_RSA_KEY_BITS = 2048


class InvalidKeyError(ValueError):
    """Clave RSA inválida o inconsistente."""


def normalize_pem(value: str) -> str:
    """Permite pasar PEM en una sola línea por variable de entorno (``\\n`` literales)."""
    return value.replace("\\n", "\n").strip() + "\n"


def load_private_key(pem: str) -> rsa.RSAPrivateKey:
    try:
        key = serialization.load_pem_private_key(
            normalize_pem(pem).encode(), password=None
        )
    except (ValueError, TypeError) as exc:
        raise InvalidKeyError(
            "JWT_PRIVATE_KEY no es un PEM RSA válido (sin passphrase)"
        ) from exc
    if not isinstance(key, rsa.RSAPrivateKey):
        raise InvalidKeyError("La clave privada JWT debe ser RSA (requerido por RS256)")
    if key.key_size < MIN_RSA_KEY_BITS:
        raise InvalidKeyError(
            f"La clave RSA debe tener al menos {MIN_RSA_KEY_BITS} bits"
        )
    return key


def load_public_key(pem: str) -> rsa.RSAPublicKey:
    try:
        key = serialization.load_pem_public_key(normalize_pem(pem).encode())
    except (ValueError, TypeError) as exc:
        raise InvalidKeyError("JWT_PUBLIC_KEY no es un PEM público válido") from exc
    if not isinstance(key, rsa.RSAPublicKey):
        raise InvalidKeyError("La clave pública JWT debe ser RSA (requerido por RS256)")
    return key


def public_pem_from_key(key: rsa.RSAPublicKey) -> str:
    return key.public_bytes(
        serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo
    ).decode()


def derive_public_pem(private_pem: str) -> str:
    return public_pem_from_key(load_private_key(private_pem).public_key())


def keys_match(private_pem: str, public_pem: str) -> bool:
    return (
        derive_public_pem(private_pem).strip()
        == public_pem_from_key(load_public_key(public_pem)).strip()
    )


def generate_rsa_keypair(bits: int = 3072) -> tuple[str, str]:
    """Devuelve ``(private_pem, public_pem)``. Para generar claves de desarrollo/despliegue."""
    private = rsa.generate_private_key(public_exponent=65537, key_size=bits)
    private_pem = private.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    ).decode()
    return private_pem, public_pem_from_key(private.public_key())
