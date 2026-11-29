"""What a show member may do beyond their role, as one list of names on their membership.

Each feature declares the access it adds with `register(AccessGrant(...))` in its own service module
(e.g. line notes adds "notes", costumes adds "costumes" and "props"). The member list and the edit dialog
read them from here, so a new kind of access is one declaration in its own feature."""

import importlib
import pkgutil
from collections.abc import Callable
from dataclasses import dataclass

from places_please.models import AccessOption, Membership, ShowRole, User
from places_please.services.base import Ctx, Forbidden, Invalid, ShowAccess


@dataclass(frozen=True)
class AccessGrant:
    name: str
    label: str
    hint: str
    # The roles that can hold it (None: any). Someone moved to another role loses it.
    roles: tuple[ShowRole, ...] | None = None
    role_error: str = "That person's role can't have this access"
    # Shown as a tick in the People edit dialog, or managed on the feature's own page.
    in_member_dialog: bool = True
    # Extra check on who may turn it on or off, beyond being able to manage people.
    may_change: Callable[[Ctx, ShowAccess, User], bool] | None = None
    forbidden: str = "You can't change this access"
    # The company feature switch it belongs to (see services/features.py); hidden while that is off.
    feature: str | None = None

    def fits(self, role: ShowRole) -> bool:
        return self.roles is None or role in self.roles


_GRANTS: dict[str, AccessGrant] = {}


def register(grant: AccessGrant) -> AccessGrant:
    _GRANTS[grant.name] = grant
    return grant


def grants() -> dict[str, AccessGrant]:
    """Every declared kind of access. Imports the service modules first, so all have declared theirs."""
    import places_please.services as package

    for info in pkgutil.iter_modules(package.__path__):
        importlib.import_module(f"{package.__name__}.{info.name}")
    return _GRANTS


def options(enabled: list[str] | None = None) -> list[AccessOption]:
    """The ticks for the People edit dialog; pass the company's switched-on features to leave out the rest."""
    return [
        AccessOption(name=g.name, label=g.label, hint=g.hint, roles=list(g.roles) if g.roles else None)
        for g in grants().values()
        if g.in_member_dialog and (enabled is None or g.feature is None or g.feature in enabled)
    ]


def change(
    ctx: Ctx, access: ShowAccess, user: User, membership: Membership, role: ShowRole, wanted: dict[str, bool]
) -> list[str]:
    """The member's access after turning `wanted` on or off and moving them to `role`."""
    known = grants()
    current = set(membership.access)
    for name, on in wanted.items():
        grant = known.get(name)
        if not grant:
            raise Invalid(f"There's no access called {name}")
        if on == (name in current):
            continue
        if grant.may_change and not grant.may_change(ctx, access, user):
            raise Forbidden(grant.forbidden)
        if on and not grant.fits(role):
            raise Invalid(grant.role_error)
        if on:
            current.add(name)
        else:
            current.discard(name)
    # Moving someone to another role ends access that role can't have.
    return sorted(n for n in current if n not in known or known[n].fits(role))
