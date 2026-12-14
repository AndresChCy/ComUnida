#!/usr/bin/env bash
# Corre las pruebas de los microservicios dentro de Docker (ver docker-compose.test.yml).
#
#   ./scripts/test.sh                      # todos: gateway community payments suppliers users
#   ./scripts/test.sh gateway users        # solo los que indiques
#
# Corre cada servicio aunque otro falle y, al final, resume y devuelve código != 0 si alguno falló.
# Para pasar argumentos a pytest, use docker compose directamente (ver docker-compose.test.yml).
set -uo pipefail

cd "$(dirname "$0")/.."

COMPOSE=(docker compose -f docker-compose.test.yml)
ALL=(gateway community payments suppliers users)

if [ "$#" -gt 0 ]; then targets=("$@"); else targets=("${ALL[@]}"); fi

# En Linux, los archivos que escriban las pruebas en el árbol montado quedan a tu nombre.
# (En Docker Desktop —Windows/macOS— no hace falta.)
if [ "$(uname -s)" = "Linux" ]; then
  LOCAL_UID="$(id -u)"; LOCAL_GID="$(id -g)"
  export LOCAL_UID LOCAL_GID
fi

echo "==> Construyendo imágenes de prueba: ${targets[*]}"
"${COMPOSE[@]}" build "${targets[@]}" || exit 1

passed=(); failed=()
for service in "${targets[@]}"; do
  echo
  echo "==> Pruebas: $service"
  if "${COMPOSE[@]}" run --rm "$service"; then passed+=("$service"); else failed+=("$service"); fi
done

echo
echo "==> Resumen"
[ "${#passed[@]}" -gt 0 ] && echo "    OK:    ${passed[*]}"
[ "${#failed[@]}" -gt 0 ] && echo "    FALLÓ: ${failed[*]}"
[ "${#failed[@]}" -eq 0 ]
