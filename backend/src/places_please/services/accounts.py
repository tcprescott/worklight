from typing import Annotated, Any

from places_please import keys
from places_please.ids import now_iso
from places_please.models import Me, Model, MyKeeper, MyShow, MyTheater, NotifyPrefs, User
from places_please.photos import key_for
from places_please.records.blocking import BEATSEEN, MYBLOCK
from places_please.records.notebook import MYNOTE
from places_please.services import features
from places_please.services.base import Conflict, Ctx, Invalid, Unauthorized, text, user_for_email


def user_from_claims(ctx: Ctx, claims: dict[str, Any]) -> User:
    """Maps the verified email in the ID token to a Places, Please user, creating one on first sign-in."""
    raw_email = claims.get("email")
    verified = claims.get("email_verified") in (True, "true")
    if not isinstance(raw_email, str) or not raw_email or not verified:
        raise Unauthorized("Sign in required")
    return user_for_email(ctx, keys.normalize_email(raw_email))


def get_me(ctx: Ctx, user: User) -> Me:
    store = ctx.store
    admin_ids = store.list_admin_theater_ids(user.user_id)
    kept_ids = store.list_kept_theater_ids(user.user_id)
    memberships = store.list_memberships(user.user_id)
    shows = {s.show_id: s for s in store.get_shows((m.theater_id, m.show_id) for m in memberships)}
    theaters = {
        t.theater_id: t
        for t in store.get_theaters([*admin_ids, *kept_ids, *(m.theater_id for m in memberships)])
    }
    keeps = []
    for theater_id in kept_ids:
        keeper = store.get_keeper(theater_id, user.user_id)
        if keeper and theater_id in theaters and features.is_on(theaters[theater_id], "wardrobe"):
            keeps.append(
                MyKeeper(
                    theater_id=theater_id,
                    theater_name=theaters[theater_id].name,
                    costumes=keeper.costumes,
                    props=keeper.props,
                )
            )
    my_shows = [
        MyShow(
            show=shows[m.show_id],
            theater_name=theaters[m.theater_id].name if m.theater_id in theaters else "",
            role=m.role,
            title=m.title,
            status=m.status,
            conflicts_submitted_at=m.conflicts_submitted_at,
            access=m.access,
        )
        for m in memberships
        if m.show_id in shows
    ]
    my_shows.sort(key=lambda s: s.show.start_date)
    return Me(
        user=user,
        theaters=[
            MyTheater(theater=theaters[t], role="admin", features=features.enabled(theaters[t]))
            for t in admin_ids
            if t in theaters
        ],
        shows=my_shows,
        keeps=keeps,
        integrations=any(features.is_on(t, "integrations") for t in theaters.values()),
    )


class UpdateMeBody(Model):
    name: Annotated[str, text(100)] | None = None
    prefs: NotifyPrefs | None = None
    analytics: bool | None = None


def update_me(ctx: Ctx, user: User, body: UpdateMeBody) -> User:
    if body.prefs is None and body.analytics is None and body.name is not None:
        ctx.store.update_user_name(user.user_id, body.name)
        return user.model_copy(update={"name": body.name})
    current = ctx.store.get_user(user.user_id) or user
    updated = current.model_copy(
        update={
            "name": body.name or current.name,
            "prefs": body.prefs or current.prefs,
            "analytics": current.analytics if body.analytics is None else body.analytics,
        }
    )
    ctx.store.put_user(updated)
    return updated


# ---- Deleting an account ------------------------------------------------------------------------

FORMER_MEMBER = "Former member"


class DeleteAccountBody(Model):
    # Typed by the person to confirm, as a check against a stray tap or a script.
    email: Annotated[str, text(320)]


def delete_account(ctx: Ctx, user: User, body: DeleteAccountBody) -> None:
    """Deletes the person's account and personal data, keeping the shows they were in readable.

    Gone: their email and sign-ins, profile details, conflicts, sizes, safety info, push devices, connected
    apps, calendar link, private notes, costume needs and their pictures, and their place in every show and
    company.
    Kept: what other people wrote or recorded for a show (calls, reports, line notes, check-ins), which now
    shows "Former member" where their name was. A company's only admin has to hand it on first.
    """
    if keys.normalize_email(body.email) != keys.normalize_email(user.email):
        raise Invalid("Type the email address you sign in with to confirm.")
    store = ctx.store
    admin_ids = store.list_admin_theater_ids(user.user_id)
    for theater in store.get_theaters(admin_ids):
        if all(uid == user.user_id for uid, _ in store.list_admins(theater.theater_id)):
            raise Conflict(
                f"You're the only admin of {theater.name}. Make someone else an admin of the company first, "
                "then delete your account."
            )

    # Sign-ins first: if anything after this fails, signing in again finds the same account, so the person
    # can simply try again.
    if ctx.sign_ins and user.email:
        ctx.sign_ins.delete(user.email)

    for m in store.list_memberships(user.user_id):
        needs = store.get_costume_needs(m.show_id, user.user_id)
        if needs and needs.photo_ids and ctx.photos:
            ctx.photos.delete([key_for(m.theater_id, p) for p in needs.photo_ids])
        store.delete(keys.costume_needs(m.show_id, user.user_id))
        for prefix in (MYNOTE, MYBLOCK, BEATSEEN):
            store.delete_show_rows(m.show_id, f"{prefix}{user.user_id}#")
        if m.invite_token:
            store.delete_invite(m.invite_token)
        store.delete_membership(m.show_id, user.user_id)
    for theater_id in admin_ids:
        store.delete_admin(theater_id, user.user_id)
    for theater_id in store.list_kept_theater_ids(user.user_id):
        store.delete_keeper(theater_id, user.user_id)

    if ctx.safety:
        ctx.safety.delete_all(user.user_id)
    current = store.get_user(user.user_id) or user
    if current.calendar_token:
        store.delete_feed(current.calendar_token)
    store.delete_user_rows(user.user_id, keep=(keys.user(user.user_id)["SK"],))
    store.put_user(
        User(
            user_id=user.user_id,
            email="",
            name=FORMER_MEMBER,
            created_at=current.created_at,
            analytics=False,
            deleted_at=now_iso(),
        )
    )
    if current.email:
        store.delete_email(current.email)
