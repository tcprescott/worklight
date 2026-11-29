"""The per-feature record files (places_please.records) stay consistent with each other."""

from places_please import keys, records
from places_please.models import Model
from places_please.store import _show_models

# Sort key prefixes load_show reads itself, for the core records.
CORE_SHOW_PREFIXES = [
    keys.MEMBER_PREFIX,
    keys.ACT_PREFIX,
    keys.SCENE_PREFIX,
    keys.CHAR_PREFIX,
    keys.APPEAR_PREFIX,
    keys.CALL_PREFIX,
    keys.CHECKIN_PREFIX,
    keys.NOTICE_PREFIX,
    keys.READ_PREFIX,
]


def _all_models() -> list[type[Model]]:
    records.load_all()
    found: list[type[Model]] = []
    pending: list[type[Model]] = [Model]
    while pending:
        cls = pending.pop()
        pending.extend(cls.__subclasses__())
        found.append(cls)
    return found


def test_show_prefixes_are_unique() -> None:
    owners: dict[str, list[str]] = {}
    for cls in _all_models():
        prefix = cls.__dict__.get("SHOW_PREFIX")
        if prefix:
            owners.setdefault(prefix, []).append(cls.__name__)
    clashes = {p: names for p, names in owners.items() if len(names) > 1}
    assert not clashes, f"two models claim the same show prefix: {clashes}"
    assert not set(owners) & set(CORE_SHOW_PREFIXES)


def test_core_prefixes_are_not_shadowed() -> None:
    """A feature prefix that a core prefix starts (or the reverse) would steal its rows in load_show."""
    for prefix in _show_models():
        for core in CORE_SHOW_PREFIXES:
            assert not prefix.startswith(core) and not core.startswith(prefix), (prefix, core)


def test_feature_records_say_where_they_go() -> None:
    for cls in _all_models():
        if cls.__module__.startswith("places_please.records.") and "ENTITY" in cls.__dict__:
            assert cls.ENTITY, cls.__name__
            assert "db_key" in cls.__dict__, f"{cls.__name__} sets ENTITY but not db_key()"
