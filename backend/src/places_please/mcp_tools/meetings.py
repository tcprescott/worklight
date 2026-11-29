"""MCP tools for production meetings (read only for now)."""

from places_please.mcp_tools import Tools, out
from places_please.services import meetings as meeting_service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "meetings"


def register(t: Tools) -> None:
    ctx, who, scoped = t.ctx, t.who, t.scoped

    @t.tool(
        description="The show's production meetings (upcoming and past) and open action items per "
        "department. Staff see every meeting; invited crew see theirs; cast see none"
    )
    def list_production_meetings(show_id: str) -> str:
        return out(meeting_service.get_home(ctx, who().user, scoped(show_id)))

    @t.tool(
        description="One production meeting by its call id: agenda topics, each department's minutes, "
        "action items filed in it and ones still open from earlier, and who's invited"
    )
    def get_production_meeting(show_id: str, call_id: str) -> str:
        return out(meeting_service.get_meeting(ctx, who().user, scoped(show_id), call_id))
