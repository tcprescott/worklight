"""MCP at /mcp (stateless Streamable HTTP, JSON responses). Apps sign in with a Worklight account (see
worklight.services.oauth) or send an API key.

Lets an assistant read a company's shows, breakdowns, conflicts and schedule, suggest scenes for a night,
and (with a read and write key) build, publish and announce. Each HTTP request gets its own short-lived
session manager, so nothing has to outlive a Lambda invocation."""

import functools
import json
from collections.abc import Callable
from contextvars import ContextVar
from typing import Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from mcp.server.streamable_http_manager import StreamableHTTPSessionManager
from mcp.server.transport_security import TransportSecuritySettings
from pydantic import ValidationError
from starlette.types import Receive, Scope, Send

from worklight.models import Model
from worklight.services import accounts as accounts_service
from worklight.services import breakdown as breakdown_service
from worklight.services import callboard as callboard_service
from worklight.services import conflicts as conflicts_service
from worklight.services import linenotes as linenotes_service
from worklight.services import schedule as schedule_service
from worklight.services import shows as shows_service
from worklight.services import strike as strike_service
from worklight.services import theaters as theaters_service
from worklight.services import wardrobe as wardrobe_service
from worklight.services.apikeys import KeyPrincipal, principal_for
from worklight.services.base import Ctx, ServiceError

_principal: ContextVar[KeyPrincipal] = ContextVar("worklight_mcp_principal")

INSTRUCTIONS = (
    "Worklight schedules rehearsals for a community theater company. Dates are YYYY-MM-DD and times HH:MM in "
    "the show's timezone. Start with list_shows. When signed in as a person, you can do what they can "
    "do in the app: use my_calls and my_line_notes for an actor's own schedule and notes. Conflicts: hard "
    "means can't come, soft means would rather not, partial means arriving late or leaving early, "
    "elsewhere means another show has called them."
)


def _out(value: Any) -> str:
    """Tool results as compact JSON, camelCase like the REST API."""
    if isinstance(value, Model):
        data: Any = value.to_item()
    elif isinstance(value, list):
        data = [v.to_item() if isinstance(v, Model) else v for v in value]
    else:
        data = value
    return json.dumps(data, separators=(",", ":"))


