"""Emite un JWT de DESARROLLO para probar la API REST y gRPC a mano.

Suppliers solo VALIDA tokens; en producción los emite el servicio de identidad.
Este script firma con el mismo secreto (JWT_VERIFICATION_KEY, algoritmos HS*).

Ejemplos:

    python scripts/make_token.py                                  # todos los permisos
    python scripts/make_token.py --scope "catalog:read"           # solo lectura
    python scripts/make_token.py --sub community-shopping \
        --scope "catalog:read purchases:read purchases:write purchases:send"
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import jwt  # noqa: E402

from app.shared.config import get_settings  # noqa: E402
from app.shared.security import ALL_PERMISSIONS  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--sub", default="dev-user", help="Sujeto del token (quién llama)")
    parser.add_argument("--scope", default=" ".join(sorted(ALL_PERMISSIONS)), help="Permisos separados por espacios")
    parser.add_argument("--minutes", type=int, default=60, help="Vigencia en minutos")
    args = parser.parse_args()

    settings = get_settings()

    if not settings.jwt_verification_key:
        print("Falta JWT_VERIFICATION_KEY (defínela en .env o en el entorno).", file=sys.stderr)
        return 1

    if not settings.jwt_algorithm.startswith("HS"):
        print(f"Este script solo firma con HS256/384/512 (configurado: {settings.jwt_algorithm}).", file=sys.stderr)
        return 1

    claims = {"sub": args.sub, "scope": args.scope, "exp": int(time.time()) + args.minutes * 60}

    if settings.jwt_issuer:
        claims["iss"] = settings.jwt_issuer

    if settings.jwt_audience:
        claims["aud"] = settings.jwt_audience

    print(jwt.encode(claims, settings.jwt_verification_key, algorithm=settings.jwt_algorithm))

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
