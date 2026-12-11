from __future__ import annotations

import uuid

from fastapi_users.authentication import AuthenticationBackend, BearerTransport

from app.auth.strategies import RS256JWTStrategy
from app.core.config import get_settings
from app.models.user import User

bearer_transport = BearerTransport(tokenUrl="api/v1/auth/login")


def get_jwt_strategy() -> RS256JWTStrategy:
    settings = get_settings()
    return RS256JWTStrategy(
        private_key=settings.private_key_pem,
        public_key=settings.public_key_pem,
        lifetime_seconds=settings.JWT_ACCESS_TOKEN_LIFETIME_SECONDS,
        issuer=settings.JWT_ISSUER,
        audiences=settings.JWT_AUDIENCES,
        service_audience=settings.JWT_SERVICE_AUDIENCE,
        key_id=settings.JWT_KEY_ID,
    )


auth_backend: AuthenticationBackend[User, uuid.UUID] = AuthenticationBackend(
    name="jwt",
    transport=bearer_transport,
    get_strategy=get_jwt_strategy,
)
