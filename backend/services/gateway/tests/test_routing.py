import pytest

from app.routing import Access, Upstream, resolve

U = "11111111-1111-4111-8111-111111111111"


@pytest.mark.parametrize("path,upstream,access", [
    ("/api/v1/auth/login", Upstream.USERS, Access.PUBLIC),
    ("/api/v1/auth/register", Upstream.USERS, Access.PUBLIC),
    ("/api/v1/auth/logout", Upstream.USERS, Access.USER),
    ("/api/v1/users/me", Upstream.USERS, Access.USER),
    ("/api/v1/users/me/erasure-requests", Upstream.USERS, Access.USER),
    (f"/api/v1/users/{U}", Upstream.USERS, Access.USER),
    (f"/api/v1/users/{U}/communities", Upstream.COMMUNITY, Access.USER),
    ("/api/v1/roles", Upstream.USERS, Access.USER),
    ("/api/v1/privacy/erasure-requests", Upstream.USERS, Access.USER),
    ("/api/v1/orders/abc/purchase-requests", Upstream.COMMUNITY, Access.USER),
    ("/api/v1/catalog", Upstream.COMMUNITY, Access.USER),
    ("/api/v1/payments", Upstream.PAYMENTS, Access.USER),
    ("/api/v1/payments/return", Upstream.PAYMENTS, Access.PUBLIC),     # Transbank vuelve sin token
])
def test_routes_to_the_right_service(path, upstream, access):
    route = resolve(path)
    assert (route.upstream, route.access, route.path) == (upstream, access, path)


@pytest.mark.parametrize("path,target", [
    ("/api/v1/admin/suppliers", "/api/v1/suppliers"),
    ("/api/v1/admin/products/5", "/api/v1/products/5"),
    ("/api/v1/admin/catalog", "/api/v1/catalog"),
    ("/api/v1/admin/purchase-requests/9/status", "/api/v1/purchase-requests/9/status"),
])
def test_admin_routes_go_to_suppliers_and_need_admin(path, target):
    route = resolve(path)
    assert (route.upstream, route.access, route.path) == (Upstream.SUPPLIERS, Access.ADMIN, target)


@pytest.mark.parametrize("path", [
    "/", "/api", "/api/v1", "/api/v1/", "/health", "/api/v2/users/me",
    "/api/v1/auth/service-token",            # credenciales de máquina: interno
    "/api/v1/internal/users/x",              # solo entre servicios
    "/api/v1/admin", "/api/v1/admin/internal", "/api/v1/suppliers", "/api/v1/unknown",
    "/api/v1/communities/../internal/users/x", "/api/v1/communities/./x",
    "/api/v1/communities//x", "/api/v1/orders/a b", "/api/v1/orders/a\\b",
    "/api/v1/users/abc/communities/../../internal",
    "/api/v1/payments/abc", "/api/v1/payments/return/x", "/api/v1/payments/return/..",   # solo 2 rutas
    "/api/v1/internal/v1/orders/x/payments/prepare",                                      # API interna
])
def test_everything_else_is_not_exposed(path):
    assert resolve(path) is None


def test_communities_of_a_non_uuid_user_stay_in_users():
    # No es la excepción: Users decide (devolverá 404/422).
    assert resolve("/api/v1/users/me/communities").upstream is Upstream.USERS


@pytest.mark.parametrize("path", ["/api/v1/communities", "/api/v1/communities/"])
def test_communities_collection_always_goes_with_trailing_slash(path):
    """Community solo declara `/communities/`; sin la barra respondería 307 a su host interno."""
    route = resolve(path)

    assert (route.upstream, route.access) == (Upstream.COMMUNITY, Access.USER)
    assert route.path == "/api/v1/communities/"


def test_other_community_paths_are_not_given_a_trailing_slash():
    assert resolve("/api/v1/orders").path == "/api/v1/orders"
    assert resolve("/api/v1/catalog").path == "/api/v1/catalog"
