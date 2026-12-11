"""Instancia de FastAPIUsers y dependencias de usuario autenticado."""

from __future__ import annotations

import uuid

from fastapi_users import FastAPIUsers

from app.auth.backend import auth_backend
from app.auth.manager import get_user_manager
from app.models.user import User

fastapi_users = FastAPIUsers[User, uuid.UUID](get_user_manager, [auth_backend])

# 401 si falta/expira el token o el usuario está inactivo.
current_active_user = fastapi_users.current_user(active=True)
# Además exige correo verificado (403).
current_verified_user = fastapi_users.current_user(active=True, verified=True)
# 403 si no es superusuario (administrador).
current_superuser = fastapi_users.current_user(active=True, superuser=True)
# Igual que current_active_user pero devuelve None (no 401) si no hay usuario válido.
optional_active_user = fastapi_users.current_user(active=True, optional=True)
