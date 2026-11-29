"""Domain records and API shapes. Fields are camelCase on the wire and in DynamoDB."""

from typing import Annotated, Any, ClassVar, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator
from pydantic.alias_generators import to_camel

Plan = Literal["free", "paid"]
ShowRole = Literal["staff", "cast", "crew"]
TheaterRole = Literal["admin"]
ShowStatus = Literal["active", "archived"]
MemberStatus = Literal["invited", "joined"]
# hard = can't come, soft = would rather not, partial = arrives late or leaves early.
ConflictLevel = Literal["hard", "soft", "partial"]
# A date answer can also say "free", which overrides a weekly rule for that one date.
DateAnswer = Literal["free", "hard", "soft", "partial"]


class Model(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, extra="ignore")

    # Records kept under a show (PK SHOW#<showId>) set the sort key prefix they're stored with, and
    # store.load_show then hands them out with part.of(TheModel): no shared list to add to.
    SHOW_PREFIX: ClassVar[str | None] = None
    # A record a feature stores with the store's generic get/put/delete/query (see records/): the
    # "entity" attribute it's written with, and its key.
    ENTITY: ClassVar[str] = ""

    def db_key(self) -> dict[str, str]:
        raise NotImplementedError(f"{type(self).__name__} doesn't say where it's stored")

    def to_item(self) -> dict[str, object]:
        """The record as stored in DynamoDB (and sent to the browser): camelCase, no empty fields."""
        return self.model_dump(by_alias=True, exclude_none=True)


class Theater(Model):
    theater_id: str
    name: str
    plan: Plan
    created_at: str


class RehearsalSlot(Model):
    """A usual rehearsal night: weekday 0 = Monday ... 6 = Sunday, times as HH:MM in the show's timezone."""

    weekday: int = Field(ge=0, le=6)
    start: str
    end: str


class Show(Model):
    show_id: str
    theater_id: str
    name: str
    venue: str | None = None
    address: str | None = None
    # IANA timezone, e.g. "America/Chicago". Every call time is shown in this zone.
    timezone: str
    # First rehearsal and closing performance, YYYY-MM-DD.
    start_date: str
    end_date: str
    # Usual rehearsal nights. Dates are generated from these between startDate and the day before tech.
    slots: list[RehearsalSlot] = []
    # Generated rehearsal dates the director skipped (holidays and the like).
    skipped_dates: list[str] = []
    off_book_date: str | None = None
    # First day of tech week, and opening night. Tech through closing is "no conflicts allowed".
    tech_start: str | None = None
    opening_date: str | None = None
    # Minutes of rehearsal per script page; scene times come from this unless a scene overrides it.
    minutes_per_page: float = 8
    conflict_deadline: str | None = None
    # Where the rehearsal room is, saved by staff standing in it. "I'm here" check-ins are compared to it.
    venue_lat: float | None = None
    venue_lng: float | None = None
    status: ShowStatus = "active"
    archived_at: str | None = None
    created_at: str


class Membership(Model):
    show_id: str
    theater_id: str
    user_id: str
    role: ShowRole
    # Free text such as "Director", "Stage manager", "Lights".
    title: str | None = None
    # Crew and staff are grouped by department, e.g. "Stage management", "Costumes".
    department: str | None = None
    # Invited people are members from the moment they're invited, so they can be cast before they join.
    status: MemberStatus = "joined"
    invite_token: str | None = None
    invited_at: str | None = None
    joined_at: str | None = None
    # When the person last pressed Send on their conflicts for this show.
    conflicts_submitted_at: str | None = None
    # What they may do beyond their role, by name: each feature declares its own (see
    # services.member_access), e.g. "notes" (crew who take line notes), "costumes", "props", "medical".
    access: list[str] = []

    @model_validator(mode="before")
    @classmethod
    def _fold_old_flags(cls, data: Any) -> Any:
        """Memberships saved before the access list had a yes/no field per kind of access."""
        if not isinstance(data, dict):
            return data
        names = [name for key, name in _OLD_ACCESS_FLAGS.items() if data.get(key)]
        if not names:
            return data
        return {**data, "access": sorted({*(data.get("access") or []), *names})}

    def has(self, name: str) -> bool:
        return name in self.access


_OLD_ACCESS_FLAGS = {
    "medicalAccess": "medical",
    "noteTaker": "notes",
    "costumeAccess": "costumes",
    "propsAccess": "props",
    "medical_access": "medical",
    "note_taker": "notes",
    "costume_access": "costumes",
    "props_access": "props",
}


