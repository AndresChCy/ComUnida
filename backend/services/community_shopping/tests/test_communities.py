"""Pruebas del módulo Communities.

Cubren listado, creación, membresías, comunidades de un usuario, la interfaz
pública (`CommunitiesPublic`) y la siembra. Usan la implementación REAL de
Communities con Users simulado (`users_mocked_client`).
"""

from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from app.modules.communities.models.community import (
    Community,
    CommunityMember,
    MembershipStatus,
)
from app.modules.communities.public import CommunitiesPublic, CommunityRole
from app.modules.communities.repositories import community_repository
from app.modules.communities.seed import seed_communities
from tests.conftest import API


@pytest.fixture()
def api(users_mocked_client):
    return users_mocked_client


# ------------------------------------------------------------------ helpers

def _insert(session_factory, **overrides) -> UUID:
    data = {"name": "Comunidad", "description": None, "location": "Concepción"}
    data.update(overrides)

    with session_factory() as db:
        return community_repository.create(db, Community(**data)).id


def _insert_member(
    session_factory,
    user_id,
    community_id,
    status=MembershipStatus.ACTIVE,
    role=CommunityRole.MEMBER,
):
    with session_factory() as db:
        db.add(
            CommunityMember(
                user_id=user_id,
                community_id=community_id,
                role=role,
                status=status,
            )
        )
        db.commit()


def _new_community(client, creator, **overrides):
    body = {
        "name": "Torre Norte",
        "location": "Concepción",
        "created_by": str(creator),
    }
    body.update(overrides)

    return client.post(f"{API}/communities/", json=body)


def _add_member(client, community_id, actor, user, **extra):
    return client.post(
        f"{API}/communities/{community_id}/members",
        json={"user_id": str(user), "acting_user_id": str(actor), **extra},
    )


def _members(client, community_id):
    return client.get(f"{API}/communities/{community_id}/members").json()


# ----------------------------------------------------- listar y obtener

def test_list_communities_returns_only_active(plain_client, session_factory):
    active_id = _insert(session_factory, name="Activa")
    _insert(session_factory, name="Inactiva", is_active=False)

    response = plain_client.get(f"{API}/communities/")

    assert response.status_code == 200
    assert [c["id"] for c in response.json()] == [str(active_id)]


def test_get_community(plain_client, session_factory):
    community_id = _insert(session_factory, name="Lorenzo Arenas")

    response = plain_client.get(f"{API}/communities/{community_id}")

    assert response.status_code == 200
    body = response.json()
    assert body["name"] == "Lorenzo Arenas"
    assert body["created_by"] is None          # comunidad sin creador (sembrada)
    assert body["updated_at"]


def test_get_unknown_community_returns_404(plain_client):
    assert plain_client.get(f"{API}/communities/{uuid4()}").status_code == 404


def test_get_inactive_community_returns_404(plain_client, session_factory):
    community_id = _insert(session_factory, is_active=False)

    assert plain_client.get(f"{API}/communities/{community_id}").status_code == 404


def test_seed_is_idempotent(session_factory):
    with session_factory() as db:
        seed_communities(db)
        seed_communities(db)

        assert db.query(Community).count() == 4


# ------------------------------------------------------------- creación

def test_create_community(api, make_user):
    creator = make_user()

    response = _new_community(api, creator, description="Torre del centro")

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Torre Norte"
    assert body["description"] == "Torre del centro"
    assert body["location"] == "Concepción"
    assert body["created_by"] == str(creator)
    assert body["is_active"] is True
    assert body["created_at"] and body["updated_at"]


def test_created_community_can_be_listed_and_retrieved(api, make_user):
    creator = make_user()
    created = _new_community(api, creator).json()

    fetched = api.get(f"{API}/communities/{created['id']}").json()
    listing = api.get(f"{API}/communities/").json()

    assert fetched["created_by"] == str(creator)
    assert [c["id"] for c in listing] == [created["id"]]


def test_text_fields_are_stripped(api, make_user):
    response = _new_community(api, make_user(), name="  Torre Sur  ", location=" Centro ")

    assert response.json()["name"] == "Torre Sur"
    assert response.json()["location"] == "Centro"


def test_creator_is_registered_as_admin(api, make_user):
    creator = make_user()
    community = _new_community(api, creator).json()

    members = _members(api, community["id"])

    assert len(members) == 1
    assert members[0]["user_id"] == str(creator)
    assert members[0]["role"] == "ADMIN"
    assert members[0]["status"] == "ACTIVE"
    assert members[0]["community_id"] == community["id"]


