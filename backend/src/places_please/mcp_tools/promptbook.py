"""MCP tools for the prompt book (cue sheet)."""

from places_please.mcp_tools import Tools, out
from places_please.models import CueDept
from places_please.services import promptbook as service

# Refused while the company has this switched off (see services/features.py).
FEATURE = "prompt_book"


def register(t: Tools) -> None:
    ctx, who, scoped, write = t.ctx, t.who, t.scoped, t.write

    @t.tool(
        description="The show's prompt book: every light (lx), sound (sq), fly, deck, spot and video cue in "
        "script order, with its script page, scene, the line it's called on, and what happens. Optionally "
        "just one department. Staff and crew only"
    )
    def get_prompt_book(show_id: str, dept: CueDept | None = None) -> str:
        return out(service.get_prompt_book(ctx, who().user, scoped(show_id), dept))

    @t.tool(
        description="Adds a cue to the prompt book. dept is lx, sq, fly, deck, spot, video or other; "
        "number is "
        'the cue as called ("47", "F"); page is the script page; line is the standby/GO line or moment; '
        "action is what happens. It slots in by page unless after_cue_id is given"
    )
    def add_cue(
        show_id: str,
        dept: CueDept,
        number: str,
        page: str | None = None,
        line: str | None = None,
        action: str | None = None,
        note: str | None = None,
        scene_id: str | None = None,
        after_cue_id: str | None = None,
    ) -> str:
        p = write()
        fields = {"dept": dept, "number": number, "page": page, "line": line, "action": action, "note": note}
        if scene_id is not None:
            fields["sceneId"] = scene_id
        if after_cue_id is not None:
            fields["afterCueId"] = after_cue_id
        body = service.CueBody.model_validate(fields)
        return out(service.create_cue(ctx, p.user, scoped(show_id), body))

    @t.tool(
        description="Changes a cue's department, number, page, line, action or note (blank text clears it)"
    )
    def update_cue(
        show_id: str,
        cue_id: str,
        dept: CueDept | None = None,
        number: str | None = None,
        page: str | None = None,
        line: str | None = None,
        action: str | None = None,
        note: str | None = None,
    ) -> str:
        p = write()
        given = {"dept": dept, "number": number, "page": page, "line": line, "action": action, "note": note}
        body = service.UpdateCueBody.model_validate({k: v for k, v in given.items() if v is not None})
        return out(service.update_cue(ctx, p.user, scoped(show_id), cue_id, body))
