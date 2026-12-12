"""Supresión de datos (Ley 21.719): Community desvincula a los usuarios que Users suprimió."""

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import httpx2
import pytest
from sqlalchemy import select

from app.modules.communities.models.community import Community, CommunityMember
from app.modules.communities.public import CommunitiesPublic, CommunityRole
from app.modules.orders.models.order import Order, OrderStatus
from app.modules.orders.models.order_participant import OrderParticipant, ParticipantStatus
from app.modules.orders.public import ERASED_USER_ID, OrdersPublic
from app.shared.exceptions import ServiceUnavailableError
from app.shared.privacy_log import ErasureLog
from app.shared.privacy_sync import ErasedUser, ErasureFeedClient, sync_once
from tests.conftest import API, future_closing

T0 = datetime(2026, 12, 1, 12, 0, tzinfo=timezone.utc)


class FakeFeed:
    """Sustituye al feed de Users: devuelve lo pedido respetando `since` inclusivo."""

    def __init__(self):
        self.items: list[ErasedUser] = []
        self.calls: list[tuple] = []
        self.fail = False

    def erase(self, user_id: UUID, minutes: int = 0) -> ErasedUser:
        item = ErasedUser(uuid4(), user_id, T0 + timedelta(minutes=minutes))
        self.items.append(item)
        return item

    def fetch(self, since, limit=200):
        self.calls.append((since, limit))
        if self.fail:
            raise ServiceUnavailableError("down")
        ordered = sorted(self.items, key=lambda i: (i.completed_at, str(i.request_id)))
        return [i for i in ordered if since is None or i.completed_at >= since][:limit]


@pytest.fixture()
def feed():
    return FakeFeed()


@pytest.fixture()
def world(users_mocked_client, make_user, session_factory):
    """Dos comunidades, un pedido ABIERTO y uno CERRADO; `leaver` participa en ambos."""
    http = users_mocked_client
    admin, leaver, bystander = make_user(), make_user(), make_user()

    def post(path, **body):
        response = http.post(f"{API}{path}", json=body)
        assert response.status_code == 201, response.text
        return response.json()

    community = post("/communities/", name="Vecinos", location="X", created_by=str(leaver))
    other = post("/communities/", name="Otra", location="Y", created_by=str(admin))
    for user in (admin, bystander):
        post(f"/communities/{community['id']}/members", user_id=str(user), acting_user_id=str(leaver))

    def order(title, creator):
        return post("/orders", community_id=community["id"], created_by=str(creator), title=title, goal_amount="10", unit="KG", closing_at=future_closing())

    open_order, closed_order = order("Abierto", admin), order("Cerrado", leaver)
    for oid, user, qty in ((open_order["id"], leaver, "3"), (open_order["id"], bystander, "2"), (closed_order["id"], leaver, "4")):
        post(f"/orders/{oid}/participants", user_id=str(user), quantity=qty)
    assert http.patch(f"{API}/orders/{closed_order['id']}/status", json={"user_id": str(leaver), "status": "CLOSED"}).status_code == 200

    return dict(http=http, admin=admin, leaver=leaver, bystander=bystander,
                community=community, other=other, open_order=open_order, closed_order=closed_order)


def run(session_factory, feed, **kw):
    with session_factory() as db:
        return sync_once(db, feed, CommunitiesPublic(db), OrdersPublic(db), **kw)


def rows(session_factory, model):
    with session_factory() as db:
        return db.execute(select(model)).scalars().all()


# ------------------------------------------------------------------ lo que se borra
def test_erasure_unlinks_memberships_authorship_and_participations(world, feed, session_factory):
    leaver = world["leaver"]
    feed.erase(leaver)

    result = run(session_factory, feed)
    assert (result.processed, result.skipped) == (1, 0)

    # No queda NINGUNA referencia al UUID del usuario suprimido en ninguna tabla.
    for model, column in ((CommunityMember, "user_id"), (Community, "created_by"),
                          (Order, "created_by"), (OrderParticipant, "user_id")):
        assert all(getattr(r, column) != leaver for r in rows(session_factory, model)), model.__name__

    communities = {c.name: c for c in rows(session_factory, Community)}
    assert communities["Vecinos"].created_by is None            # sin autor
    assert communities["Otra"].created_by == world["admin"]     # ajena: intacta

    orders = {o.title: o for o in rows(session_factory, Order)}
    assert orders["Cerrado"].created_by == ERASED_USER_ID == UUID(int=0)
    assert orders["Abierto"].created_by == world["admin"]


