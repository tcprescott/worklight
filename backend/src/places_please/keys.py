"""Single-table key layout. See the spec's data model section.

THEATER#<id>   META              theater
THEATER#<id>   SHOW#<showId>     show                (GSI1: SHOWS#ACTIVE / SHOW#<showId> until archived)
THEATER#<id>   ADMIN#<userId>    theater admin       (GSI1: USER#<userId> / THEATER#<id>)
SHOW#<showId>  META              pointer to the show's theater
SHOW#<showId>  MEMBER#<userId>   show membership     (GSI1: USER#<userId> / SHOW#<showId>)
SHOW#<showId>  ACT#<actId>       act
SHOW#<showId>  SCENE#<sceneId>   scene (ordered by its order field)
SHOW#<showId>  CHAR#<charId>     character and who plays it
SHOW#<showId>  APPEAR#<sceneId>#<charId>   one tick in the scenes x characters grid
SHOW#<showId>  CALL#<date>#<callId>       a rehearsal call (working copy + published copy)
SHOW#<showId>  CHECKIN#<date>#<userId>    tech week and performance attendance
SHOW#<showId>  NOTICE#<noticeId>          callboard notice
SHOW#<showId>  READ#<noticeId>#<userId>   who has read a notice
SHOW#<showId>  STRIKE#<taskId>            strike checklist task
SHOW#<showId>  NOTESET#<setId>            line notes from one run
SHOW#<showId>  LINENOTE#<setId>#<noteId>  one line note for one actor
SHOW#<showId>  NOTEREAD#<setId>#<userId>  when an actor opened their notes from a set
SHOW#<showId>  ITEM#<itemId>              costume or prop the show needs
SHOW#<showId>  NEEDS#<userId>             a person's costume needs and idea pictures for the show
SHOW#<showId>  BEAT#<beatId>              one beat of blocking in a scene
SHOW#<showId>  BEATSEEN#<userId>#<sceneId>  when a person last opened a scene's blocking
SHOW#<showId>  MYBLOCK#<userId>#<noteId>  a person's own blocking note (private unless sent to staff)
SHOW#<showId>  MYNOTE#<userId>#<noteId>   a person's own line or rehearsal note (private)
SHOW#<showId>  DEPTS                      the show's departments, in report order
SHOW#<showId>  DEPTNOTE#<noteId>          one note for one department (from a report or a meeting)
SHOW#<showId>  REPORT#<reportId>          a stage manager's rehearsal or performance report
USER#<id>      PROFILE           user
USER#<id>      CONFLICT#WEEKLY#<weekday>   usual-week conflict rule
USER#<id>      CONFLICT#DATE#<date>        answer for one date
USER#<id>      MEASURE                     sizes and body measurements
USER#<id>      DEVICE#<deviceId>           a device that gets push notifications
EMAIL#<email>  USER              email -> userId lookup
INVITE#<token> META              pending invite (TTL)
MAGIC#<email>  META              pending magic-link code hash (TTL)
FEED#<token>   META              calendar feed token -> userId
THEATER#<id>   APIKEY#<keyId>    API key (no secret)
THEATER#<id>   STRIKE#<taskId>   company strike template task
USER#<id>      APIKEY#<keyId>    app signed in as this person (no secret)
APIKEY#<hash>  META              secret hash -> theaterId or userId, keyId
OAUTHCLIENT#<id>  META            app that registered to sign people in
OAUTHCODE#<hash>  META            one-time authorization code (TTL)
OAUTHTOKEN#<hash> META            access token -> userId, connection keyId (TTL)
THEATER#<id>   STOCK#<itemId>    costume or prop the company owns
THEATER#<id>   KEEPER#<userId>   costume/props stock keeper   (GSI1: USER#<userId> / KEEPER#<id>)
RATE#<keyId>#<minute>  META      API key request count for one minute (TTL)
MIGRATION#<name>  META            a one-time data fix that has run
"""

import re

Key = dict[str, str]

