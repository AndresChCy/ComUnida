import pytest

from app.core.rut import compute_check_digit, normalize_rut


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12.345.678-5", "12345678-5"),
        ("12345678-5", "12345678-5"),
        ("123456785", "12345678-5"),
        ("  11.111.111-1 ", "11111111-1"),
        ("76.086.428-5", "76086428-5"),
        ("012345678-5", "12345678-5"),
    ],
)
def test_normaliza_rut_valido(raw: str, expected: str) -> None:
    assert normalize_rut(raw) == expected


def _reference_dv(body: str) -> str:
    """Formulación independiente del módulo 11 (pesos 2..7 cíclicos, resto negativo)."""
    weights = [2, 3, 4, 5, 6, 7]
    total = sum(int(d) * weights[i % 6] for i, d in enumerate(reversed(body)))
    value = (-total) % 11
    return "K" if value == 10 else str(value)


def test_digito_verificador_cero_con_rut_real_del_sii() -> None:
    assert normalize_rut("60.805.000-0") == "60805000-0"


def test_digito_verificador_k() -> None:
    body = next(
        str(n) for n in range(10_000_000, 10_000_100) if _reference_dv(str(n)) == "K"
    )
    assert compute_check_digit(body) == "K"
    assert normalize_rut(f"{body}-k") == f"{body}-K"


def test_coincide_con_implementacion_de_referencia() -> None:
    for n in range(1_000_000, 1_000_500):
        assert compute_check_digit(str(n)) == _reference_dv(str(n))


@pytest.mark.parametrize(
    "raw",
    [
        "12.345.678-9",
        "11111111-K",
        "abc",
        "",
        "1-9",
        "123456789012-3",
        "12.345.678",
        "12-345-678-5-5",
    ],
)
def test_rechaza_rut_invalido(raw: str) -> None:
    with pytest.raises(ValueError):
        normalize_rut(raw)
