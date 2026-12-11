"""Constantes del cumplimiento de la Ley 21.719 (protección de datos personales, Chile).

Resumen de lo que implementa Users Service (consulte a su asesoría legal para su caso):
* Art. 7: derecho de supresión; NO procede si el tratamiento es necesario para ciertas
  finalidades (``RejectionGround``). Una solicitud de supresión no debe ejecutar un borrado
  automático e indiscriminado: requiere evaluación y decisión de una persona responsable.
* Art. 11: acusar recibo y pronunciarse dentro de 30 días corridos (prorrogable UNA vez por
  hasta 30 días más). Toda decisión desfavorable debe fundarse e informar al titular que puede
  reclamar ante la Agencia de Protección de Datos Personales en 30 días hábiles.
"""

from __future__ import annotations

from enum import StrEnum

# Roles globales (tabla ``roles``). Se siembran en la migración 0002.
PRIVACY_OFFICER_ROLE = (
    "data-protection-officer"  # puede gestionar y EJECUTAR supresiones
)
ERASURE_FEED_ROLE = (
    "erasure-feed-reader"  # solo lee el feed de supresiones (otros microservicios)
)

DEFAULT_RESPONSE_DAYS = 30
MAX_EXTENSION_DAYS = 30

AGENCY_COMPLAINT_NOTICE = (
    "Si no está conforme con esta decisión, puede reclamar ante la Agencia de Protección de "
    "Datos Personales dentro de 30 días hábiles."
)


class ErasureStatus(StrEnum):
    PENDING = "pending"
    COMPLETED = "completed"
    REJECTED = "rejected"


class ErasureChannel(StrEnum):
    SELF_SERVICE = "self_service"  # el propio titular, autenticado
    OFFICER = (
        "officer"  # registrada por el oficial (p. ej. recibida por correo/presencial)
    )


class RejectionGround(StrEnum):
    """Causales por las que no procede la supresión (art. 7 inc. 2) y otras de rechazo."""

    FREEDOM_OF_EXPRESSION_INFORMATION = "freedom_of_expression_information"
    LEGAL_OR_CONTRACTUAL_OBLIGATION = "legal_or_contractual_obligation"
    PUBLIC_FUNCTION_OR_INTEREST = "public_function_or_interest"
    PUBLIC_HEALTH = "public_health"
    HISTORICAL_STATISTICAL_SCIENTIFIC = "historical_statistical_scientific"
    LEGAL_CLAIMS = "legal_claims"  # formulación o defensa de reclamaciones
    NO_ERASURE_GROUND = (
        "no_erasure_ground"  # no concurre ninguna causal del art. 7 inc. 1
    )
    IDENTITY_NOT_VERIFIED = "identity_not_verified"
