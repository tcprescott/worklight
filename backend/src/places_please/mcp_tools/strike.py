"""MCP tools for the strike checklist."""

from typing import Any

from places_please.mcp_tools import Tools, out
from places_please.services import strike as strike_service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "strike"


def register(t: Tools) -> None:
    ctx, who, scoped, write = t.ctx, t.who, t.scoped, t.write

    @t.tool(
        description="The show's strike checklist: tasks area by area, who each is assigned to, what's done, "
        "and when the strike call is"
    )
    def get_strike_checklist(show_id: str) -> str:
        return out(strike_service.get_checklist(ctx, who().user, scoped(show_id)))

    @t.tool(
        description="Adds a task to the strike checklist under an area such as Set, Props or Lights, "
        "optionally assigned to crew or staff by user id"
    )
    def add_strike_task(show_id: str, area: str, text: str, assignee_ids: list[str] | None = None) -> str:
        p = write()
        body = strike_service.AddTaskBody(area=area, text=text, assignee_ids=assignee_ids or [])
        return out(strike_service.add_task(ctx, p.user, scoped(show_id), body))

    @t.tool(
        description="Reassigns a strike task (assignee_ids replaces the list; crew and staff only) and/or "
        "marks it done or not done"
    )
    def update_strike_task(
        show_id: str, task_id: str, assignee_ids: list[str] | None = None, done: bool | None = None
    ) -> str:
        p = write()
        fields: dict[str, Any] = {}
        if assignee_ids is not None:
            fields["assigneeIds"] = assignee_ids
        if done is not None:
            fields["done"] = done
        body = strike_service.UpdateTaskBody.model_validate(fields)
        return out(strike_service.update_task(ctx, p.user, scoped(show_id), task_id, body))