class NotifyPrefs(Model):
    """What a person wants sent to them, by email and by push. Calendar feeds and the app are always on."""

    # The day before each call.
    email_reminders: bool = True
    # When a published call of theirs is added, moved, changed or cancelled.
    change_emails: bool = True
    # New notices on the callboard.
    notice_emails: bool = True
    # The same three, as push notifications to each device the person turned push on for.
    push_reminders: bool = True
    push_changes: bool = True
    push_notices: bool = True
    # Rehearsal and performance reports (staff and crew only).
    report_emails: bool = True
    push_reports: bool = True


# webpush = a browser subscription. A native app later adds its own kind (and a sender for it).
PushKind = Literal["webpush"]


class PushDevice(Model):
    """One phone or computer that gets push notifications for a person."""

    device_id: str
    user_id: str
    kind: PushKind
    # Web push: the subscription's endpoint on the browser vendor's push service, and its two keys.
    endpoint: str
    p256dh: str
    auth: str
    # Shown in settings, e.g. "Chrome on Android".
    label: str | None = None
    created_at: str
    last_sent_at: str | None = None


class PushDeviceView(Model):
    device_id: str
    kind: PushKind
    label: str | None = None
    created_at: str
    last_sent_at: str | None = None


ContactSharing = Literal["staff", "show"]


class User(Model):
    user_id: str
    email: str
    name: str | None = None
    created_at: str
    prefs: NotifyPrefs = NotifyPrefs()
    # Whether the web app reports which screens and features this person uses (usage telemetry).
    analytics: bool = True
    # Secret part of the person's calendar feed URL.
    calendar_token: str | None = None
    # Contact sheet: their phone, and who in their shows sees it and their email. Staff always do;
    # "show" also shares with the cast and crew. Minors are staff only whatever this says.
    phone: str | None = None
    share_contact: ContactSharing = "staff"


class Invite(Model):
    token: str
    show_id: str
    theater_id: str
    user_id: str
    email: str
    invited_by: str
    created_at: str
    # Epoch seconds; DynamoDB TTL removes the item after this.
    expires_at: int


class MagicLinkRecord(Model):
    email: str
    code_hash: str
    created_at: int
    expires_at: int


# ---- Script breakdown ----------------------------------------------------------------------------


class Act(Model):
    act_id: str
    show_id: str
    name: str
    order: int


class Scene(Model):
    scene_id: str
    show_id: str
    act_id: str
    # Short label shown on cards, e.g. "1.2" or "Opening number".
    number: str
    name: str
    order: int
    # Length in eighths of a page, the way stage managers count ("4 3/8" = 35).
    eighths: int = 0
    # Rehearsal minutes for big dance or fight numbers; otherwise it comes from the page count.
    minutes_override: int | None = None


class Character(Model):
    char_id: str
    show_id: str
    name: str
    order: int
    # The people playing this part. Several for double casting, none until cast.
    cast_user_ids: list[str] = []
    # A group like "Fairies": called as one, the cast list holds everyone in it.
    ensemble: bool = False


class Appearance(Model):
    show_id: str
    scene_id: str
    char_id: str


class Breakdown(Model):
    acts: list[Act]
    scenes: list[Scene]
    characters: list[Character]
    appearances: list[Appearance]


# ---- Conflicts ---------------------------------------------------------------------------------


class WeeklyConflict(Model):
    """A usual-week rule, e.g. "never Tuesdays" or "late on Wednesdays". One per weekday."""

    user_id: str
    weekday: int = Field(ge=0, le=6)
    level: ConflictLevel
    # For partial: arrival and/or leaving time, HH:MM.
    arrive: str | None = None
    leave: str | None = None
    note: str | None = None
    updated_at: str


class DateConflict(Model):
    """An answer for one date. It wins over a weekly rule for that date."""

    user_id: str
    date: str
    level: DateAnswer
    arrive: str | None = None
    leave: str | None = None
    note: str | None = None
    updated_at: str


class MyConflicts(Model):
    weekly: list[WeeklyConflict]
    dates: list[DateConflict]


# ---- Scheduling ----------------------------------------------------------------------------------

CallType = Literal[
    "rehearsal",
    "music",
    "choreography",
    "run",
    "tech",
    "dress",
    "performance",
    "strike",
    "fitting",
    "meeting",
]
CallStatus = Literal["draft", "published"]
# Who a call covers besides the people in its scenes.
CallGroup = Literal["everyone", "cast", "crew"]
CheckInStatus = Literal["on_time", "late", "absent"]
AbsenceKind = Literal["absent", "late", "leave_early"]
# "confirmed": the phone was near the venue. "unknown": it couldn't or wouldn't say.
CheckInLocation = Literal["confirmed", "unknown"]


class Block(Model):
    """A timed slice of a call: these scenes (or a label like "Warm-up"), from start for minutes."""

    block_id: str
    # Leave out to start when the block before it ends (the first starts with the call).
    start: str | None = None
    minutes: int
    scene_ids: list[str] = []
    label: str | None = None
    # People called for this block on top of the scenes' cast.
    user_ids: list[str] = []


