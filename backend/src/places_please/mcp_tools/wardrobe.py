"""MCP tools for costumes and props (read only)."""

from places_please.mcp_tools import Tools, out
from places_please.services import wardrobe as wardrobe_service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "wardrobe"


def register(t: Tools) -> None:
    ctx, who, scoped = t.ctx, t.who, t.scoped

    @t.tool(
        description="The show's costumes and props: each item with its characters, scenes, status, where it "
        "comes from (stock, bought, built, rented, borrowed), costs, and the show's spend and open deposits. "
        "Read only: changes are made by people with costume or props access in the app."
    )
    def get_costumes_and_props(show_id: str) -> str:
        return out(wardrobe_service.get_tracker(ctx, who().user, scoped(show_id)))
