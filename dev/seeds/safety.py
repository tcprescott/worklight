"""Emergency contacts, medical notes and minors' pickups."""

from places_please.ids import now_iso
from places_please.models import (
    ApprovedPickup,
    EmergencyContact,
    MedicalNotes,
    SafetyInfo,
    User,
)
from places_please.services.base import Ctx

ORDER = 40


def seed(ctx: Ctx, director: User, users: dict[str, User]) -> None:
    """Emergency contacts for most of the company. Maya has none, so she sees the reminder on show home."""
    if ctx.safety is None:
        return
    now = now_iso()

    def contact(name: str, rel: str, phone: str, guardian: bool = False) -> EmergencyContact:
        return EmergencyContact(name=name, relationship=rel, phone=phone, guardian=guardian)

    infos = {
        "Nao Sato": SafetyInfo(
            user_id="",
            minor=True,
            contacts=[
                contact("Keiko Sato", "Mother", "555-0142", True),
                contact("Ren Sato", "Father", "555-0143", True),
            ],
            pickups=[ApprovedPickup(name="Grace Lin", note="Neighbor, silver minivan")],
            medical=MedicalNotes(allergies="Peanuts. EpiPen in the front pocket of her backpack."),
            updated_at=now,
        ),
        "Omar Farouk": SafetyInfo(
            user_id="",
            minor=True,
            contacts=[contact("Layla Farouk", "Mother", "555-0177", True)],
            updated_at=now,
        ),
        "Rosa Alvarez": SafetyInfo(
            user_id="",
            contacts=[contact("Luis Alvarez", "Spouse", "555-0110")],
            medical=MedicalNotes(conditions="Asthma", medications="Inhaler in her dance bag"),
            updated_at=now,
        ),
    }
    for name in ("Daniel Okafor", "George Haddad", "Elena Rossi", "Kofi Mensah", "Priya Nair", "Lin Park"):
        infos[name] = SafetyInfo(
            user_id="", contacts=[contact("Sam Carter", "Partner", "555-0190")], updated_at=now
        )
    for name, info in infos.items():
        ctx.safety.put(info.model_copy(update={"user_id": users[name].user_id}))