class CallContent(Model):
    """What a call is. Staff edit a working copy; cast and crew see the copy as of the last publish."""

    date: str
    start: str
    end: str
    type: CallType = "rehearsal"
    title: str | None = None
    location: str | None = None
    bring: str | None = None
    note: str | None = None
    blocks: list[Block] = []
    # Everyone, all cast or all crew, for tech, dress and performances.
    groups: list[CallGroup] = []
    # Departments called (e.g. "Costumes"), for tech calls by department.
    departments: list[str] = []
    # Extra people called for the whole call.
    user_ids: list[str] = []
    # Tech, dress and performances call crew at a different time from cast.
    crew_start: str | None = None
    cancelled: bool = False


class Call(CallContent):
    call_id: str
    show_id: str
    theater_id: str
    status: CallStatus = "draft"
    # Bumped on every publish that changes the call, for calendar updates (ICS SEQUENCE).
    sequence: int = 0
    published: CallContent | None = None
    published_at: str | None = None
    # When the day-before reminder went out.
    reminded_at: str | None = None
    updated_at: str
    created_at: str


class CheckIn(Model):
    """One person on one day they're called: what they told us ahead of time, and whether they came."""

    show_id: str
    date: str
    user_id: str
    # Unset until they arrive or staff mark them.
    status: CheckInStatus | None = None
    arrived_at: str | None = None
    by_self: bool = False
    # Set when they checked themselves in: did their phone place them at the venue?
    location: CheckInLocation | None = None
    # What they told stage management ahead of time: can't come, late (arriving by report_time),
    # or leaving early (at report_time).
    report: AbsenceKind | None = None
    report_time: str | None = None
    reported_at: str | None = None
    # Only staff see the reason.
    note: str | None = None
    # Staff tapped "Got it" on the report.
    seen_by: str | None = None
    seen_at: str | None = None
    updated_at: str


# ---- Line notes ----------------------------------------------------------------------------------

# Dropped a line, paraphrased it, added words, called for line, jumped a cue, came in late, anything else.
LineNoteKind = Literal["dropped", "paraphrase", "added", "called", "jumped", "late", "other"]


class LineNoteSet(Model):
    """The line notes from one run or rehearsal. Drafts until staff release them to the actors."""

    SHOW_PREFIX = "NOTESET#"

    set_id: str
    show_id: str
    date: str
    # e.g. "Run of Act III".
    title: str
    call_id: str | None = None
    created_by: str
    created_at: str
    updated_at: str
    released_at: str | None = None
    released_by: str | None = None


class LineNote(Model):
    """One note for one actor. Only that actor (and staff and note-takers) ever see it."""

    SHOW_PREFIX = "LINENOTE#"

    note_id: str
    show_id: str
    set_id: str
    actor_id: str
    # The part it's about, when the actor plays more than one (or to label it).
    char_id: str | None = None
    kind: LineNoteKind
    # Script page as printed, e.g. "42" or "42a".
    page: str | None = None
    scene_id: str | None = None
    # What the script says, and what the actor said instead.
    script_text: str | None = None
    said_text: str | None = None
    comment: str | None = None
    created_by: str
    created_at: str
    updated_at: str


class LineNoteRead(Model):
    """When an actor first opened their notes from a set."""

    SHOW_PREFIX = "NOTEREAD#"

    show_id: str
    set_id: str
    user_id: str
    at: str


# ---- Departments and rehearsal reports ----------------------------------------------------------

DeptNoteStatus = Literal["open", "done"]
# What a department note came from: a stage manager's report, or a production meeting.
DeptNoteSource = Literal["report", "meeting"]
ReportKind = Literal["rehearsal", "performance"]
ReportAttendance = Literal["absent", "late", "left_early"]


class Department(Model):
    """One department of the production team, e.g. Props. Notes are filed under its key."""

    key: str
    name: str
    # The people in it: their notes are pinned for them, and they can mark them done.
    user_ids: list[str] = []


class ShowDepartments(Model):
    """The show's departments in report order. Until staff save a list, a default one is used."""

    SHOW_PREFIX = "DEPTS"

    show_id: str
    departments: list[Department]
    updated_at: str


class DeptNote(Model):
    """One note for one department: one line, one thing to close. Open notes carry forward."""

    SHOW_PREFIX = "DEPTNOTE#"

    note_id: str
    show_id: str
    department: str
    text: str
    status: DeptNoteStatus = "open"
    # Optionally, the person who'll deal with it.
    owner_id: str | None = None
    source: DeptNoteSource
    source_id: str
    # Filed in a report or meeting that hasn't gone out yet: only its writers see it.
    draft: bool = False
    created_by: str
    created_at: str
    updated_at: str
    closed_by: str | None = None
    closed_at: str | None = None


