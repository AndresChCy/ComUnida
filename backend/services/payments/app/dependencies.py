"""Punto central de composición de dependencias del servicio de pagos."""

from fastapi import Depends
from sqlalchemy.orm import Session

from app.orders_client import HttpOrdersClient, OrdersClient
from app.repositories.payment_repository import PaymentRepository
from app.services.payment_service import PaymentService
from app.shared.config import get_settings
from app.shared.database import get_db
from app.transbank import HttpTransbankClient, TransbankClient


def get_orders_client() -> OrdersClient:
    settings = get_settings()

    return HttpOrdersClient(
        settings.orders_service_url,
        settings.internal_token(),
        timeout=settings.orders_service_timeout,
    )


def get_transbank_client() -> TransbankClient:
    settings = get_settings()

    return HttpTransbankClient(
        settings.transbank_base_url,
        settings.transbank_commerce_code,
        settings.transbank_api_secret,
    )


def get_payment_repository(db: Session = Depends(get_db)) -> PaymentRepository:
    return PaymentRepository(db)


def get_payment_service(
    repository: PaymentRepository = Depends(get_payment_repository),
    orders: OrdersClient = Depends(get_orders_client),
    transbank: TransbankClient = Depends(get_transbank_client),
) -> PaymentService:
    settings = get_settings()

    return PaymentService(
        repository,
        orders,
        transbank,
        return_url=f"{settings.public_api_url}/api/v1/payments/return",
        frontend_url=settings.frontend_url,
        commerce_code=settings.transbank_commerce_code,
    )
