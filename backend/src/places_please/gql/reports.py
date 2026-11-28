"""GraphQL for rehearsal and performance reports."""

import strawberry

from places_please.gql import GInfo, build
from places_please.services import departments as dept_service
from places_please.services import reports as reports_service


@strawberry.type
class DepartmentNote:
    note_id: strawberry.ID
    department: str
    department_name: str
    text: str
    status: str
    source: str
    source_id: strawberry.ID
    created_at: str
    closed_at: str | None
    closed_by_name: str | None


@strawberry.type
class RehearsalReport:
    report_id: strawberry.ID
    kind: str
    date: str
    title: str
    general: str | None
    sent_at: str | None
    note_count: int


@strawberry.type
class Query:
    @strawberry.field(
        description="The show's rehearsal and performance reports, newest first (staff and crew)"
    )
    def reports(self, info: GInfo, show_id: strawberry.ID) -> list[RehearsalReport]:
        c = info.context
        home = reports_service.get_home(c.ctx, c.principal.user, c.show_id(show_id))
        return [build(RehearsalReport, r) for r in home.reports]

    @strawberry.field(description="Department notes still open across sent reports, oldest first")
    def open_department_notes(
        self, info: GInfo, show_id: strawberry.ID, department: str | None = None
    ) -> list[DepartmentNote]:
        c = info.context
        notes = dept_service.list_notes(c.ctx, c.principal.user, c.show_id(show_id), "open", department)
        return [build(DepartmentNote, n) for n in notes.notes]


@strawberry.type
class Mutation:
    @strawberry.mutation(description="Marks a department note done, or open again")
    def close_department_note(
        self, info: GInfo, show_id: strawberry.ID, note_id: str, done: bool = True
    ) -> bool:
        c = info.context
        c.principal.require_write()
        body = dept_service.UpdateNoteBody(status="done" if done else "open")
        reports_service.update_note(c.ctx, c.principal.user, c.show_id(show_id), note_id, body)
        return True