class ReportAttendee(Model):
    user_id: str
    status: ReportAttendance
    # Arrived (late) or left (left early), as HH:MM.
    time: str | None = None


class Report(Model):
    """The stage manager's report on one rehearsal or performance, sent to staff and crew."""

    SHOW_PREFIX = "REPORT#"

    report_id: str
    show_id: str
    kind: ReportKind = "rehearsal"
    date: str
    title: str
    call_id: str | None = None
    # Rehearsals: when it actually started and ended, and what was worked.
    start: str | None = None
    end: str | None = None
    worked: str | None = None
    # Performances.
    house_open: str | None = None
    curtain_up: str | None = None
    intermission_start: str | None = None
    intermission_end: str | None = None
    curtain_down: str | None = None
    house_count: int | None = None
    general: str | None = None
    # Who was absent or late, from attendance. Worked out live while a draft; kept as sent.
    attendance: list[ReportAttendee] | None = None
    created_by: str
    created_at: str
    updated_at: str
    sent_at: str | None = None
    sent_by: str | None = None


# ---- Production meetings -------------------------------------------------------------------------


class Meeting(Model):
    """A production meeting's agenda and minutes. The meeting itself (date, time, who's invited) is a
    call of type "meeting" with the same id; this holds what the call doesn't. Action items are
    department notes (DeptNote with source "meeting")."""

    SHOW_PREFIX = "MEETING#"

    call_id: str
    show_id: str
    # Extra topics before the department roll call.
    topics: list[str] = []
    # What each department reported, by department key.
    minutes: dict[str, str] = {}
    # When the notes were last emailed to the people invited.
    published_at: str | None = None
    published_by: str | None = None
    updated_at: str


# ---- Costumes and props --------------------------------------------------------------------------

ItemKind = Literal["costume", "prop"]
# needed = still to find, pulled = found (from stock, a rental...), building = being made or altered.
ItemStatus = Literal["needed", "pulled", "building", "ready"]
# Where it comes from. "actor" means the actor's own clothes or things.
ItemSource = Literal["stock", "bought", "built", "rented", "borrowed", "actor"]


class ShowItem(Model):
    """One costume piece or prop a show needs, who wears or uses it, and in which scenes."""

    SHOW_PREFIX = "ITEM#"

    item_id: str
    show_id: str
    theater_id: str
    kind: ItemKind
    name: str
    # The characters it's for. None for things nobody in particular carries (set dressing and the like).
    char_ids: list[str] = []
    scene_ids: list[str] = []
    status: ItemStatus = "needed"
    source: ItemSource | None = None
    # Pulled from the company's stock.
    stock_item_id: str | None = None
    # Rented or borrowed: from whom, how to reach them, and when it has to go back.
    lender: str | None = None
    lender_contact: str | None = None
    due_back: str | None = None
    # Back with its lender (or in company stock) after the show.
    returned_at: str | None = None
    # Money in cents: what it cost to buy or build, the rental fee, and any deposit paid.
    cost_cents: int | None = None
    rental_fee_cents: int | None = None
    deposit_cents: int | None = None
    deposit_back_at: str | None = None
    notes: str | None = None
    photo_ids: list[str] = []
    created_at: str
    updated_at: str


class StockItem(Model):
    """Something the company owns and keeps between shows."""

    item_id: str
    theater_id: str
    kind: ItemKind
    name: str
    # e.g. "Dresses", "Hats", "Hand props".
    category: str | None = None
    size: str | None = None
    # Where it's kept, e.g. "Bin 14" or "Loft, left rack".
    location: str | None = None
    notes: str | None = None
    photo_ids: list[str] = []
    # Pulled for this show (and its item there) until it's back.
    in_show_id: str | None = None
    in_show_item_id: str | None = None
    created_at: str
    updated_at: str


class Keeper(Model):
    """Someone who looks after the company's costume and/or prop stock, named by a company admin."""

    theater_id: str
    user_id: str
    costumes: bool = False
    props: bool = False


class Measurements(Model):
    """A person's sizes and body measurements. They follow the person from show to show.

    Lengths are inches. Numbers 1 to 16 match the usual measurement sheet's diagram."""

    user_id: str
    height: str | None = None
    weight: str | None = None
    shoe: str | None = None
    suit_dress: str | None = None
    shirt: str | None = None
    trouser: str | None = None
    bra: str | None = None
    hat: str | None = None
    head: float | None = None  # 1
    neck: float | None = None  # 2 base of neck
    chest: float | None = None  # 3 chest or bust
    underbust: float | None = None  # 4 ribcage or underbust
    waist: float | None = None  # 5
    hip: float | None = None  # 6 at the fullest point
    below_knee: float | None = None  # 7
    inseam: float | None = None  # 8 inseam to floor
    outseam: float | None = None  # 9 outseam to floor
    nape_to_waist: float | None = None  # 10
    nape_to_floor: float | None = None  # 11
    nape_to_shoulder: float | None = None  # 12 centre back nape to shoulder
    to_elbow: float | None = None  # 13
    to_wrist: float | None = None  # 14
    across_shoulders: float | None = None  # 15 back shoulder seams
    waist_to_floor: float | None = None  # 16
    # Allergies (wool, detergent, dyes), piercings, tattoos, anything else the costume team should know.
    notes: str | None = None
    updated_at: str | None = None
    updated_by: str | None = None