SHOW_PREFIX = "SHOW#"
THEATER_PREFIX = "THEATER#"
MEMBER_PREFIX = "MEMBER#"
ADMIN_PREFIX = "ADMIN#"
ACT_PREFIX = "ACT#"
SCENE_PREFIX = "SCENE#"
CHAR_PREFIX = "CHAR#"
APPEAR_PREFIX = "APPEAR#"
CONFLICT_PREFIX = "CONFLICT#"
CALL_PREFIX = "CALL#"
CHECKIN_PREFIX = "CHECKIN#"
NOTICE_PREFIX = "NOTICE#"
APIKEY_PREFIX = "APIKEY#"
READ_PREFIX = "READ#"
STRIKE_PREFIX = "STRIKE#"
NOTESET_PREFIX = "NOTESET#"
LINENOTE_PREFIX = "LINENOTE#"
NOTEREAD_PREFIX = "NOTEREAD#"
ITEM_PREFIX = "ITEM#"
NEEDS_PREFIX = "NEEDS#"
STOCK_PREFIX = "STOCK#"
KEEPER_PREFIX = "KEEPER#"
DEVICE_PREFIX = "DEVICE#"


def normalize_email(email: str) -> str:
    return email.strip().lower()


_EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")


def is_email(value: object) -> bool:
    return isinstance(value, str) and len(value) <= 254 and bool(_EMAIL_PATTERN.match(value.strip()))


def user_gsi(user_id: str) -> str:
    return f"USER#{user_id}"


def theater(theater_id: str) -> Key:
    return {"PK": f"THEATER#{theater_id}", "SK": "META"}


def theater_admin(theater_id: str, user_id: str) -> Key:
    return {
        "PK": f"THEATER#{theater_id}",
        "SK": f"ADMIN#{user_id}",
        "GSI1PK": user_gsi(user_id),
        "GSI1SK": f"THEATER#{theater_id}",
    }


def show(theater_id: str, show_id: str) -> Key:
    return {"PK": f"THEATER#{theater_id}", "SK": f"SHOW#{show_id}"}


ACTIVE_SHOWS_GSI = "SHOWS#ACTIVE"


def active_show_index(show_id: str) -> Key:
    """GSI1 attributes on a show that isn't archived, so the reminder job lists live shows in one Query."""
    return {"GSI1PK": ACTIVE_SHOWS_GSI, "GSI1SK": f"SHOW#{show_id}"}


def migration(name: str) -> Key:
    return {"PK": f"MIGRATION#{name}", "SK": "META"}


