"""REST routes: thin adapters over places_please.services.

Each module here is found on its own (see `modules`), so a new feature adds a file and edits nothing shared.
A module provides:

- `router(ctx, current_user, base="/api") -> APIRouter`: its routes.
- `PUBLIC_API = False` (optional) to keep them out of the API-key REST API under /api/v1.
- `extra_routers(ctx, current_user) -> list[APIRouter]` (optional): routers outside that pattern, such as
  routes with no signed-in user.
"""

import importlib
import pkgutil
from collections.abc import Callable
from types import ModuleType

from places_please.models import User

UserDep = Callable[..., User]


def modules() -> list[ModuleType]:
    """Every route module in this package, by name."""
    found = []
    for info in sorted(pkgutil.iter_modules(__path__), key=lambda i: i.name):
        if info.name.startswith("_"):
            continue
        module = importlib.import_module(f"{__name__}.{info.name}")
        if hasattr(module, "router"):
            found.append(module)
    return found