class CostumeNeeds(Model):
    """For one person in one show: costume, hair and accessory needs, with idea pictures."""

    show_id: str
    user_id: str
    needs: str | None = None
    photo_ids: list[str] = []
    updated_at: str


# ---- Callboard -----------------------------------------------------------------------------------

# custom: the people in Notice.recipients, picked by staff (e.g. everyone called for one call).
NoticeAudience = Literal["everyone", "cast", "crew", "custom"]


class Notice(Model):
    notice_id: str
    show_id: str
    theater_id: str
    title: str
    body: str
    audience: NoticeAudience = "everyone"
    # For a custom audience: who it's for, and how staff described them ("Called Thu 7 PM").
    recipients: list[str] = []
    audience_label: str | None = None
    # False for a message sent by email and push only: cast and crew don't see it on the board.
    on_board: bool = True
    pinned: bool = False
    author_id: str
    created_at: str
    updated_at: str


class NoticeRead(Model):
    show_id: str
    notice_id: str
    user_id: str
    at: str


# ---- API keys --------------------------------------------------------------------------------------

ApiKeyScope = Literal["read", "write"]
# company: made by a company admin, acts as them across the company.
# connection: an app (such as Claude) someone signed in to with their Places, Please account; acts as them.
ApiKeyKind = Literal["company", "connection"]


class ApiKey(Model):
    """A key for the public REST, GraphQL and MCP APIs. It acts as the person who made it."""

    key_id: str
    kind: ApiKeyKind = "company"
    # Company keys only; a connection reaches every show its person is in.
    theater_id: str | None = None
    name: str
    scope: ApiKeyScope = "read"
    # The first characters of the secret, so people can tell keys apart. The secret itself is never stored.
    prefix: str
    created_by: str
    created_at: str
    last_used_at: str | None = None


class ApiKeyRecord(ApiKey):
    # SHA-256 of the secret, to find the key from a request and to delete its lookup item. For a connection,
    # the secret is its current refresh token.
    secret_hash: str


class OAuthClient(Model):
    """An app that registered itself to sign people in (OAuth dynamic client registration)."""

    client_id: str
    client_name: str
    redirect_uris: list[str]
    created_at: str


class OAuthCode(Model):
    """A one-time authorization code, waiting to be swapped for tokens. Expires in minutes."""

    code_hash: str
    client_id: str
    user_id: str
    redirect_uri: str
    code_challenge: str
    expires_at: int


class OAuthToken(Model):
    """A short-lived access token for a connection. Only its hash is stored."""

    token_hash: str
    user_id: str
    key_id: str
    expires_at: int


# ---- API shapes --------------------------------------------------------------------------------


class MyShow(Model):
    show: Show
    theater_name: str
    role: ShowRole
    title: str | None = None
    status: MemberStatus = "joined"
    conflicts_submitted_at: str | None = None
    # My own access on the show beyond my role (see Membership.access).
    access: list[str] = []


class MyTheater(Model):
    theater: Theater
    role: TheaterRole


class MyKeeper(Model):
    """A company whose costume or prop stock I look after."""

    theater_id: str
    theater_name: str
    costumes: bool
    props: bool


class Me(Model):
    """What the signed-in user sees on their home page."""

    user: User
    theaters: list[MyTheater]
    shows: list[MyShow]
    keeps: list[MyKeeper] = []


class ShowView(Model):
    show: Show
    theater_name: str
    role: ShowRole
    title: str | None = None
    # True for company admins who aren't in the show themselves.
    via_admin: bool = False
    # My own access on the show beyond my role (see Membership.access).
    access: list[str] = []
    # For people who manage the show's people: the kinds of access they can tick for someone.
    access_options: list["AccessOption"] | None = None


class AccessOption(Model):
    """A kind of access a feature adds, as the People edit dialog shows it."""

    name: str
    label: str
    hint: str
    # The roles that can have it; None for any.
    roles: list[ShowRole] | None = None


