"""Interfaz pública del módulo Notifications.

Es lo único de Notifications que otros módulos (PurchaseRequests) pueden
importar: el contrato del notificador y los datos que recibe.
"""

from app.modules.notifications.contracts import (
    PurchaseOrderLine,
    PurchaseOrderMessage,
    PurchaseOrderNotifier,
)

__all__ = ["PurchaseOrderLine", "PurchaseOrderMessage", "PurchaseOrderNotifier"]
