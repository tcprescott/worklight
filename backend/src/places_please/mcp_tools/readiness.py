"""MCP tools for scene readiness, milestones and rehearsal goals."""

from places_please.mcp_tools import Tools, out
from places_please.services import readiness as service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "readiness"


def register(t: Tools) -> None:
    ctx, who, scoped, write = t.ctx, t.who, t.scoped, t.write

    @t.tool(
        description="The show's scene readiness board: its checklist items (e.g. Blocked, Off-book, Music, "
        "Polished), each scene's ticked and not-needed items, off-book dates, and milestones with progress"
    )
    def get_readiness_board(show_id: str) -> str:
        return out(service.get_board(ctx, who().user, scoped(show_id)))

    @t.tool(
        description="Ticks a checklist item for a scene on the readiness board (state done), clears it "
        "(todo), or marks it not needed for that scene (not_needed). item_id comes from the board's items"
    )
    def set_scene_readiness(show_id: str, scene_id: str, item_id: str, state: str) -> str:
        p = write()
        body = service.ReadinessMarkBody.model_validate({"state": state})
        return out(service.set_mark(ctx, p.user, scoped(show_id), scene_id, item_id, body))

    @t.tool(
        description="Adds a milestone with a due date, e.g. 'Act 1 off-book'. To track scenes, give the "
        "checklist item_id (e.g. offbook) plus act_ids and/or scene_ids; off-book milestones set scenes' "
        "off-book dates"
    )
    def add_milestone(
        show_id: str,
        title: str,
        date: str,
        item_id: str | None = None,
        act_ids: list[str] | None = None,
        scene_ids: list[str] | None = None,
    ) -> str:
        p = write()
        body = service.MilestoneBody(
            title=title, date=date, item_id=item_id, act_ids=act_ids or [], scene_ids=scene_ids or []
        )
        return out(service.create_milestone(ctx, p.user, scoped(show_id), body))

    @t.tool(description="The goals set for one rehearsal call, and which are done")
    def get_call_goals(show_id: str, call_id: str) -> str:
        return out(service.get_goals(ctx, who().user, scoped(show_id), call_id))

    @t.tool(
        description="Adds a goal to a rehearsal call, e.g. 'Block 2.2'. Give scene_id and item_id to have "
        "ticking the goal tick that scene's item on the readiness board"
    )
    def add_call_goal(
        show_id: str,
        call_id: str,
        text: str,
        scene_id: str | None = None,
        item_id: str | None = None,
        milestone_id: str | None = None,
    ) -> str:
        p = write()
        body = service.GoalBody(text=text, scene_id=scene_id, item_id=item_id, milestone_id=milestone_id)
        return out(service.add_goal(ctx, p.user, scoped(show_id), call_id, body))