def build_server(ctx: Ctx) -> MCPServer[Any]:
    mcp: MCPServer[Any] = MCPServer("Worklight", instructions=INSTRUCTIONS, version="1")

    class _Tools:
        """server.tool, with service errors and bad input passed to the model as plain messages."""

        def tool(self, description: str) -> Callable[[Callable[..., str]], Callable[..., str]]:
            def register(fn: Callable[..., str]) -> Callable[..., str]:
                @functools.wraps(fn)
                def wrapped(*args: Any, **kwargs: Any) -> str:
                    try:
                        return fn(*args, **kwargs)
                    except ServiceError as err:
                        raise ToolError(err.message) from err
                    except ValidationError as err:
                        raise ToolError(str(err)) from err

                mcp.tool(description=description)(wrapped)
                return fn

            return register

    server = _Tools()

    def who() -> KeyPrincipal:
        return _principal.get()

    def scoped(raw: str) -> str:
        return who().show(ctx, raw).show_id

    def write() -> KeyPrincipal:
        p = who()
        p.require_write()
        return p

    @server.tool(
        description="The company's shows with their dates, cast and crew counts, and who's still waiting"
    )
    def list_shows() -> str:
        p = who()
        if p.personal:
            return _out(accounts_service.get_me(ctx, p.user).shows)
        return _out(theaters_service.get_theater(ctx, p.user, str(p.key.theater_id)).shows)

    @server.tool(
        description="The calls (rehearsals, performances) that need the signed-in person, from today on, "
        "in one show or all of their shows"
    )
    def my_calls(show_id: str | None = None) -> str:
        p = who()
        return _out(schedule_service.my_calls(ctx, p.user, scoped(show_id) if show_id else None))

    @server.tool(
        description="The signed-in person's own line notes in a show: every released set, newest first, "
        "with each note's page, what the script says and what they said. Good for running lines with them."
    )
    def my_line_notes(show_id: str) -> str:
        return _out(linenotes_service.my_notes(ctx, who().user, scoped(show_id)))

    @server.tool(description="One show's settings: venue, timezone, rehearsal nights, tech week, opening")
    def get_show(show_id: str) -> str:
        return _out(shows_service.get_show(ctx, who().user, scoped(show_id)).show)

    @server.tool(
        description="Acts, scenes (length in eighths of a page), characters, their cast, and who is in each"
    )
    def get_breakdown(show_id: str) -> str:
        return _out(breakdown_service.get_breakdown(ctx, who().user, scoped(show_id)))

    @server.tool(
        description="Everyone in a show: role, part or title, department, and whether conflicts are in"
    )
    def list_people(show_id: str) -> str:
        return _out(shows_service.list_members(ctx, who().user, scoped(show_id)))

    @server.tool(description="Everyone's weekly and dated conflicts that touch the show's dates")
    def get_conflicts(show_id: str) -> str:
        return _out(conflicts_service.show_conflicts(ctx, who().user, scoped(show_id)))

    @server.tool(
        description="Calls from one date to another (at most two months; default this week), with timed "
        "scene blocks and conflict warnings for each block"
    )
    def get_schedule(show_id: str, from_date: str | None = None, to_date: str | None = None) -> str:
        return _out(schedule_service.get_schedule(ctx, who().user, scoped(show_id), from_date, to_date))

    @server.tool(description="Every scene ranked for one night: fewest conflicts first, then least rehearsed")
    def suggest_scenes(
        show_id: str, date: str, from_date: str | None = None, to_date: str | None = None
    ) -> str:
        return _out(
            schedule_service.suggest_scenes(ctx, who().user, scoped(show_id), date, from_date, to_date)
        )

    @server.tool(
        description="Adds a scene to the end of a night's call, making the call from the usual hours"
    )
    def add_scene_to_night(show_id: str, date: str, scene_id: str) -> str:
        p = write()
        body = schedule_service.AddSceneBody(scene_id=scene_id)
        return _out(schedule_service.add_scene(ctx, p.user, scoped(show_id), date, body))

    @server.tool(
        description="Removes a draft call, or cancels a published one (it goes when the week is published)"
    )
    def delete_call(show_id: str, call_id: str) -> str:
        p = write()
        schedule_service.delete_call(ctx, p.user, scoped(show_id), call_id)
        return _out({"deleted": call_id})

    @server.tool(
        description="Publishes every call from one date to another so cast and crew see them, and emails "
        "each "
        "person what changed. Confirm with the user before calling this."
    )
    def publish_schedule(show_id: str, from_date: str, to_date: str) -> str:
        p = write()
        body = schedule_service.PublishBody.model_validate({"from": from_date, "to": to_date})
        return _out(schedule_service.publish(ctx, p.user, scoped(show_id), body))

    @server.tool(description="The show's callboard notices, pinned first")
    def get_callboard(show_id: str) -> str:
        return _out(callboard_service.get_callboard(ctx, who().user, scoped(show_id)).notices)

    @server.tool(
        description="Posts a notice to everyone, cast or crew, and emails it. Confirm the wording first."
    )
    def post_notice(
        show_id: str, title: str, body: str, audience: str = "everyone", pinned: bool = False
    ) -> str:
        p = write()
        notice_body = callboard_service.PostNoticeBody.model_validate(
            {"title": title, "body": body, "audience": audience, "pinned": pinned}
        )
        return _out(callboard_service.post_notice(ctx, p.user, scoped(show_id), notice_body))

    @server.tool(
        description="The show's strike checklist: tasks area by area, who each is assigned to, what's done, "
        "and when the strike call is"
    )
    def get_strike_checklist(show_id: str) -> str:
        return _out(strike_service.get_checklist(ctx, who().user, scoped(show_id)))

    @server.tool(
        description="Adds a task to the strike checklist under an area such as Set, Props or Lights, "
        "optionally assigned to crew or staff by user id"
    )
    def add_strike_task(show_id: str, area: str, text: str, assignee_ids: list[str] | None = None) -> str:
        p = write()
        body = strike_service.AddTaskBody(area=area, text=text, assignee_ids=assignee_ids or [])
        return _out(strike_service.add_task(ctx, p.user, scoped(show_id), body))

    @server.tool(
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
        return _out(strike_service.update_task(ctx, p.user, scoped(show_id), task_id, body))

    @server.tool(
        description="Line notes for the show: each run's set of notes, whether it has been released to the "
        "actors, and the cast (user ids and the parts they play) that notes can go to"
    )
    def list_line_notes(show_id: str) -> str:
        return _out(linenotes_service.get_home(ctx, who().user, scoped(show_id)))

    @server.tool(
        description="One run's line notes in page order, with who each note is for and, once released, "
        "which actors have opened theirs"
    )
    def get_line_notes(show_id: str, set_id: str) -> str:
        return _out(linenotes_service.get_set(ctx, who().user, scoped(show_id), set_id))

    @server.tool(
        description="Files line notes as drafts (nothing is sent until staff release them). Turn rough notes "
        "into one entry each: kind is dropped, paraphrase, added, called (called for line), jumped (jumped a "
        "cue), late (late entrance) or other. Name the actor by char_id (from get_breakdown) or actor_id. "
        "page is the script page; script_text is what the script says and said_text what the actor said. "
        "Leave set_id out to start a new set, which then needs date and title (e.g. 'Run of Act III'). "
        "Read the parsed notes back to the person before filing if anything was unclear."
    )
    def add_line_notes(
        show_id: str,
        notes: list[dict[str, Any]],
        set_id: str | None = None,
        date: str | None = None,
        title: str | None = None,
    ) -> str:
        p = write()
        sid = scoped(show_id)
        body = linenotes_service.AddNotesBody.model_validate({"notes": notes})
        if not set_id:
            if not date or not title:
                raise ToolError("Give set_id to add to an existing set, or date and title to start one")
            made = linenotes_service.create_set(
                ctx, p.user, sid, linenotes_service.CreateSetBody(date=date, title=title)
            )
            set_id = made.set_id
            try:
                added = linenotes_service.add_notes(ctx, p.user, sid, set_id, body)
            except ServiceError:
                # Don't leave an empty set behind when the notes themselves were wrong.
                ctx.store.delete_line_note_set(sid, set_id)
                raise
        else:
            added = linenotes_service.add_notes(ctx, p.user, sid, set_id, body)
        return _out({"setId": set_id, "added": [n.to_item() for n in added]})

    @server.tool(
        description="Releases a set of line notes: each actor with notes gets one email and push with a link "
        "to their own notes. Can't be undone, so confirm with the person first."
    )
    def release_line_notes(show_id: str, set_id: str) -> str:
        p = write()
        return _out(linenotes_service.release_set(ctx, p.user, scoped(show_id), set_id))

    @server.tool(
        description="The show's costumes and props: each item with its characters, scenes, status, where it "
        "comes from (stock, bought, built, rented, borrowed), costs, and the show's spend and open deposits. "
        "Read only: changes are made by people with costume or props access in the app."
    )
    def get_costumes_and_props(show_id: str) -> str:
        return _out(wardrobe_service.get_tracker(ctx, who().user, scoped(show_id)))

    return mcp


class McpEndpoint:
    """An ASGI app (a class, so Starlette routes to it as an app rather than a request handler)."""

    def __init__(self, ctx: Ctx) -> None:
        self.ctx = ctx
        self.lowlevel = build_server(ctx)._lowlevel_server  # noqa: SLF001

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        ctx, lowlevel = self.ctx, self.lowlevel
        headers = {k.decode().lower(): v.decode() for k, v in scope.get("headers", [])}
        try:
            principal = principal_for(ctx, headers.get("authorization"))
        except ServiceError as err:
            # Tells an app where to sign the person in (RFC 9728), so connecting needs only the address.
            metadata = f"{ctx.app_url.rstrip('/')}/.well-known/oauth-protected-resource"
            challenge = f'Bearer resource_metadata="{metadata}"' if err.status == 401 else None
            await _json(send, err.status, {"error": err.message}, challenge)
            return
        token = _principal.set(principal)
        try:
            manager = StreamableHTTPSessionManager(
                app=lowlevel,
                json_response=True,
                stateless=True,
                # API Gateway and CloudFront set the Host; an API key is required, so rebinding doesn't apply.
                security_settings=TransportSecuritySettings(enable_dns_rebinding_protection=False),
            )
            async with manager.run():
                await manager.handle_request({**scope, "path": "/mcp"}, receive, send)
        finally:
            _principal.reset(token)


async def _json(send: Send, status: int, body: dict[str, Any], challenge: str | None = None) -> None:
    raw = json.dumps(body).encode()
    headers = [(b"content-type", b"application/json"), (b"content-length", str(len(raw)).encode())]
    if challenge:
        headers.append((b"www-authenticate", challenge.encode()))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": raw})