def test_create_community_requires_an_active_known_user(api, make_user):
    assert _new_community(api, uuid4()).status_code == 404
    assert _new_community(api, make_user(active=False)).status_code == 404

    # Nada quedó guardado.
    assert api.get(f"{API}/communities/").json() == []


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": "   "},
        {"name": "x" * 101},
        {"location": ""},
        {"location": "x" * 151},
        {"description": "x" * 2001},
        {"created_by": "no-es-un-uuid"},
    ],
)
def test_invalid_community_payload_is_rejected(api, make_user, overrides):
    assert _new_community(api, make_user(), **overrides).status_code == 422


def test_created_by_is_required(api):
    response = api.post(
        f"{API}/communities/", json={"name": "Sin creador", "location": "Centro"}
    )

    assert response.status_code == 422


# ------------------------------------------------------------ membresías

def test_admin_can_add_a_member(api, make_user):
    admin, member = make_user(), make_user()
    community = _new_community(api, admin).json()

    response = _add_member(api, community["id"], admin, member)

    assert response.status_code == 201
    body = response.json()
    assert (body["user_id"], body["role"], body["status"]) == (str(member), "MEMBER", "ACTIVE")
    assert body["community_id"] == community["id"]

    roles = {m["user_id"]: m["role"] for m in _members(api, community["id"])}
    assert roles == {str(admin): "ADMIN", str(member): "MEMBER"}


def test_admin_can_grant_the_admin_role(api, make_user):
    admin, second_admin, member = make_user(), make_user(), make_user()
    community = _new_community(api, admin).json()

    granted = _add_member(api, community["id"], admin, second_admin, role="ADMIN")
    assert granted.status_code == 201
    assert granted.json()["role"] == "ADMIN"

    # El nuevo ADMIN puede, a su vez, incorporar miembros.
    assert _add_member(api, community["id"], second_admin, member).status_code == 201


def test_only_admins_can_add_members(api, make_user):
    admin, member, outsider, third = (make_user() for _ in range(4))
    community = _new_community(api, admin).json()
    _add_member(api, community["id"], admin, member)

    assert _add_member(api, community["id"], member, third).status_code == 403    # MEMBER
    assert _add_member(api, community["id"], outsider, third).status_code == 403  # ajeno

    assert len(_members(api, community["id"])) == 2


def test_removed_admin_loses_the_permission(api, make_user, session_factory):
    admin, other = make_user(), make_user()
    community_id = _insert(session_factory)
    _insert_member(session_factory, admin, community_id,
                   status=MembershipStatus.REMOVED, role=CommunityRole.ADMIN)

    assert _add_member(api, community_id, admin, other).status_code == 403


def test_add_member_to_unknown_community_returns_404(api, make_user):
    assert _add_member(api, uuid4(), make_user(), make_user()).status_code == 404


def test_cannot_add_unknown_or_inactive_user(api, make_user):
    admin = make_user()
    community = _new_community(api, admin).json()

    assert _add_member(api, community["id"], admin, uuid4()).status_code == 404
    assert _add_member(api, community["id"], admin, make_user(active=False)).status_code == 404


def test_user_cannot_join_the_same_community_twice(api, make_user, session_factory):
    admin, member, removed = make_user(), make_user(), make_user()
    community = _new_community(api, admin).json()
    _add_member(api, community["id"], admin, member)
    _insert_member(session_factory, removed, UUID(community["id"]),
                   status=MembershipStatus.REMOVED)

    assert _add_member(api, community["id"], admin, member).status_code == 409
    assert _add_member(api, community["id"], admin, admin).status_code == 409   # el creador
    assert _add_member(api, community["id"], admin, removed).status_code == 409  # cualquier estado


def test_simultaneous_duplicate_is_reported_as_conflict(api, make_user, monkeypatch):
    admin, member = make_user(), make_user()
    community = _new_community(api, admin).json()
    assert _add_member(api, community["id"], admin, member).status_code == 201

    # Simula la carrera: la comprobación previa no ve la membresía ya creada,
    # así que el rechazo viene de la restricción única de la base de datos.
    monkeypatch.setattr(community_repository, "get_membership", lambda *a, **k: None)

    assert _add_member(api, community["id"], admin, member).status_code == 409
    assert len(_members(api, community["id"])) == 2


@pytest.mark.parametrize("extra", [{"role": "OWNER"}, {"role": ""}])
def test_invalid_member_role_is_rejected(api, make_user, extra):
    admin = make_user()
    community = _new_community(api, admin).json()

    assert _add_member(api, community["id"], admin, make_user(), **extra).status_code == 422


def test_member_payload_requires_the_acting_user(api, make_user):
    admin = make_user()
    community = _new_community(api, admin).json()

    response = api.post(
        f"{API}/communities/{community['id']}/members",
        json={"user_id": str(make_user())},
    )

    assert response.status_code == 422


