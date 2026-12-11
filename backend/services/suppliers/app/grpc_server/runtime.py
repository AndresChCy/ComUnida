"""Ejecuta la lógica de negocio (síncrona) desde los handlers asíncronos de gRPC.

Los servicios de aplicación y SQLAlchemy son síncronos, igual que en REST (donde
FastAPI ejecuta las rutas en un pool de hilos). Un handler `grpc.aio` corre en el
bucle de eventos: llamar directamente a la base de datos lo bloquearía. Por eso
cada operación se ejecuta en un hilo con su propia sesión, usando EXACTAMENTE los
mismos servicios que REST (`app.composition.build_services`).

La conversión a mensajes protobuf ocurre dentro de la operación, con la sesión
aún abierta: así no hay cargas perezosas sobre objetos desconectados.
"""

import asyncio
from collections.abc import Callable
from typing import TypeVar

from sqlalchemy.orm import Session

from app.composition import Services, build_services
from app.modules.notifications.public import PurchaseOrderNotifier

T = TypeVar("T")


class ServiceProvider:
    def __init__(
        self,
        session_factory: Callable[[], Session],
        notifier_factory: Callable[[], PurchaseOrderNotifier],
    ) -> None:
        self._session_factory = session_factory
        self._notifier_factory = notifier_factory

    async def run(self, operation: Callable[[Services], T]) -> T:
        """Ejecuta `operation(services)` en un hilo y devuelve su resultado."""
        return await asyncio.to_thread(self._execute, operation)

    def _execute(self, operation: Callable[[Services], T]) -> T:
        with self._session_factory() as db:
            return operation(build_services(db, self._notifier_factory()))
