"""GraphQL types and fields, one module per feature.

Each module here may define a strawberry `Query` and/or `Mutation` class. They are found on their own and
merged into the schema (see `root_types`), so a new feature adds a file and edits nothing shared."""

import importlib
import pkgutil
from dataclasses import dataclass
from typing import Any

import strawberry
from strawberry.fastapi import BaseContext
from strawberry.tools import merge_types
from strawberry.types import Info

from places_please.models import Model
from places_please.services.apikeys import KeyPrincipal
from places_please.services.base import Ctx


def build[T](cls: type[T], source: Model | dict[str, Any], **extra: Any) -> T:
    """Makes a GraphQL object from a model, taking the fields the GraphQL type declares."""
    data = source.model_dump() if isinstance(source, Model) else source
    names = {f.python_name for f in cls.__strawberry_definition__.fields}  # type: ignore[attr-defined]
    return cls(**{k: v for k, v in {**data, **extra}.items() if k in names})


@dataclass
class GqlContext(BaseContext):
    ctx: Ctx
    principal: KeyPrincipal

    def __post_init__(self) -> None:
        super().__init__()

    def show_id(self, show_id: strawberry.ID | str) -> str:
        return self.principal.show(self.ctx, str(show_id)).show_id


GInfo = Info[GqlContext, None]


def root_types() -> tuple[type, type]:
    """The schema's Query and Mutation, merged from every module (core first)."""
    names = sorted(i.name for i in pkgutil.iter_modules(__path__) if not i.name.startswith("_"))
    modules = [importlib.import_module(f"{__name__}.{n}") for n in sorted(names, key=lambda n: n != "core")]
    queries = tuple(m.Query for m in modules if hasattr(m, "Query"))
    mutations = tuple(m.Mutation for m in modules if hasattr(m, "Mutation"))
    return merge_types("Query", queries), merge_types("Mutation", mutations)