def test_list_members_of_unknown_community_returns_404(api):
    assert api.get(f"{API}/communities/{uuid4()}/members").status_code == 404


def test_membership_is_unique_per_user_and_community_in_the_database(session_factory):
    community_id = _insert(session_factory)
    user_id = uuid4()

    with session_factory() as db:
        db.add(CommunityMember(user_id=user_id, community_id=community_id))
        db.add(CommunityMember(user_id=user_id, community_id=community_id))

        with pytest.raises(IntegrityError):
            db.commit()


# --------------------------------------------------- comunidades de usuario

def test_list_user_communities(api, make_user, session_factory):
    user, other = make_user(), make_user()
    _new_community(api, user, name="A")                       # user: ADMIN
    b = _new_community(api, other, name="B").json()
    _add_member(api, b["id"], other, user)                    # user: MEMBER
    _new_community(api, other, name="C")                      # user no pertenece
    d = _new_community(api, user, name="D").json()            # se desactivará

    with session_factory() as db:
        db.get(Community, UUID(d["id"])).is_active = False
        db.commit()

    response = api.get(f"{API}/users/{user}/communities")

    assert response.status_code == 200
    assert [c["name"] for c in response.json()] == ["A", "B"]


def test_user_communities_exclude_non_active_memberships(api, make_user, session_factory):
    user = make_user()
    pending_id = _insert(session_factory, name="Pendiente")
    removed_id = _insert(session_factory, name="Retirado")
    _insert_member(session_factory, user, pending_id, status=MembershipStatus.PENDING)
    _insert_member(session_factory, user, removed_id, status=MembershipStatus.REMOVED)

    assert api.get(f"{API}/users/{user}/communities").json() == []


def test_user_without_communities_gets_an_empty_list(api, make_user):
    assert api.get(f"{API}/users/{make_user()}/communities").json() == []


def test_user_communities_require_a_known_active_user(api, make_user):
    assert api.get(f"{API}/users/{uuid4()}/communities").status_code == 404
    assert api.get(f"{API}/users/{make_user(active=False)}/communities").status_code == 404


# ------------------------------------------------------- interfaz pública

def test_public_community_exists(session_factory):
    community_id = _insert(session_factory)
    inactive_id = _insert(session_factory, is_active=False)

    with session_factory() as db:
        public = CommunitiesPublic(db)

        assert public.community_exists(community_id) is True
        assert public.community_exists(inactive_id) is False
        assert public.community_exists(uuid4()) is False


def test_public_membership_and_role_queries(api, make_user, session_factory):
    admin, member, outsider, removed, pending = (make_user() for _ in range(5))
    community = _new_community(api, admin).json()
    cid = UUID(community["id"])
    _add_member(api, community["id"], admin, member)
    _insert_member(session_factory, removed, cid, status=MembershipStatus.REMOVED)
    _insert_member(session_factory, pending, cid, status=MembershipStatus.PENDING)

    with session_factory() as db:
        public = CommunitiesPublic(db)

        # is_member: solo membresías ACTIVE
        assert public.is_member(admin, cid) is True
        assert public.is_member(member, cid) is True
        assert public.is_member(outsider, cid) is False
        assert public.is_member(removed, cid) is False
        assert public.is_member(pending, cid) is False
        assert public.is_member(admin, uuid4()) is False

        # has_role: miembro activo con ese rol exacto
        assert public.has_role(admin, cid, CommunityRole.ADMIN) is True
        assert public.has_role(admin, cid, CommunityRole.MEMBER) is False
        assert public.has_role(member, cid, CommunityRole.MEMBER) is True
        assert public.has_role(member, cid, CommunityRole.ADMIN) is False
        assert public.has_role(outsider, cid, CommunityRole.ADMIN) is False
        assert public.has_role(removed, cid, CommunityRole.MEMBER) is False


# ---------------------------------- integración con Users (aún pendiente)

def test_real_users_client_reports_501_on_user_dependent_routes(plain_client, session_factory):
    """Con la composición real, validar usuarios responde 501 (Users no existe aún)."""
    community_id = _insert(session_factory)
    admin_id = uuid4()
    _insert_member(session_factory, admin_id, community_id, role=CommunityRole.ADMIN)

    created = plain_client.post(
        f"{API}/communities/",
        json={"name": "X", "location": "Y", "created_by": str(uuid4())},
    )
    added = _add_member(plain_client, community_id, admin_id, uuid4())
    listed = plain_client.get(f"{API}/users/{uuid4()}/communities")

    assert (created.status_code, added.status_code, listed.status_code) == (501, 501, 501)
