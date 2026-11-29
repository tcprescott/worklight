from places_please import keys
from places_please.services.accounts import FORMER_MEMBER
from places_please.store import DynamoStore
from tests.client import DIRECTOR, Client, join, set_up_show
from tests.fakes import FakeMailer

ROSA = "rosa@example.org"


def _rosa_in_a_show(call: Client, mailer: FakeMailer) -> tuple[str, str]:
    _, show_id = set_up_show(call)
    rosa = join(call, mailer, show_id, ROSA, name="Rosa Diaz")
    call.ok(ROSA, "PUT", "/api/me/contact", {"phone": "555-0200", "share": "show"})
    call.ok(ROSA, "PUT", "/api/me/conflicts/weekly/1", {"level": "hard"})
    call.ok(
        ROSA, "PUT", "/api/me/safety", {"minor": False, "contacts": [{"name": "Ana", "phone": "555-0199"}]}
    )
    call.ok(ROSA, "GET", "/api/me/calendar")
    call.ok(
        ROSA,
        "POST",
        f"/api/shows/{show_id}/notebook",
        {"date": "2026-11-24", "kind": "rehearsal", "comment": "x"},
    )
    return show_id, rosa


def _rows(store: DynamoStore, pk: str) -> list[str]:
    return [r["SK"] for r in store._query_raw(pk, "")]


def test_deletes_personal_data_and_keeps_a_former_member(
    call: Client, mailer: FakeMailer, store: DynamoStore
) -> None:
    show_id, rosa = _rosa_in_a_show(call, mailer)
    feed = store.get_user(rosa).calendar_token  # type: ignore[union-attr]
    assert feed and store.get_feed_user_id(feed) == rosa

    # Typing the wrong address does nothing.
    assert call(ROSA, "POST", "/api/me/delete", {"email": "someone@example.org"})[0] == 400
    assert store.get_user(rosa).deleted_at is None  # type: ignore[union-attr]

    assert call(ROSA, "POST", "/api/me/delete", {"email": " Rosa@Example.org "})[0] == 204

    assert call.sign_ins.deleted == [ROSA]
    left = store.get_user(rosa)
    assert left and left.name == FORMER_MEMBER and left.email == "" and left.phone is None and left.deleted_at
    assert _rows(store, f"USER#{rosa}") == ["PROFILE"]
    assert store.get_user_id_by_email(ROSA) is None
    assert store.get_feed_user_id(feed) is None
    assert call.ctx.safety and call.ctx.safety.get(rosa) is None
    assert store.list_memberships(rosa) == []
    assert not [sk for sk in _rows(store, f"SHOW#{show_id}") if rosa in sk]
    # The director's show carries on without her.
    members = call.ok(DIRECTOR, "GET", f"/api/shows/{show_id}/members")
    assert rosa not in {m["userId"] for m in members}


def test_signing_in_again_starts_a_new_empty_account(
    call: Client, mailer: FakeMailer, store: DynamoStore
) -> None:
    _, rosa = _rosa_in_a_show(call, mailer)
    call.ok(ROSA, "POST", "/api/me/delete", {"email": ROSA})
    me = call.ok(ROSA, "GET", "/api/me")
    assert me["user"]["userId"] != rosa and me["shows"] == []
    assert store.get_user(rosa).name == FORMER_MEMBER  # type: ignore[union-attr]


def test_a_companys_only_admin_hands_it_on_first(call: Client, store: DynamoStore) -> None:
    theater_id, _ = set_up_show(call)
    status, err = call(DIRECTOR, "POST", "/api/me/delete", {"email": DIRECTOR})
    assert status == 409 and "only admin of Riverside Players" in err["error"]
    assert store.get_user_id_by_email(DIRECTOR)

    call.ok(DIRECTOR, "POST", f"/api/theaters/{theater_id}/admins", {"email": "pat@example.org"})
    assert call(DIRECTOR, "POST", "/api/me/delete", {"email": DIRECTOR})[0] == 204
    assert [uid for uid, _ in store.list_admins(theater_id)] == [
        store.get_user_id_by_email("pat@example.org")
    ]


def test_not_offered_to_api_keys(call: Client) -> None:
    # The public API mounts the same routers under /api/v1; deleting an account isn't one of them.
    status, _ = call(DIRECTOR, "POST", "/api/v1/me/delete", {"email": DIRECTOR})
    assert status in (401, 403, 404)
    assert keys.normalize_email(DIRECTOR) == DIRECTOR
