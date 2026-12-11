"""Utilidades de administración.

    python -m app.cli generate-keys --out ./keys
    python -m app.cli create-superuser --email admin@example.com --rut 12.345.678-5 \
        --first-name Admin --last-name Root          # la contraseña se pide por prompt
"""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import stat
import sys
from pathlib import Path


def _generate_keys(out: Path, bits: int) -> int:
    from app.core.keys import generate_rsa_keypair

    out.mkdir(parents=True, exist_ok=True)
    private_path, public_path = out / "jwt_private.pem", out / "jwt_public.pem"
    for path in (private_path, public_path):
        if path.exists():
            print(f"{path} ya existe; no se sobrescribe.", file=sys.stderr)
            return 1
    private_pem, public_pem = generate_rsa_keypair(bits)
    # La privada se crea con permisos 0600 desde el inicio (sin ventana de lectura).
    fd = os.open(
        private_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, stat.S_IRUSR | stat.S_IWUSR
    )
    with os.fdopen(fd, "w") as handle:
        handle.write(private_pem)
    public_path.write_text(public_pem)
    print(f"Clave privada (SECRETA, solo Users Service): {private_path}")
    print(f"Clave pública (distribuible):                {public_path}")
    return 0


async def _create_superuser(args: argparse.Namespace) -> int:
    from fastapi_users import exceptions
    from fastapi_users_db_sqlalchemy import SQLAlchemyUserDatabase

    from app.auth.manager import UserManager
    from app.core.config import get_settings
    from app.core.exceptions import DomainError
    from app.db.database import dispose_engine, get_sessionmaker
    from app.models.user import User
    from app.schemas.user import UserCreate
    from app.services.notifier import LoggingNotifier

    password = os.environ.get("USERS_SERVICE_ADMIN_PASSWORD") or getpass.getpass(
        "Contraseña: "
    )
    settings = get_settings()
    try:
        async with get_sessionmaker()() as session:
            manager = UserManager(
                SQLAlchemyUserDatabase(session, User), LoggingNotifier(), settings
            )
            user = await manager.create(
                UserCreate(
                    email=args.email,
                    password=password,
                    rut=args.rut,
                    first_name=args.first_name,
                    last_name=args.last_name,
                    is_superuser=True,
                    is_verified=True,
                ),
                safe=False,
            )
            print(f"Superusuario creado: {user.id}")
        return 0
    except (
        exceptions.UserAlreadyExists,
        exceptions.InvalidPasswordException,
        DomainError,
    ) as exc:
        print(
            f"Error: {type(exc).__name__}: {getattr(exc, 'reason', '')}",
            file=sys.stderr,
        )
        return 1
    finally:
        await dispose_engine()


async def _grant_role(args: argparse.Namespace) -> int:
    """Asigna un rol global por correo (lo crea si no existe). Útil para el primer oficial."""
    from sqlalchemy import select

    from app.db.database import dispose_engine, get_sessionmaker
    from app.models.role import Role
    from app.models.user import User

    try:
        async with get_sessionmaker()() as session:
            user = (
                await session.execute(
                    select(User).where(User.email == args.email.strip().lower())
                )
            ).scalar_one_or_none()
            if user is None:
                print("Usuario no encontrado.", file=sys.stderr)
                return 1
            role = (
                await session.execute(select(Role).where(Role.name == args.role))
            ).scalar_one_or_none()
            if role is None:
                role = Role(name=args.role, description=None)
                session.add(role)
            if role not in user.roles:
                user.roles.append(role)
            await session.commit()
            print(f"Rol '{args.role}' asignado a {user.id}")
        return 0
    finally:
        await dispose_engine()


async def _service_client(args: argparse.Namespace) -> int:
    """Alta / rotación / baja de credenciales de máquina. El secreto se muestra UNA vez."""
    from app.db.database import dispose_engine, get_sessionmaker
    from app.services import service_client_service as svc

    try:
        async with get_sessionmaker()() as session:
            if args.command == "create-service-client":
                client, secret = await svc.create_client(session, args.name, args.scope)
            elif args.command == "rotate-service-secret":
                client, secret = await svc.rotate_secret(session, args.name)
            else:
                client = await svc.set_active(
                    session, args.name, args.command == "enable-service-client"
                )
                print(
                    f"Cliente '{client.name}' {'habilitado' if client.is_active else 'DESHABILITADO'}"
                )
                return 0
        print(f"client_id={client.name}\nclient_secret={secret}")
        print("Guarde el secreto ahora: no se puede volver a mostrar.", file=sys.stderr)
        return 0
    except svc.ServiceClientError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    finally:
        await dispose_engine()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="users-service")
    sub = parser.add_subparsers(dest="command", required=True)

    keys = sub.add_parser(
        "generate-keys", help="Genera un par de claves RSA para RS256"
    )
    keys.add_argument("--out", type=Path, default=Path("keys"))
    keys.add_argument("--bits", type=int, default=3072, choices=[2048, 3072, 4096])

    admin = sub.add_parser("create-superuser", help="Crea el primer administrador")
    admin.add_argument("--email", required=True)
    admin.add_argument("--rut", required=True)
    admin.add_argument("--first-name", required=True)
    admin.add_argument("--last-name", required=True)

    grant = sub.add_parser(
        "grant-role",
        help="Asigna un rol global (p. ej. data-protection-officer) a un usuario",
    )
    grant.add_argument("--email", required=True)
    grant.add_argument("--role", required=True)

    create_svc = sub.add_parser(
        "create-service-client", help="Crea credenciales para otro microservicio"
    )
    create_svc.add_argument("--name", required=True, help="p. ej. community-shopping")
    create_svc.add_argument(
        "--scope",
        action="append",
        required=True,
        help="users:read-status | erasure:read-feed (repetible)",
    )
    for name, text in (
        ("rotate-service-secret", "Genera un secreto nuevo (invalida el anterior)"),
        ("disable-service-client", "Deshabilita un cliente de inmediato"),
        ("enable-service-client", "Rehabilita un cliente"),
    ):
        sub.add_parser(name, help=text).add_argument("--name", required=True)

    args = parser.parse_args(argv)
    if args.command == "generate-keys":
        return _generate_keys(args.out, args.bits)
    if args.command in {
        "create-service-client",
        "rotate-service-secret",
        "disable-service-client",
        "enable-service-client",
    }:
        return asyncio.run(_service_client(args))
    if args.command == "grant-role":
        return asyncio.run(_grant_role(args))
    return asyncio.run(_create_superuser(args))


if __name__ == "__main__":
    raise SystemExit(main())
