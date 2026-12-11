#!/usr/bin/env python3
"""Mantiene idéntica la copia del validador JWT en cada microservicio consumidor.

La fuente canónica es `services/users/app/core/security.py` (la usa Users para validar sus
propios tokens). Cada consumidor guarda una copia SIN depender de Users:

    python shared/sync_security.py            # copia la canónica a los consumidores
    python shared/sync_security.py --check    # falla si alguna copia difiere (CI)
"""

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CANONICAL = ROOT / "services/users/app/core/security.py"
CONSUMERS = [
    ROOT / "services/community_shopping/app/shared/security.py",
    ROOT / "services/gateway/app/security.py",
    ROOT / "services/payments/app/shared/security.py",
]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    text = CANONICAL.read_text()
    drifted = [c for c in CONSUMERS if not c.exists() or c.read_text() != text]

    if args.check:
        for path in drifted:
            print(f"DESVIADA: {path.relative_to(ROOT)}", file=sys.stderr)
        return 1 if drifted else 0

    for path in drifted:
        shutil.copyfile(CANONICAL, path)
        print(f"actualizada: {path.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
