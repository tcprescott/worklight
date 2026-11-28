"""Scene readiness, milestones and rehearsal goals."""

from places_please.models import User
from places_please.services import readiness
from places_please.services.base import Ctx

ORDER = 40

MARKS = {
    # scene: (done, not needed)
    "1.1": (["blocked", "offbook", "polished"], ["music"]),
    "1.2": (["blocked", "offbook"], ["music"]),
    "2.1": (["blocked", "offbook", "music"], []),
    "2.2": (["music"], []),
    "3.1": (["blocked"], []),
    "3.2": (["blocked"], ["music"]),
    "4.2": ([], ["music"]),
    "5.1": (["blocked"], ["music"]),
}


def seed(ctx: Ctx, director: User, users: dict[str, User]) -> None:
    """Midsummer's board: a play checklist plus Music for the fairy songs, some scenes ticked, an Act 1-2
    off-book date ahead of the show-wide one, a stumble-through, and goals on the first week's calls."""
    show_id = "midsummer"
    part = ctx.store.load_show(show_id)
    scenes = {s.number: s.scene_id for s in part.scenes}
    readiness.put_checklist(
        ctx,
        director,
        show_id,
        readiness.PutChecklistBody.model_validate(
            {
                "items": [
                    {"itemId": "blocked", "label": "Blocked", "short": "Blk"},
                    {"itemId": "offbook", "label": "Off-book", "short": "Book"},
                    {"label": "Music", "short": "Music", "itemId": "music"},
                    {"itemId": "polished", "label": "Polished", "short": "Pol"},
                ]
            }
        ),
    )
    for number, (done, not_needed) in MARKS.items():
        for item in done:
            readiness.set_mark(
                ctx, director, show_id, scenes[number], item, readiness.ReadinessMarkBody(state="done")
            )
        for item in not_needed:
            readiness.set_mark(
                ctx, director, show_id, scenes[number], item, readiness.ReadinessMarkBody(state="not_needed")
            )

    acts12 = readiness.create_milestone(
        ctx,
        director,
        show_id,
        readiness.MilestoneBody(
            title="Acts 1 and 2 off-book", date="2026-11-12", item_id="offbook", act_ids=["act1", "act2"]
        ),
    )
    readiness.create_milestone(
        ctx, director, show_id, readiness.MilestoneBody(title="First stumble-through", date="2026-11-21")
    )
    readiness.create_milestone(
        ctx,
        director,
        show_id,
        readiness.MilestoneBody(
            title="Every scene polished",
            date="2026-11-27",
            item_id="polished",
            act_ids=[a.act_id for a in part.acts],
        ),
    )

    calls = {c.date: c.call_id for c in ctx.store.load_show(show_id).calls if c.type == "rehearsal"}

    def goal(
        day: str, text: str, scene: str | None = None, item: str | None = None, done: bool = False
    ) -> None:
        made = readiness.add_goal(
            ctx,
            director,
            show_id,
            calls[day],
            readiness.GoalBody(
                text=text,
                scene_id=scenes[scene] if scene else None,
                item_id=item,
                milestone_id=acts12.milestone_id if item == "offbook" else None,
            ),
        )
        if done:
            readiness.update_goal(
                ctx, director, show_id, calls[day], made.goal_id, readiness.UpdateGoalBody(done=True)
            )

    goal("2026-11-03", "Block 1.1", "1.1", "blocked", done=True)
    goal("2026-11-04", "Block 1.2", "1.2", "blocked", done=True)
    goal("2026-11-04", "Block 2.2", "2.2", "blocked")
    goal("2026-11-04", "Learn the lullaby with the fairies", "2.2", "music", done=True)
    goal("2026-11-11", "Block 2.2 now the lullaby's learned", "2.2", "blocked")
    goal("2026-11-11", "Run 2.1 off-book", "2.1", "offbook")
