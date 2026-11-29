"""MCP tools for shows, people, breakdowns, conflicts, the schedule and the callboard."""

from places_please.mcp_tools import Tools, out
from places_please.services import accounts as accounts_service
from places_please.services import breakdown as breakdown_service
from places_please.services import callboard as callboard_service
from places_please.services import conflicts as conflicts_service
from places_please.services import features
from places_please.services import schedule as schedule_service
from places_please.services import shows as shows_service
from places_please.services import theaters as theaters_service


def register(t: Tools) -> None:
    ctx, who, scoped, write = t.ctx, t.who, t.scoped, t.write

    @t.tool(description="The company's shows with their dates, cast and crew counts, and who's still waiting")
    def list_shows() -> str:
        p = who()
        if p.personal:
            # Only shows whose company has Integrations switched on.
            mine = accounts_service.get_me(ctx, p.user).shows
            theaters = ctx.store.get_theaters(s.show.theater_id for s in mine)
            on = {t.theater_id for t in theaters if features.is_on(t, "integrations")}
            return out([s for s in mine if s.show.theater_id in on])
        return out(theaters_service.get_theater(ctx, p.user, str(p.key.theater_id)).shows)

    @t.tool(
        description="The calls (rehearsals, performances) that need the signed-in person, from today on, "
        "in one show or all of their shows"
    )
    def my_calls(show_id: str | None = None) -> str:
        p = who()
        return out(schedule_service.my_calls(ctx, p.user, scoped(show_id) if show_id else None))

    @t.tool(description="One show's settings: venue, timezone, rehearsal nights, tech week, opening")
    def get_show(show_id: str) -> str:
        return out(shows_service.get_show(ctx, who().user, scoped(show_id)).show)

    @t.tool(
        description="Acts, scenes (length in eighths of a page), characters, their cast, and who is in each"
    )
    def get_breakdown(show_id: str) -> str:
        return out(breakdown_service.get_breakdown(ctx, who().user, scoped(show_id)))

    @t.tool(description="Everyone in a show: role, part or title, department, and whether conflicts are in")
    def list_people(show_id: str) -> str:
        return out(shows_service.list_members(ctx, who().user, scoped(show_id)))

    @t.tool(description="Everyone's weekly and dated conflicts that touch the show's dates")
    def get_conflicts(show_id: str) -> str:
        return out(conflicts_service.show_conflicts(ctx, who().user, scoped(show_id)))

    @t.tool(
        description="Calls from one date to another (at most two months; default this week), with timed "
        "scene blocks and conflict warnings for each block"
    )
    def get_schedule(show_id: str, from_date: str | None = None, to_date: str | None = None) -> str:
        return out(schedule_service.get_schedule(ctx, who().user, scoped(show_id), from_date, to_date))

    @t.tool(description="Every scene ranked for one night: fewest conflicts first, then least rehearsed")
    def suggest_scenes(
        show_id: str, date: str, from_date: str | None = None, to_date: str | None = None
    ) -> str:
        return out(
            schedule_service.suggest_scenes(ctx, who().user, scoped(show_id), date, from_date, to_date)
        )

    @t.tool(description="Adds a scene to the end of a night's call, making the call from the usual hours")
    def add_scene_to_night(show_id: str, date: str, scene_id: str) -> str:
        p = write()
        body = schedule_service.AddSceneBody(scene_id=scene_id)
        return out(schedule_service.add_scene(ctx, p.user, scoped(show_id), date, body))

    @t.tool(
        description="Removes a draft call, or cancels a published one (it goes when the week is published)"
    )
    def delete_call(show_id: str, call_id: str) -> str:
        p = write()
        schedule_service.delete_call(ctx, p.user, scoped(show_id), call_id)
        return out({"deleted": call_id})

    @t.tool(
        description="Publishes every call from one date to another so cast and crew see them, and emails "
        "each "
        "person what changed. Confirm with the user before calling this."
    )
    def publish_schedule(show_id: str, from_date: str, to_date: str) -> str:
        p = write()
        body = schedule_service.PublishBody.model_validate({"from": from_date, "to": to_date})
        return out(schedule_service.publish(ctx, p.user, scoped(show_id), body))

    @t.tool(description="The show's callboard notices, pinned first")
    def get_callboard(show_id: str) -> str:
        return out(callboard_service.get_callboard(ctx, who().user, scoped(show_id)).notices)

    @t.tool(description="Posts a notice to everyone, cast or crew, and emails it. Confirm the wording first.")
    def post_notice(
        show_id: str, title: str, body: str, audience: str = "everyone", pinned: bool = False
    ) -> str:
        p = write()
        notice_body = callboard_service.PostNoticeBody.model_validate(
            {"title": title, "body": body, "audience": audience, "pinned": pinned}
        )
        return out(callboard_service.post_notice(ctx, p.user, scoped(show_id), notice_body))
