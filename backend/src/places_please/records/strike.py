"""Strike checklist records.

THEATER#<id>   STRIKE#<taskId>   company strike template task
SHOW#<showId>  STRIKE#<taskId>   strike checklist task
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from places_please.keys import Key
from places_please.models import Model

if TYPE_CHECKING:
    from places_please.store import DynamoStore

PREFIX = "STRIKE#"


def task_key(show_id: str, task_id: str) -> Key:
    return {"PK": f"SHOW#{show_id}", "SK": f"{PREFIX}{task_id}"}


def template_task_key(theater_id: str, task_id: str) -> Key:
    return {"PK": f"THEATER#{theater_id}", "SK": f"{PREFIX}{task_id}"}


class StrikeTemplateTask(Model):
    """One line of a company's standard strike list. Each show starts its checklist from a copy."""

    ENTITY = "strikeTemplateTask"

    task_id: str
    theater_id: str
    # Grouping on the checklist, e.g. "Set", "Props", "Lights & sound".
    area: str
    text: str
    order: int

    def db_key(self) -> Key:
        return template_task_key(self.theater_id, self.task_id)


class StrikeTask(Model):
    """One job on a show's strike checklist, done by the named people (crew or staff)."""

    SHOW_PREFIX = PREFIX
    ENTITY = "strikeTask"

    task_id: str
    show_id: str
    area: str
    text: str
    order: int
    note: str | None = None
    assignee_ids: list[str] = []
    done_at: str | None = None
    done_by: str | None = None
    # Set on the tasks Places, Please keeps for returning costumes and props: "restock" for company stock, or
    # "lender:<name>" for everything rented or borrowed from one place. Ticking it off marks those returned.
    return_key: str | None = None
    created_at: str
    updated_at: str

    def db_key(self) -> Key:
        return task_key(self.show_id, self.task_id)


def list_tasks(store: DynamoStore, show_id: str) -> list[StrikeTask]:
    return sorted(store.query(StrikeTask, f"SHOW#{show_id}", PREFIX), key=lambda t: t.order)


def list_template(store: DynamoStore, theater_id: str) -> list[StrikeTemplateTask]:
    return sorted(store.query(StrikeTemplateTask, f"THEATER#{theater_id}", PREFIX), key=lambda t: t.order)


def replace_template(store: DynamoStore, theater_id: str, tasks: list[StrikeTemplateTask]) -> None:
    """Swaps the whole template: new lines are written first, then the old ones removed."""
    old = list_template(store, theater_id)
    store.put(*tasks)
    keep = {t.task_id for t in tasks}
    store.delete(*(t.db_key() for t in old if t.task_id not in keep))