def test_open_order_participation_is_withdrawn_and_closed_one_is_kept_anonymised(world, feed, session_factory):
    feed.erase(world["leaver"])
    run(session_factory, feed)

    with session_factory() as db:
        by_order = {}
        for p in db.execute(select(OrderParticipant)).scalars():
            by_order.setdefault(p.order_id, []).append(p)

    open_rows = by_order[UUID(world["open_order"]["id"])]
    closed_rows = by_order[UUID(world["closed_order"]["id"])]
    # Abierto: la cantidad del usuario se liberó (WITHDRAWN); el otro participante sigue ACTIVE.
    assert sorted(p.status for p in open_rows) == [ParticipantStatus.ACTIVE, ParticipantStatus.WITHDRAWN]
    assert {p.user_id for p in open_rows if p.status == ParticipantStatus.ACTIVE} == {world["bystander"]}
    # Cerrado: se conserva (otros dependen de él) pero ya no identifica a nadie.
    assert [p.status for p in closed_rows] == [ParticipantStatus.ACTIVE]
    assert closed_rows[0].user_id not in {world["leaver"], world["admin"], world["bystander"]}
    # El seudónimo es distinto en cada fila (no se pueden vincular entre sí).
    assert len({p.user_id for rows_ in by_order.values() for p in rows_} - {world["bystander"]}) == 2


def test_freed_quantity_becomes_available_again(world, feed, session_factory, make_user):
    """Meta 10 kg: leaver(3)+bystander(2) = 5 → tras la supresión quedan 8 disponibles."""
    feed.erase(world["leaver"])
    run(session_factory, feed)
    newcomer = make_user()
    world["http"].post(f"{API}/communities/{world['community']['id']}/members",
                       json={"user_id": str(newcomer), "acting_user_id": str(world["admin"])})
    # admin ya no es ADMIN de nadie aquí (leaver creó la comunidad): se usa la API real de membresía
    # solo si el admin lo es; si no, se inserta directamente.
    with session_factory() as db:
        db.add(CommunityMember(user_id=newcomer, community_id=UUID(world["community"]["id"]), role=CommunityRole.MEMBER))
        db.commit()
    response = world["http"].post(f"{API}/orders/{world['open_order']['id']}/participants",
                                  json={"user_id": str(newcomer), "quantity": "8"})
    assert response.status_code == 201


def test_unrelated_users_keep_all_their_data(world, feed, session_factory):
    feed.erase(world["leaver"])
    run(session_factory, feed)
    members = {m.user_id for m in rows(session_factory, CommunityMember)}
    assert {world["admin"], world["bystander"]} <= members


# ------------------------------------------------------------------ idempotencia y registro
def test_sync_is_idempotent_and_uses_the_cursor(world, feed, session_factory):
    feed.erase(world["leaver"], minutes=0)
    assert run(session_factory, feed).processed == 1

    again = run(session_factory, feed)                 # `since` inclusivo: reaparece, se omite
    assert (again.processed, again.skipped) == (0, 1)
    assert feed.calls[-1][0] == T0                      # pidió desde el último aplicado

    feed.erase(world["bystander"], minutes=5)
    third = run(session_factory, feed)
    assert (third.processed, third.skipped) == (1, 1)
    assert len(rows(session_factory, ErasureLog)) == 2


def test_log_has_counts_but_never_the_user_id(world, feed, session_factory):
    item = feed.erase(world["leaver"])
    run(session_factory, feed)
    (log,) = rows(session_factory, ErasureLog)
    assert log.request_id == item.request_id
    assert (log.memberships_removed, log.communities_unlinked, log.orders_unlinked) == (1, 1, 1)
    assert (log.participations_anonymized, log.participations_withdrawn) == (2, 1)
    assert "user_id" not in {c.name for c in ErasureLog.__table__.columns}


