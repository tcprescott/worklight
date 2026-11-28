"""Sample data per feature, on top of the company, show and people in seed.py.

Each module here has `seed(ctx, director, users)` and an `ORDER` (lower runs first; default 100), and is
found on its own, so a new feature adds a file and edits nothing shared."""

import importlib
import pkgutil
from types import ModuleType


def modules() -> list[ModuleType]:
    found = [
        importlib.import_module(f"{__name__}.{i.name}")
        for i in pkgutil.iter_modules(__path__)
        if not i.name.startswith("_")
    ]
    return sorted(found, key=lambda m: (getattr(m, "ORDER", 100), m.__name__))
