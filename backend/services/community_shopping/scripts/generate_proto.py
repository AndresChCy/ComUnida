"""Genera el código Python de gRPC desde app/proto/suppliers.proto.

Multiplataforma (Windows, macOS, Linux). Crea, junto al .proto:

    app/proto/suppliers_pb2.py        mensajes
    app/proto/suppliers_pb2_grpc.py   stubs y servicers
    app/proto/suppliers_pb2.pyi       tipos (autocompletado)

Equivale a ejecutar desde la raíz del servicio:

    python -m grpc_tools.protoc -I. --python_out=. --grpc_python_out=. \
        --pyi_out=. app/proto/suppliers.proto

`-I.` con la ruta `app/proto/suppliers.proto` hace que los imports generados
sean `from app.proto import suppliers_pb2`, correctos para este paquete.

No se versiona el código generado: depende de la versión de protobuf instalada.
"""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROTO = "app/proto/suppliers.proto"


def main() -> int:
    command = [
        sys.executable, "-m", "grpc_tools.protoc",
        "-I.",
        "--python_out=.",
        "--grpc_python_out=.",
        "--pyi_out=.",
        PROTO,
    ]

    result = subprocess.run(command, cwd=ROOT)

    if result.returncode == 0:
        print(f"Código generado desde {PROTO}")

    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