def test_user_without_data_here_is_logged_and_harmless(feed, session_factory):
    feed.erase(uuid4())
    assert run(session_factory, feed).processed == 1
    (log,) = rows(session_factory, ErasureLog)
    assert log.memberships_removed == log.orders_unlinked == 0


def test_paging_processes_everything(feed, session_factory):
    for minute in range(7):
        feed.erase(uuid4(), minutes=minute)
    result = run(session_factory, feed, page_size=3)
    # `since` es inclusivo: cada página se solapa con la anterior en su último elemento, que se
    # omite por ya estar registrado. 7 elementos en páginas de 3 => 4 peticiones y 3 omitidos.
    assert (result.processed, result.skipped) == (7, 3)
    assert len(feed.calls) == 4


def test_a_page_full_of_the_same_instant_is_reported_instead_of_looping(feed, session_factory):
    for _ in range(3):
        feed.erase(uuid4(), minutes=0)
    with pytest.raises(RuntimeError, match="no avanza"):
        run(session_factory, feed, page_size=3)


def test_feed_outage_changes_nothing_and_does_not_advance(world, feed, session_factory):
    feed.erase(world["leaver"])
    feed.fail = True
    with pytest.raises(ServiceUnavailableError):
        run(session_factory, feed)
    assert rows(session_factory, ErasureLog) == []
    assert any(m.user_id == world["leaver"] for m in rows(session_factory, CommunityMember))

    feed.fail = False                                  # se recupera solo en el siguiente ciclo
    assert run(session_factory, feed).processed == 1


def test_modules_expose_the_erasure_through_their_public_interface(session_factory):
    with session_factory() as db:
        assert CommunitiesPublic(db).erase_user_data(uuid4()) == {"memberships_removed": 0, "communities_unlinked": 0}
        assert OrdersPublic(db).erase_user_data(uuid4()) == {
            "participations_anonymized": 0, "participations_withdrawn": 0, "orders_unlinked": 0}


# ------------------------------------------------------------------ cliente HTTP del feed
def _feed_client(handler, clock=None):
    http = httpx2.Client(base_url="http://users:8000", transport=httpx2.MockTransport(handler))
    return ErasureFeedClient("http://users:8000", "community-shopping", "s3cret", http_client=http)


def test_feed_client_requests_only_the_feed_scope_and_parses_items():
    seen = []
    request_id, user_id = uuid4(), uuid4()

    def handler(request):
        seen.append(request)
        if request.url.path.endswith("/service-token"):
            return httpx2.Response(200, json={"access_token": "t", "token_type": "bearer", "expires_in": 600, "scope": "erasure:read-feed"})
        return httpx2.Response(200, json=[{"request_id": str(request_id), "user_id": str(user_id), "completed_at": "2026-12-01T12:00:00Z"}])

    items = _feed_client(handler).fetch(T0, 50)
    assert items == [ErasedUser(request_id, user_id, T0)]
    assert "erasure%3Aread-feed" in seen[0].content.decode() or "erasure:read-feed" in seen[0].content.decode()
    assert "users" not in seen[0].content.decode().split("scope=")[1]
    assert seen[1].url.params["limit"] == "50"
    assert seen[1].url.params["since"].startswith("2026-12-01T12:00:00")
    assert seen[1].headers["authorization"] == "Bearer t"


@pytest.mark.parametrize("response", [
    httpx2.Response(500, json={}), httpx2.Response(403, json={"detail": "FORBIDDEN"}),
    httpx2.Response(200, json={"not": "a list"}), httpx2.Response(200, json=[{"request_id": "x"}]),
])
def test_feed_client_failures_are_service_unavailable(response):
    def handler(request):
        if request.url.path.endswith("/service-token"):
            return httpx2.Response(200, json={"access_token": "t", "expires_in": 600})
        return response

    with pytest.raises(ServiceUnavailableError):
        _feed_client(handler).fetch(None)
