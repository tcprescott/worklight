"""Per-company feature switches: which optional features a company uses.

The core (scheduling, conflicts, breakdown, reminders, callboard, contacts, attendance, reports, places and
safety) is always on. Each optional feature declares its switch with `register(Toggle(...))` in its own
service module, and its REST module sets `FEATURE = "<name>"` so every route in it is refused while the
switch is off (see app.py). MCP and GraphQL modules set `FEATURE` the same way.

A company stores only the switches its admins have changed (Theater.features), so a feature added later
starts at its own default everywhere. Switching a feature off hides it; its data stays and comes back when
it is switched on again."""

import importlib
import pkgutil
from dataclasses import dataclass
from typing import Literal

from places_please.models import FeatureSwitch, Plan, Show, Theater, User
from places_please.services.base import Ctx, Forbidden, NotFound

Group = Literal["feature", "advanced"]


@dataclass(frozen=True)
class Toggle:
    name: str
    label: str
    hint: str
    default: bool = False
    # "advanced" switches (integrations) are listed apart, below the features.
    group: Group = "feature"
    # Placed by this among its group on the Features page.
    order: int = 50
    # The plans that may use it; None for every plan. A company on another plan sees the switch locked
    # off, e.g. plans=("paid",) for a premium feature.
    plans: tuple[Plan, ...] | None = None

    def available(self, theater: Theater) -> bool:
        return self.plans is None or theater.plan in self.plans


_TOGGLES: dict[str, Toggle] = {}

# Tests turn every feature on unless they are checking the defaults themselves (see tests/conftest.py).
ALL_ON = False


def register(toggle: Toggle) -> str:
    _TOGGLES[toggle.name] = toggle
    return toggle.name


def toggles() -> dict[str, Toggle]:
    """Every declared switch. Imports the service modules first, so all have declared theirs."""
    import places_please.services as package

    for info in pkgutil.iter_modules(package.__path__):
        importlib.import_module(f"{package.__name__}.{info.name}")
    return _TOGGLES


def is_on(theater: Theater, name: str) -> bool:
    toggle = toggles().get(name)
    if toggle is None:
        return True
    if not toggle.available(theater):
        return False
    if ALL_ON:
        return theater.features.get(name, True)
    return theater.features.get(name, toggle.default)


def enabled(theater: Theater) -> list[str]:
    """The names of the switches that are on for this company."""
    return sorted(n for n in toggles() if is_on(theater, n))


class FeatureOff(Forbidden):
    def __init__(self, toggle: Toggle, theater: Theater) -> None:
        if toggle.available(theater):
            super().__init__(
                f"{toggle.label} is switched off for this company. A company admin can turn it on."
            )
        else:
            super().__init__(f"{toggle.label} isn't included in this company's plan.")


def check(theater: Theater, name: str) -> None:
    if not is_on(theater, name):
        raise FeatureOff(toggles()[name], theater)


def require_theater(ctx: Ctx, theater_id: str, name: str) -> Theater:
    theater = ctx.store.get_theater(theater_id)
    if not theater:
        raise NotFound("Theater not found")
    check(theater, name)
    return theater


def require_show(ctx: Ctx, show_id: str, name: str) -> Show:
    show = ctx.store.get_show(show_id)
    if not show:
        raise NotFound("Show not found")
    require_theater(ctx, show.theater_id, name)
    return show


def show_on(ctx: Ctx, show: Show, name: str) -> bool:
    theater = ctx.store.get_theater(show.theater_id)
    return theater is None or is_on(theater, name)


# ---- the Features page ----------------------------------------------------------------------------


def switches(theater: Theater) -> list[FeatureSwitch]:
    found = sorted(toggles().values(), key=lambda t: (t.group != "feature", t.order, t.label))
    return [
        FeatureSwitch(
            name=t.name,
            label=t.label,
            hint=t.hint,
            group=t.group,
            default=t.default,
            on=is_on(theater, t.name),
            available=t.available(theater),
        )
        for t in found
    ]


def get_switches(ctx: Ctx, user: User, theater_id: str) -> list[FeatureSwitch]:
    from places_please.services.theaters import admin_theater

    return switches(admin_theater(ctx, user, theater_id))


def set_switches(ctx: Ctx, user: User, theater_id: str, wanted: dict[str, bool]) -> list[FeatureSwitch]:
    """Turns switches on or off. Only company admins can, and only switches that exist."""
    from places_please.services.base import Invalid
    from places_please.services.theaters import admin_theater

    theater = admin_theater(ctx, user, theater_id)
    known = toggles()
    for name, on in wanted.items():
        if name not in known:
            raise Invalid(f"There's no feature called {name}")
        if on and not known[name].available(theater):
            raise Forbidden(f"{known[name].label} isn't included in this company's plan.")
    changed = {**theater.features, **wanted}
    ctx.store.set_theater_features(theater_id, changed)
    return switches(theater.model_copy(update={"features": changed}))