class Member(Model):
    user_id: str
    name: str | None = None
    # Only staff see email addresses.
    email: str | None = None
    role: ShowRole
    title: str | None = None
    department: str | None = None
    status: MemberStatus
    conflicts_submitted_at: str | None = None
    # Only staff see this: what they may do beyond their role (see Membership.access).
    access: list[str] | None = None


class InviteSent(Model):
    user_id: str
    email: str
    role: ShowRole
    title: str | None = None
    expires_at: int


class InviteAccepted(Model):
    show_id: str
    role: ShowRole


class InvitePreview(Model):
    """What the sign-in page shows for an invite link, before anyone signs in."""

    email: str
    show_name: str
    theater_name: str
    inviter_name: str
    role: ShowRole
    # e.g. "Hermia", or the person's title for staff and crew.
    part: str | None = None


class MemberConflicts(Model):
    user_id: str
    weekly: list[WeeklyConflict]
    dates: list[DateConflict]


class Admin(Model):
    user_id: str
    name: str | None = None
    email: str
    title: str | None = None


class ShowSummary(Model):
    show: Show
    staff: list[Member]
    cast_count: int
    crew_count: int
    # Members who haven't sent their conflicts yet (invited or joined).
    waiting_count: int
    # Absence reports for today or later that no staff member has said "Got it" to.
    unseen_reports: int = 0


class TheaterView(Model):
    theater: Theater
    admins: list[Admin]
    shows: list[ShowSummary]


# ---- Safety info ---------------------------------------------------------------------------------
# Kept in a table of its own (see SafetyStore), never in the main table, so its IAM grant and backups are
# separate. It belongs to the person across shows; staff of a show the person is in can read it only
# while that show is active, and every read is logged for the person to see.


class EmergencyContact(Model):
    name: str
    # e.g. "Mother", "Spouse", "Roommate".
    relationship: str | None = None
    phone: str
    alt_phone: str | None = None
    # A parent or legal guardian of a minor.
    guardian: bool = False


class ApprovedPickup(Model):
    """An adult a minor may leave rehearsal with."""

    name: str
    # e.g. "Neighbor, silver minivan".
    note: str | None = None


class MedicalNotes(Model):
    allergies: str | None = None
    conditions: str | None = None
    medications: str | None = None
    # Anything else staff should know in an emergency.
    other: str | None = None

    def is_empty(self) -> bool:
        return not any((self.allergies, self.conditions, self.medications, self.other))


class SafetyInfo(Model):
    user_id: str
    minor: bool = False
    contacts: list[EmergencyContact] = []
    # Only used when minor is set.
    pickups: list[ApprovedPickup] = []
    medical: MedicalNotes | None = None
    updated_at: str


SafetyView = Literal["contacts", "medical"]


class SafetyAccess(Model):
    """One staff member looking at one person's safety info, at most one entry per kind per day."""

    user_id: str
    viewer_id: str
    viewer_name: str | None = None
    viewer_title: str | None = None
    show_id: str
    show_name: str
    view: SafetyView
    # Last time that day.
    at: str
    # Epoch seconds; the log is kept for a year.
    expires_at: int


class SafetyAccessView(Model):
    viewer_name: str | None = None
    viewer_title: str | None = None
    show_name: str
    view: SafetyView
    at: str


class MemberSafety(Model):
    """A row on a show's Safety page. Medical notes are fetched one person at a time."""

    user_id: str
    name: str | None = None
    role: ShowRole
    title: str | None = None
    minor: bool = False
    contacts: list[EmergencyContact] = []
    pickups: list[ApprovedPickup] = []
    # Whether the person has medical notes on file. Shown to every staff member, so they know to ask.
    has_medical: bool = False


class ShowSafety(Model):
    members: list[MemberSafety]
    # Whether the caller may open medical notes on this show.
    medical_access: bool


class MemberMedical(Model):
    user_id: str
    name: str | None = None
    medical: MedicalNotes | None = None


# ---- Blocking ------------------------------------------------------------------------------------

# Positions on the stage diagram are percentages: x 0 = stage right edge ... 100 = stage left edge as the
# house sees it (left to right on screen), y 0 = upstage ... 100 = downstage, with the house below.
StageCoord = Annotated[float, Field(ge=0, le=100)]


class StageMark(Model):
    """Where one character stands at the end of a beat."""

    char_id: str
    x: StageCoord
    y: StageCoord


class StageArrow(Model):
    """A cross drawn on the diagram, usually from a character's last mark to the new one."""

    char_id: str | None = None
    x1: StageCoord
    y1: StageCoord
    x2: StageCoord
    y2: StageCoord


class StagePiece(Model):
    """A set piece or furniture on the diagram (a bench, a door), as a labelled box."""

    label: str = Field(min_length=1, max_length=30)
    x: StageCoord
    y: StageCoord
    w: StageCoord
    h: StageCoord


