"""Cliente de Webpay Plus (Transbank), pago inmediato.

Usa solo la biblioteca estándar (sin SDK) contra la API REST de Transbank. Por
defecto apunta al entorno de integración (webpay3gint.transbank.cl) con las
credenciales públicas de prueba. El servicio depende del protocolo
`TransbankClient`, así que las pruebas lo sustituyen por uno en memoria.
"""

import json
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from typing import Protocol

_API_PATH = "/rswebpaytransaction/api/webpay/v1.2/transactions"


class TransbankError(Exception):
    """Transbank no respondió o rechazó la solicitud (no es un pago rechazado)."""


@dataclass(frozen=True)
class TransbankTransaction:
    """Transacción creada: el navegador debe enviar `token` a `url`."""

    token: str
    url: str


@dataclass(frozen=True)
class TransbankResult:
    """Resultado de confirmar (commit) una transacción."""

    status: str                      # "AUTHORIZED" cuando el pago fue aprobado
    response_code: int | None        # 0 = aprobado
    amount: int | None
    authorization_code: str | None
    raw: dict = field(default_factory=dict)

    @property
    def approved(self) -> bool:
        return self.status == "AUTHORIZED" and self.response_code == 0


class TransbankClient(Protocol):
    def create(
        self, buy_order: str, session_id: str, amount: int, return_url: str
    ) -> TransbankTransaction: ...

    def commit(self, token: str) -> TransbankResult: ...


class HttpTransbankClient:
    def __init__(
        self,
        base_url: str,
        commerce_code: str,
        api_secret: str,
        timeout: float = 20.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._commerce_code = commerce_code
        self._api_secret = api_secret
        self._timeout = timeout

    def create(
        self, buy_order: str, session_id: str, amount: int, return_url: str
    ) -> TransbankTransaction:
        data = self._request(
            "POST",
            _API_PATH,
            {
                "buy_order": buy_order,
                "session_id": session_id,
                "amount": amount,
                "return_url": return_url,
            },
        )

        try:
            return TransbankTransaction(token=data["token"], url=data["url"])
        except KeyError as exc:
            raise TransbankError("Unexpected response from Transbank") from exc

    def commit(self, token: str) -> TransbankResult:
        data = self._request("PUT", f"{_API_PATH}/{token}")

        return TransbankResult(
            status=str(data.get("status", "")),
            response_code=data.get("response_code"),
            amount=data.get("amount"),
            authorization_code=data.get("authorization_code"),
            raw=data,
        )

    def _request(self, method: str, path: str, body: dict | None = None) -> dict:
        request = urllib.request.Request(
            f"{self._base_url}{path}",
            data=json.dumps(body).encode("utf-8") if body is not None else None,
            method=method,
            headers={
                "Tbk-Api-Key-Id": self._commerce_code,
                "Tbk-Api-Key-Secret": self._api_secret,
                "Content-Type": "application/json",
            },
        )

        try:
            with urllib.request.urlopen(request, timeout=self._timeout) as response:
                return json.loads(response.read().decode("utf-8") or "{}")
        except urllib.error.HTTPError as exc:
            raise TransbankError(f"Transbank answered HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, ValueError) as exc:
            raise TransbankError("Could not reach Transbank") from exc
