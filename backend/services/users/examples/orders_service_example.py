"""Ejemplo: Orders Service. Misma validación, otra audiencia (``orders-service``)."""

import os
from pathlib import Path

from fastapi import Depends, FastAPI

from security import JWTValidator, TokenClaims, build_bearer_dependency

validator = JWTValidator(
    Path(os.environ["USERS_JWT_PUBLIC_KEY_PATH"]).read_text(),
    issuer="users-service",
    audience="orders-service",
)
current_claims = build_bearer_dependency(validator)

app = FastAPI(title="Orders Service (ejemplo)")


@app.post("/orders")
async def create_order(claims: TokenClaims = Depends(current_claims)) -> dict:
    return {"order_for_user": str(claims.user_id), "status": "created"}