class BlockingBeat(Model):
    """One moment of movement in a scene: where in the script, the written blocking, and a stage picture.

    The whole company can read it. Only staff change it; a change keeps the text it replaced, so people
    who looked before see what moved."""

    SHOW_PREFIX = "BEAT#"

    beat_id: str
    show_id: str
    scene_id: str
    order: int
    # Script page as printed, e.g. "31" or "31a".
    page: str | None = None
    # The line it happens on.
    cue: str | None = None
    # The blocking in stage shorthand, e.g. "HER X SL to bank, sits".
    text: str
    marks: list[StageMark] = []
    arrows: list[StageArrow] = []
    pieces: list[StagePiece] = []
    photo_ids: list[str] = []
    # Set when the text, cue or stage picture changes after the beat was first written.
    changed_at: str | None = None
    changed_by: str | None = None
    prev_text: str | None = None
    prev_cue: str | None = None
    created_by: str
    created_at: str
    updated_at: str


class BlockingSeen(Model):
    """When a person last opened one scene's blocking, so changes since then can be flagged."""

    SHOW_PREFIX = "BEATSEEN#"

    show_id: str
    scene_id: str
    user_id: str
    at: str


class MyBlockingNote(Model):
    """A person's own blocking note on a scene (or one beat of it). Private until they send it to staff."""

    SHOW_PREFIX = "MYBLOCK#"

    note_id: str
    show_id: str
    user_id: str
    scene_id: str
    beat_id: str | None = None
    page: str | None = None
    text: str
    # Sent to stage management as a suggestion; staff then add it to the blocking or set it aside.
    sent_at: str | None = None
    handled_at: str | None = None
    handled_by: str | None = None
    # "added" or "dismissed".
    handled_as: str | None = None
    created_at: str
    updated_at: str


# ---- Personal notebook ---------------------------------------------------------------------------

# A line the person keeps missing, or anything else from rehearsal they want to remember.
PersonalNoteKind = Literal["line", "rehearsal"]


class PersonalNote(Model):
    """A note a cast or crew member keeps for themselves. Nobody else ever sees it."""

    SHOW_PREFIX = "MYNOTE#"

    note_id: str
    show_id: str
    user_id: str
    # The rehearsal it's from.
    date: str
    kind: PersonalNoteKind
    page: str | None = None
    scene_id: str | None = None
    script_text: str | None = None
    said_text: str | None = None
    comment: str | None = None
    created_at: str
    updated_at: str


# ---- Auditions -----------------------------------------------------------------------------------
# Kept in their own partition (PK AUDITION#<showId>, see audition_store.py), not under the show, so
# auditioners' details never load with the show and expire on their own after it closes.

# short = one line, paragraph = several, yesno, one = pick one, many = pick several.
AuditionQuestionKind = Literal["short", "paragraph", "yesno", "one", "many"]


class AuditionQuestion(Model):
    """A question the director adds to the audition form, under the built-in ones."""

    question_id: str
    label: str
    kind: AuditionQuestionKind
    help: str | None = None
    required: bool = False
    # Choices for "one" and "many".
    options: list[str] = []


class AuditionSetup(Model):
    """A show's audition settings: whether sign-ups are open, the public link, and the form's questions."""

    show_id: str
    theater_id: str
    open: bool = False
    # The public sign-up link is /audition/<linkToken>. Changing it turns the old link off.
    link_token: str
    intro: str | None = None
    location: str | None = None
    questions: list[AuditionQuestion] = []
    # What the callback email says: when and where, and what to prepare.
    callback_when: str | None = None
    callback_note: str | None = None
    cast_posted_at: str | None = None
    created_at: str
    updated_at: str
    expires_at: int | None = None


class AuditionSlot(Model):
    """One audition time people can sign up for."""

    slot_id: str
    show_id: str
    date: str
    start: str
    capacity: int = 1
    location: str | None = None
    expires_at: int | None = None


AuditionerStatus = Literal["signed_up", "cancelled"]


class Auditioner(Model):
    """Someone who signed up to audition (or walked in). No account: they're matched by email when cast."""

    person_id: str
    show_id: str
    name: str
    email: str
    phone: str | None = None
    minor: bool = False
    age: int | None = None
    guardian_name: str | None = None
    guardian_phone: str | None = None
    guardian_email: str | None = None
    # Parts they'd like (breakdown character ids), and whether they'd take any part.
    char_ids: list[str] = []
    any_role: bool = False
    # Rehearsal dates they can't make, from the show's calendar.
    conflict_dates: list[str] = []
    conflict_note: str | None = None
    # Answers to the director's questions, by question id. Single answers are a one-item list.
    answers: dict[str, list[str]] = {}
    slot_id: str | None = None
    walk_in: bool = False
    status: AuditionerStatus = "signed_up"
    checked_in_at: str | None = None
    seen: bool = False
    callback: bool = False
    # Parts to read for at callbacks; empty means "the parts they asked for".
    callback_char_ids: list[str] = []
    callback_sent_at: str | None = None
    cast_char_ids: list[str] = []
    # Set once the cast list is posted and they've been invited to the show.
    invited_user_id: str | None = None
    thanked_at: str | None = None
    # Hash of the token in their "change or cancel" link.
    edit_hash: str
    created_at: str
    updated_at: str
    expires_at: int | None = None


