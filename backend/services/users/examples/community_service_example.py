"""Ejemplo: Community Service validando JWT de Users Service SOLO con la clave pública.

Setup en el otro microservicio:
  1. Copie ``app/core/security.py`` de Users Service como ``security.py`` (sin otras dependencias).
  2. Distribuya ``jwt_public.pem`` (NO es secreto) y defina:
       USERS_JWT_PUBLIC_KEY_PATH=/run/secrets/users_jwt_public.pem
  3. ``pip install fastapi pyjwt cryptography``

La clave privada NUNCA debe existir en este servicio.
"""

import os
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException, status

from security import JWTValidator, TokenClaims, build_bearer_dependency

validator = JWTValidator(
    Path(os.environ["USERS_JWT_PUBLIC_KEY_PATH"]).read_text(),
    issuer="users-service",
    audience="community-service",  # cada servicio valida SU audiencia
)
current_claims = build_bearer_dependency(validator)

app = FastAPI(title="Community Service (ejemplo)")


@app.get("/communities/mine")
async def my_communities(claims: TokenClaims = Depends(current_claims)) -> dict:
    # `claims.user_id` es el UUID del usuario: úselo como clave foránea LÓGICA (sin FK a la BD de Users).
    return {"user_id": str(claims.user_id), "communities": []}


async def require_community_admin(
    community_id: uuid.UUID, claims: TokenClaims = Depends(current_claims)
) -> TokenClaims:
    """La autorización de negocio es de Community Service: consulta SU propia base de datos."""
    is_admin = False  # p. ej. await repo.is_admin(community_id, claims.user_id)
    if not is_admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Not a community administrator")
    return claims


@app.delete("/communities/{community_id}")
async def delete_community(community_id: uuid.UUID, _: TokenClaims = Depends(require_community_admin)):
    return {"deleted": str(community_id)}