def show_pointer(show_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": "META"}


def member(show_id: str, user_id: str) -> Key:
    return {
        "PK": f"SHOW#{show_id}",
        "SK": f"MEMBER#{user_id}",
        "GSI1PK": user_gsi(user_id),
        "GSI1SK": f"SHOW#{show_id}",
    }


def act(show_id: str, act_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"ACT#{act_id}"}


def scene(show_id: str, scene_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"SCENE#{scene_id}"}


def character(show_id: str, char_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"CHAR#{char_id}"}


def appearance(show_id: str, scene_id: str, char_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"APPEAR#{scene_id}#{char_id}"}


def call(show_id: str, date: str, call_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"CALL#{date}#{call_id}"}


def notice(show_id: str, notice_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"NOTICE#{notice_id}"}


def notice_read(show_id: str, notice_id: str, user_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"READ#{notice_id}#{user_id}"}


def strike_task(show_id: str, task_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"STRIKE#{task_id}"}


def line_note_set(show_id: str, set_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"NOTESET#{set_id}"}


def line_note(show_id: str, set_id: str, note_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"LINENOTE#{set_id}#{note_id}"}


def line_note_read(show_id: str, set_id: str, user_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"NOTEREAD#{set_id}#{user_id}"}


def strike_template_task(theater_id: str, task_id: str) -> Key:
    return {"PK": f"THEATER#{theater_id}", "SK": f"STRIKE#{task_id}"}


def show_item(show_id: str, item_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"ITEM#{item_id}"}


def costume_needs(show_id: str, user_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"NEEDS#{user_id}"}


def stock_item(theater_id: str, item_id: str) -> Key:
    return {"PK": f"THEATER#{theater_id}", "SK": f"STOCK#{item_id}"}


def keeper(theater_id: str, user_id: str) -> Key:
    return {
        "PK": f"THEATER#{theater_id}",
        "SK": f"KEEPER#{user_id}",
        "GSI1PK": user_gsi(user_id),
        "GSI1SK": f"KEEPER#{theater_id}",
    }


def measurements(user_id: str) -> Key:
    return {"PK": f"USER#{user_id}", "SK": "MEASURE"}


def api_key(theater_id: str, key_id: str) -> Key:
    return {"PK": f"THEATER#{theater_id}", "SK": f"APIKEY#{key_id}"}


def connection_key(user_id: str, key_id: str) -> Key:
    return {"PK": f"USER#{user_id}", "SK": f"APIKEY#{key_id}"}


def api_key_secret(secret_hash: str) -> Key:
    return {"PK": f"APIKEY#{secret_hash}", "SK": "META"}


def oauth_client(client_id: str) -> Key:
    return {"PK": f"OAUTHCLIENT#{client_id}", "SK": "META"}


def oauth_code(code_hash: str) -> Key:
    return {"PK": f"OAUTHCODE#{code_hash}", "SK": "META"}


def oauth_token(token_hash: str) -> Key:
    return {"PK": f"OAUTHTOKEN#{token_hash}", "SK": "META"}


def rate(key_id: str, minute: int) -> Key:
    return {"PK": f"RATE#{key_id}#{minute}", "SK": "META"}


def feed(token: str) -> Key:
    return {"PK": f"FEED#{token}", "SK": "META"}


def checkin(show_id: str, date: str, user_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"CHECKIN#{date}#{user_id}"}


def weekly_conflict(user_id: str, weekday: int) -> Key:
    return {"PK": f"USER#{user_id}", "SK": f"CONFLICT#WEEKLY#{weekday}"}


def date_conflict(user_id: str, date: str) -> Key:
    return {"PK": f"USER#{user_id}", "SK": f"CONFLICT#DATE#{date}"}


def user(user_id: str) -> Key:
    return {"PK": f"USER#{user_id}", "SK": "PROFILE"}


def email(address: str) -> Key:
    return {"PK": f"EMAIL#{normalize_email(address)}", "SK": "USER"}


def invite(token: str) -> Key:
    return {"PK": f"INVITE#{token}", "SK": "META"}


def magic_link(address: str) -> Key:
    return {"PK": f"MAGIC#{normalize_email(address)}", "SK": "META"}


def primary(key: Key) -> Key:
    """Just PK and SK, for Get/Delete calls."""
    return {"PK": key["PK"], "SK": key["SK"]}


def push_device(user_id: str, device_id: str) -> Key:
    return {"PK": f"USER#{user_id}", "SK": f"DEVICE#{device_id}"}


# ---- blocking and the personal notebook ----

BEAT_PREFIX = "BEAT#"
BEATSEEN_PREFIX = "BEATSEEN#"
MYBLOCK_PREFIX = "MYBLOCK#"
MYNOTE_PREFIX = "MYNOTE#"


def blocking_beat(show_id: str, beat_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"{BEAT_PREFIX}{beat_id}"}


def blocking_seen(show_id: str, user_id: str, scene_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"{BEATSEEN_PREFIX}{user_id}#{scene_id}"}


def my_blocking_note(show_id: str, user_id: str, note_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"{MYBLOCK_PREFIX}{user_id}#{note_id}"}


def personal_note(show_id: str, user_id: str, note_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"{MYNOTE_PREFIX}{user_id}#{note_id}"}


# ---- Departments and reports -------------------------------------------------------------------------


def show_departments(show_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": "DEPTS"}


def dept_note(show_id: str, note_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"DEPTNOTE#{note_id}"}


def report(show_id: str, report_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"REPORT#{report_id}"}
