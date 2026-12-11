"""Limitador de intentos (ventana deslizante en memoria, por proceso).

Es una defensa básica contra fuerza bruta. En despliegues con varias réplicas el límite
es por réplica: complemente con rate limiting en el API gateway / reverse proxy o Redis.
"""

from __future__ import annotations

import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status


class RateLimiter:
    def __init__(self, max_attempts: int, window_seconds: int) -> None:
        self.max_attempts = max_attempts
        self.window = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    @property
    def enabled(self) -> bool:
        return self.max_attempts > 0

    def hit(self, key: str) -> int | None:
        """Registra un intento. Devuelve ``None`` si se permite o los segundos a esperar."""
        if not self.enabled:
            return None
        now = time.monotonic()
        bucket = self._hits[key]
        while bucket and now - bucket[0] >= self.window:
            bucket.popleft()
        if len(bucket) >= self.max_attempts:
            return max(1, int(self.window - (now - bucket[0])) + 1)
        bucket.append(now)
        if len(self._hits) > 10_000:  # evita crecimiento sin límite
            self._prune(now)
        return None

    def _prune(self, now: float) -> None:
        for key in [
            k for k, b in self._hits.items() if not b or now - b[-1] >= self.window
        ]:
            del self._hits[key]


def _too_many(retry_after: int) -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        detail="TOO_MANY_REQUESTS",
        headers={"Retry-After": str(retry_after)},
    )


async def auth_rate_limit(request: Request) -> None:
    """Dependencia para los routers de autenticación (excepto logout)."""
    limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    route = request.scope.get("route")
    route_name: str = getattr(route, "name", "") or ""
    if limiter is None or not limiter.enabled or route_name.endswith(".logout"):
        return

    client_ip = request.client.host if request.client else "unknown"
    retry = limiter.hit(f"ip:{route_name}:{client_ip}")
    if retry is not None:
        raise _too_many(retry)

    if route_name.endswith(".login"):
        # Además por cuenta, para frenar fuerza bruta distribuida contra un mismo usuario.
        form = await request.form()
        username = str(form.get("username", "")).strip().lower()
        if username:
            retry = limiter.hit(f"login-user:{username}")
            if retry is not None:
                raise _too_many(retry)


def enforce_step_up_limit(request: Request, user_id: object) -> None:
    """Frena la adivinación de contraseña en acciones que piden re-autenticación."""
    limiter: RateLimiter | None = getattr(request.app.state, "rate_limiter", None)
    if limiter is None or not limiter.enabled:
        return
    retry = limiter.hit(f"step-up:{user_id}")
    if retry is not None:
        raise _too_many(retry)
