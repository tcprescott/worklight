"""MCP tools for rehearsal and performance reports, and the department notes in them."""

from typing import Any

from places_please.mcp_tools import Tools, out
from places_please.services import departments as dept_service
from places_please.services import reports as reports_service


def register(t: Tools) -> None:
    ctx, who, scoped, write = t.ctx, t.who, t.scoped, t.write

    @t.tool(
        description="Rehearsal and performance reports for a show (staff and crew only), newest first, plus "
        "how many notes each department still has open and recent calls a new report can start from"
    )
    def list_reports(show_id: str) -> str:
        return out(reports_service.get_home(ctx, who().user, scoped(show_id)))

    @t.tool(
        description="One report: times, what was worked, who was absent or late, general notes, and each "
        "department's notes (new in this report, and still open from earlier ones)"
    )
    def get_report(show_id: str, report_id: str) -> str:
        return out(reports_service.get_report(ctx, who().user, scoped(show_id), report_id))

    @t.tool(description="The show's departments (key, name, people in each), for filing department notes")
    def list_departments(show_id: str) -> str:
        return out(dept_service.get_departments(ctx, who().user, scoped(show_id)))

    @t.tool(
        description="Open department notes across every sent report, oldest first. Give department (a key "
        "from list_departments) for just one, e.g. what Props still has to do"
    )
    def open_department_notes(show_id: str, department: str | None = None) -> str:
        return out(dept_service.list_notes(ctx, who().user, scoped(show_id), "open", department))

    @t.tool(
        description="Writes a draft report (nothing is sent). Start from a call with call_id (from "
        "list_reports) or give date (YYYY-MM-DD). Pass report_id instead to add to an existing report. "
        "fields can set title, start, end, worked, general, houseOpen, curtainUp, intermissionStart, "
        "intermissionEnd, curtainDown, houseCount (times as HH:MM). notes is a list of {department, text}, "
        "one per thing to deal with; split rough notes that way, using department keys from "
        "list_departments. Read the parsed notes back to the person if anything was unclear."
    )
    def write_report(
        show_id: str,
        report_id: str | None = None,
        call_id: str | None = None,
        date: str | None = None,
        fields: dict[str, Any] | None = None,
        notes: list[dict[str, Any]] | None = None,
    ) -> str:
        p = write()
        sid = scoped(show_id)
        if not report_id:
            made = reports_service.create_report(
                ctx, p.user, sid, reports_service.CreateReportBody(call_id=call_id, date=date)
            )
            report_id = made.report_id
        if fields:
            body = reports_service.UpdateReportBody.model_validate(fields)
            reports_service.update_report(ctx, p.user, sid, report_id, body)
        if notes:
            reports_service.add_notes(
                ctx, p.user, sid, report_id, reports_service.AddNotesBody.model_validate({"notes": notes})
            )
        return out(reports_service.get_report(ctx, p.user, sid, report_id))

    @t.tool(description="Marks a department note done, or open again (that department or staff)")
    def close_department_note(show_id: str, note_id: str, done: bool = True) -> str:
        p = write()
        body = dept_service.UpdateNoteBody(status="done" if done else "open")
        return out(reports_service.update_note(ctx, p.user, scoped(show_id), note_id, body))

    @t.tool(
        description="Sends a report by email and push to every staff and crew member, each with their own "
        "department's notes first. Can't be unsent, so confirm with the person first."
    )
    def send_report(show_id: str, report_id: str) -> str:
        p = write()
        return out(reports_service.send_report(ctx, p.user, scoped(show_id), report_id))