class AuditionNote(Model):
    """One staff member's private note and 0-3 star rating on one auditioner."""

    show_id: str
    person_id: str
    user_id: str
    text: str | None = None
    stars: int = Field(default=0, ge=0, le=3)
    updated_at: str
    expires_at: int | None = None


# ---- Rehearsal goals and scene readiness ---------------------------------------------------------

# The checklist item that off-book deadlines hang off. Every show's checklist has it (it can be renamed).
OFF_BOOK_ITEM = "offbook"
MarkState = Literal["done", "todo", "not_needed"]


class ReadinessItem(Model):
    """One column of a show's readiness checklist, e.g. Blocked, Off-book, Music."""

    item_id: str
    label: str
    # Column heading on the grid, e.g. "Blk".
    short: str


class ReadinessChecklist(Model):
    """The show's checklist columns. Shows that never saved one use the play preset."""

    SHOW_PREFIX = "READYLIST"

    show_id: str
    items: list[ReadinessItem]
    updated_at: str


class SceneReadiness(Model):
    """Which checklist items a scene has ticked, and which it doesn't need (no music in 1.1)."""

    SHOW_PREFIX = "READINESS#"

    show_id: str
    scene_id: str
    done: list[str] = []
    not_needed: list[str] = []
    updated_at: str
    updated_by: str


class Milestone(Model):
    """A dated target for the show, e.g. "Act 1 off-book" or "First stumble-through".

    With an item and scenes (or whole acts), it's met when those scenes have that item ticked. An
    off-book milestone is how scenes get their off-book date."""

    SHOW_PREFIX = "MILESTONE#"

    milestone_id: str
    show_id: str
    title: str
    date: str
    item_id: str | None = None
    # Whole acts (including scenes added to them later) and/or single scenes.
    act_ids: list[str] = []
    scene_ids: list[str] = []
    note: str | None = None
    created_at: str
    updated_at: str


class CallGoal(Model):
    """One goal for one rehearsal, e.g. "Block 2.2". Cast see them on the call once it's published."""

    SHOW_PREFIX = "GOAL#"

    goal_id: str
    show_id: str
    call_id: str
    text: str
    order: int
    # Ticking the goal ticks this scene's item on the readiness board.
    scene_id: str | None = None
    item_id: str | None = None
    # The milestone this goal works toward.
    milestone_id: str | None = None
    done_at: str | None = None
    done_by: str | None = None
    created_at: str
    updated_at: str


# ---- Prompt book ---------------------------------------------------------------------------------

# lx = lights, sq = sound, fly = rail, deck = shifts and other deck cues, spot = follow spots.
CueDept = Literal["lx", "sq", "fly", "deck", "spot", "video", "other"]


class Cue(Model):
    """One cue in the stage manager's prompt book, placed by script page and the line it's called on.

    Cues run in `position` order (script order). Neighbouring cues on the same page and line are called
    together ("GO LX 47 and SQ F")."""

    SHOW_PREFIX = "CUE#"

    cue_id: str
    show_id: str
    dept: CueDept
    # As the SM calls it: "47", "47.5", "F".
    number: str
    # Script page as printed, e.g. "38" or "38a".
    page: str | None = None
    scene_id: str | None = None
    # The standby/GO line or moment, e.g. "…couched in flowers." or "On Titania's exit".
    line: str | None = None
    # What happens, e.g. "Fade to night, 8 count".
    action: str | None = None
    note: str | None = None
    # A scene shift this deck cue calls, from the shifts tracker.
    shift_id: str | None = None
    position: float
    created_at: str
    updated_at: str


# ---- Places calls ---------------------------------------------------------------------------------

PlacesMark = Literal["half", "fifteen", "five", "places"]


class PlacesCallSent(Model):
    mark: PlacesMark
    sent_at: str
    sent_by: str
    # How many people it went to, and how many of them have a phone that got it.
    called: int = 0
    reached: int = 0


class PlacesNight(Model):
    """One performance night's curtain time, the calls stage management sent, and who they nudged."""

    SHOW_PREFIX = "PLACES#"

    show_id: str
    date: str
    curtain: str | None = None
    calls: list[PlacesCallSent] = []
    # user id -> when stage management last sent them "We don't have you signed in".
    nudged: dict[str, str] = {}
    updated_at: str
