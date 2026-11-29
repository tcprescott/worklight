"""MCP tools for blocking and each person's own notebook."""

from typing import Any

from places_please.mcp_tools import Tools, out
from places_please.services import blocking as blocking_service
from places_please.services import notebook as notebook_service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "blocking"


def register(t: Tools) -> None:
    ctx, who, scoped, write = t.ctx, t.who, t.scoped, t.write

    @t.tool(
        description="Blocking for the show: each scene (scene_id, number, name) with how many beats of "
        "blocking it has, how many changed since the person last looked, and staff suggestions waiting"
    )
    def list_blocking(show_id: str) -> str:
        return out(blocking_service.get_home(ctx, who().user, scoped(show_id)))

    @t.tool(
        description="One scene's blocking, beat by beat: page, cue line, the blocking in stage shorthand, "
        "and the stage picture (marks: where each character stands, as x 0-100 from stage right to stage "
        "left as the house sees it and y 0-100 from upstage to downstage). Includes the person's own private "
        "blocking notes. Good for quizzing an actor on their blocking."
    )
    def get_scene_blocking(show_id: str, scene_id: str) -> str:
        return out(blocking_service.get_scene(ctx, who().user, scoped(show_id), scene_id))

    @t.tool(
        description="Staff: adds blocking beats to a scene, in order, at the end (or after after_beat_id). "
        "Each beat is {text, page?, cue?, marks?: [{charId, x, y}]}; text is stage shorthand like "
        "'HER X SL to bank, sits'. Turn a director's rough notes into one beat per moment of movement. "
        "char_ids come from get_breakdown."
    )
    def add_blocking_beats(
        show_id: str, scene_id: str, beats: list[dict[str, Any]], after_beat_id: str | None = None
    ) -> str:
        p = write()
        sid = scoped(show_id)
        made = []
        after = after_beat_id
        for raw in beats:
            body = blocking_service.CreateBeatBody.model_validate({**raw, "afterBeatId": after})
            beat = blocking_service.create_beat(ctx, p.user, sid, scene_id, body)
            made.append(beat.to_item())
            after = beat.beat_id
        return out({"added": made})

    @t.tool(
        description="Adds one of the signed-in person's own private blocking notes to a scene (optionally "
        "on one beat). Nobody else sees it unless they send it to stage management in the app."
    )
    def add_my_blocking_note(
        show_id: str, scene_id: str, text: str, beat_id: str | None = None, page: str | None = None
    ) -> str:
        p = write()
        body = blocking_service.MyNoteBody(scene_id=scene_id, beat_id=beat_id, page=page, text=text)
        return out(blocking_service.add_my_note(ctx, p.user, scoped(show_id), body))

    @t.tool(
        description="The signed-in person's notebook for a show, newest rehearsal first: line notes stage "
        "management released to them plus their own line and rehearsal notes. Good for running lines."
    )
    def my_notebook(show_id: str) -> str:
        return out(notebook_service.get_notebook(ctx, who().user, scoped(show_id)))

    @t.tool(
        description="Adds a private note to the signed-in person's notebook. kind is 'line' (a line they "
        "keep missing: script_text is the line, said_text what they say instead) or 'rehearsal' (anything "
        "else, in comment). date is the rehearsal date, YYYY-MM-DD."
    )
    def add_my_note(
        show_id: str,
        date: str,
        kind: str,
        comment: str | None = None,
        script_text: str | None = None,
        said_text: str | None = None,
        page: str | None = None,
        scene_id: str | None = None,
    ) -> str:
        p = write()
        body = notebook_service.PersonalNoteBody.model_validate(
            {
                "date": date,
                "kind": kind,
                "comment": comment,
                "scriptText": script_text,
                "saidText": said_text,
                "page": page,
                "sceneId": scene_id,
            }
        )
        return out(notebook_service.add_note(ctx, p.user, scoped(show_id), body))
