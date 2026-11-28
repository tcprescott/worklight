"""Auditions: The Music Man is next, with sign-ups open for Saturday Dec 12 and a few people signed up."""

from places_please.ids import now_iso
from places_please.models import Character, Membership, RehearsalSlot, Show, User
from places_please.services import auditions
from places_please.services.base import Ctx

ORDER = 50

PARTS = ["Harold Hill", "Marian Paroo", "Mrs. Paroo", "Winthrop", "Amaryllis", "Ensemble"]


def seed(ctx: Ctx, director: User, users: dict[str, User]) -> None:
    now = now_iso()
    ctx.store.create_show(
        Show(
            show_id="musicman",
            theater_id="maplewood",
            name="The Music Man",
            venue="Main stage",
            timezone="America/Chicago",
            start_date="2027-01-04",
            end_date="2027-03-14",
            tech_start="2027-03-01",
            opening_date="2027-03-05",
            slots=[
                RehearsalSlot(weekday=0, start="19:00", end="22:00"),
                RehearsalSlot(weekday=2, start="19:00", end="22:00"),
                RehearsalSlot(weekday=3, start="19:00", end="22:00"),
            ],
            created_at=now,
        ),
        Membership(
            show_id="musicman",
            theater_id="maplewood",
            user_id=director.user_id,
            role="staff",
            title="Director",
            department="Production",
            joined_at=now,
        ),
    )
    for i, name in enumerate(PARTS, start=1):
        ctx.store.put_character(
            Character(char_id=f"mm-{i}", show_id="musicman", name=name, order=i, ensemble=name == "Ensemble")
        )
    board = auditions.update_setup(
        ctx,
        director,
        "musicman",
        auditions.SetupBody.model_validate(
            {
                "open": True,
                "location": "Community Hall, 210 Elm St",
                "intro": "Prepare 16 bars of a musical theater song. Wear shoes you can move in.",
                "callbackWhen": "Sunday Dec 13, 2 PM, Community Hall",
                "questions": [
                    {
                        "label": "Vocal range",
                        "kind": "one",
                        "required": True,
                        "options": ["Soprano", "Alto", "Tenor", "Baritone/Bass", "Not sure"],
                    },
                    {"label": "Can you tap dance?", "kind": "yesno"},
                    {"label": "Recent shows or training", "kind": "paragraph"},
                ],
            }
        ),
    )
    auditions.add_slots(
        ctx,
        director,
        "musicman",
        auditions.AddSlotsBody(date="2026-12-12", start="10:00", count=6, every_minutes=30, capacity=4),
    )
    board = auditions.get_board(ctx, director, "musicman")
    token = board.link.split("/audition/")[1]
    vocal, tap, _ = (q.question_id for q in board.questions)
    slots = [s.slot_id for s in board.slots]
    people = [
        ("Nora Hale", "nora@example.org", ["mm-2"], ["2027-01-06"], "Soprano", "No", 0, None),
        ("Eli Brandt", "eli@example.org", ["mm-1"], [], "Baritone/Bass", "Yes", 0, None),
        ("Ava Kim", "ava.kim@example.org", ["mm-5", "mm-6"], [], "Soprano", "Yes", 0, 14),
        (
            "Paul Ruiz",
            "paul@example.org",
            [],
            ["2027-01-11", "2027-01-13", "2027-01-14"],
            "Tenor",
            "No",
            1,
            None,
        ),
        ("Dana Moss", "dmoss@example.org", ["mm-3", "mm-2"], ["2027-02-10"], "Alto", "No", 1, None),
    ]
    for name, email, parts, conflicts, voice, taps, slot, age in people:
        body = {
            "name": name,
            "email": email,
            "charIds": parts,
            "anyRole": not parts,
            "conflictDates": conflicts,
            "answers": {vocal: [voice], tap: [taps]},
            "slotId": slots[slot],
        }
        if age:
            body |= {"minor": True, "age": age, "guardianName": "Jin Kim", "guardianPhone": "515-555-0142"}
        auditions.sign_up(ctx, token, auditions.SignupBody.model_validate(body))
