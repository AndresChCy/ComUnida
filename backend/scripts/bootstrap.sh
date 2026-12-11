#!/usr/bin/env bash
# Preparación inicial (una sola vez): claves JWT RS256, credenciales de máquina de Community y
# los secretos compartidos SUPPLIERS_JWT_KEY e INTERNAL_API_TOKEN (Community ↔ Payments).
#
#   ./scripts/bootstrap.sh
#
# Genera ./secrets/ (jwt_private.pem, jwt_public.pem, community_status_secret,
# community_privacy_secret). NO sobrescribe nada que ya exista.
#
# NOTA (desarrollo): los archivos se dejan legibles (0444) porque los contenedores corren con
# otro UID que el de su usuario. En producción use secretos del orquestador con el
# propietario correcto en lugar de archivos en disco.
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f .env ] || { echo "Falta .env: copie .env.example a .env y complételo." >&2; exit 1; }
command -v openssl >/dev/null || { echo "Se requiere openssl." >&2; exit 1; }
mkdir -p secrets

# Secreto compartido (HS256) entre Community, Suppliers y el gateway. Se escribe en .env si falta.
if ! grep -Eq '^SUPPLIERS_JWT_KEY=.{32,}' .env; then
  key=$(openssl rand -base64 48 | tr -d '\n=+/')
  grep -v '^SUPPLIERS_JWT_KEY=' .env > .env.tmp || true
  printf 'SUPPLIERS_JWT_KEY=%s\n' "$key" >> .env.tmp
  mv .env.tmp .env
  echo "SUPPLIERS_JWT_KEY generado en .env"
fi

# Secreto de la API interna entre Community y Payments (mismo valor en ambos). Se escribe en .env si falta.
if ! grep -Eq '^INTERNAL_API_TOKEN=.{32,}' .env; then
  token=$(openssl rand -base64 48 | tr -d '\n=+/')
  grep -v '^INTERNAL_API_TOKEN=' .env > .env.tmp || true
  printf 'INTERNAL_API_TOKEN=%s\n' "$token" >> .env.tmp
  mv .env.tmp .env
  echo "INTERNAL_API_TOKEN generado en .env"
fi

if [ ! -f secrets/jwt_private.pem ]; then
  umask 077
  openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:3072 -out secrets/jwt_private.pem
  openssl rsa -in secrets/jwt_private.pem -pubout -out secrets/jwt_public.pem 2>/dev/null
  echo "Claves RSA generadas en ./secrets"
fi
chmod 0444 secrets/jwt_private.pem secrets/jwt_public.pem   # ver NOTA

create_client() {  # $1 = nombre, $2 = scope, $3 = archivo de salida
  [ -f "secrets/$3" ] && { echo "secrets/$3 ya existe; se conserva."; return; }
  out=$(docker compose run --rm --no-deps -T users-service \
        python -m app.cli create-service-client --name "$1" --scope "$2")
  printf '%s' "$(echo "$out" | sed -n 's/^client_secret=//p')" > "secrets/$3"
  chmod 0444 "secrets/$3"
  echo "Cliente '$1' creado (scope $2)."
}

docker compose up -d users-db
docker compose run --rm users-migrate
create_client community-shopping users:read-status community_status_secret
create_client community-privacy  erasure:read-feed community_privacy_secret

cat <<'MSG'

Listo. Ahora:
  docker compose up --build
  docker compose exec suppliers python scripts/seed_demo.py     # catálogo de demostración (opcional)

Primer administrador y oficial de protección de datos (Ley 21.719):
  docker compose run --rm -e USERS_SERVICE_ADMIN_PASSWORD='<contraseña-larga>' users-service \
     python -m app.cli create-superuser --email admin@empresa.cl --rut <RUT> --first-name Ana --last-name Pérez
  docker compose run --rm users-service \
     python -m app.cli grant-role --email admin@empresa.cl --role data-protection-officer
MSG
