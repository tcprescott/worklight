"""The MCP server's tools, one module per feature.

Each module here has `register(t: Tools)` and is found on its own (see `register_all`), so a new feature adds
a file and edits nothing shared. A module that sets `FEATURE = "<switch>"` has its tools refused for shows
whose company has that switch off (checked in `t.scoped`)."""

import functools
import importlib
import json
import pkgutil
from collections.abc import Callable
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import ValidationError

from places_please.models import Model
from places_please.services import features
from places_please.services.apikeys import KeyPrincipal
from places_please.services.base import Ctx, ServiceError


def out(value: Any) -> str:
    """Tool results as compact JSON, camelCase like the REST API."""
    if isinstance(value, Model):
        data: Any = value.to_item()
    elif isinstance(value, list):
        data = [v.to_item() if isinstance(v, Model) else v for v in value]
    else:
        data = value
    return json.dumps(data, separators=(",", ":"))


class Tools:
    """What a feature's tools need: the tool decorator, the app context, and who is calling."""

    def __init__(
        self,
        mcp: MCPServer[Any],
        ctx: Ctx,
        principal: Callable[[], KeyPrincipal],
        feature: str | None = None,
    ) -> None:
        self.mcp, self.ctx, self._principal = mcp, ctx, principal
        # The feature switch this module's tools need on (its FEATURE), checked on every show id.
        self.feature = feature

    def for_feature(self, feature: str | None) -> "Tools":
        return Tools(self.mcp, self.ctx, self._principal, feature)

    def tool(self, description: str) -> Callable[[Callable[..., str]], Callable[..., str]]:
        """mcp.tool, with service errors and bad input passed to the model as plain messages."""

        def register(fn: Callable[..., str]) -> Callable[..., str]:
            @functools.wraps(fn)
            def wrapped(*args: Any, **kwargs: Any) -> str:
                try:
                    return fn(*args, **kwargs)
                except ServiceError as err:
                    raise ToolError(err.message) from err
                except ValidationError as err:
                    raise ToolError(str(err)) from err

            self.mcp.tool(description=description)(wrapped)
            return fn

        return register

    def who(self) -> KeyPrincipal:
        return self._principal()

    def scoped(self, raw: str) -> str:
        """A show id the caller may use (an API key only reaches its own company's shows)."""
        show = self.who().show(self.ctx, raw)
        if self.feature:
            features.require_theater(self.ctx, show.theater_id, self.feature)
        return show.show_id

    def write(self) -> KeyPrincipal:
        p = self.who()
        p.require_write()
        return p


def register_all(t: Tools) -> None:
    """Adds every module's tools. core goes first so list_shows heads the list."""
    names = sorted(i.name for i in pkgutil.iter_modules(__path__) if not i.name.startswith("_"))
    for name in sorted(names, key=lambda n: n != "core"):
        module = importlib.import_module(f"{__name__}.{name}")
        module.register(t.for_feature(getattr(module, "FEATURE", None)))
