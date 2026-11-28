"""Phone numbers for the contact sheet. Most of the cast share with the show; a few keep theirs to staff."""

from places_please.models import User
from places_please.services.base import Ctx

ORDER = 45

# name -> (phone, who sees it). Nao is a minor, so stays staff only even though she picked "show".
PHONES = {
    "Jordan Reyes": ("555-0101", "show"),
    "Priya Nair": ("555-0102", "show"),
    "Daniel Okafor": ("555-0110", "show"),
    "Rosa Alvarez": ("555-0111", "show"),
    "Tom Byrne": ("555-0112", "staff"),
    "Maya Chen": ("555-0113", "show"),
    "Jay Patel": ("555-0114", "show"),
    "Petra Novak": ("555-0115", "show"),
    "George Haddad": ("555-0116", "staff"),
    "Kofi Mensah": ("555-0117", "show"),
    "Elena Rossi": ("555-0118", "show"),
    "Nao Sato": ("555-0119", "show"),
    "Sam Whitfield": ("555-0120", "show"),
    "Ana Ruiz": ("555-0121", "staff"),
    "Lin Park": ("555-0122", "show"),
}


def seed(ctx: Ctx, director: User, users: dict[str, User]) -> None:
    everyone = {**users, director.name or "": director}
    for name, (phone, share) in PHONES.items():
        user = everyone.get(name)
        if user is None:
            continue
        current = ctx.store.get_user(user.user_id) or user
        ctx.store.put_user(current.model_copy(update={"phone": phone, "share_contact": share}))
