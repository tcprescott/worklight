from places_please.models import Membership
from tests.client import DIRECTOR, Client, join, set_up_show
from tests.fakes import FakeMailer


def test_memberships_saved_with_the_old_flags_read_as_access_names() -> None:
    old = Membership.model_validate(
        {
            "showId": "s",
            "theaterId": "t",
            "userId": "u",
            "role": "crew",
            "noteTaker": True,
            "costumeAccess": True,
        }
    )
    assert old.access == ["costumes", "notes"]
    assert "noteTaker" not in old.to_item()


def test_each_feature_declares_its_access_and_the_dialog_gets_it(call: Client, mailer: FakeMailer) -> None:
    _, show_id = set_up_show(call)
    view = call.ok(DIRECTOR, "GET", f"/api/shows/{show_id}")
    # The creator can see medical notes. That tick lives on the Safety page, not in the People dialog.
    assert view["access"] == ["medical"]
    options = {o["name"]: o for o in view["accessOptions"]}
    assert {"notes", "costumes", "props"} <= options.keys() and "medical" not in options
    assert options["notes"]["roles"] == ["crew"]

    sam = join(call, mailer, show_id, "sam@example.org", role="crew")
    member = f"/api/shows/{show_id}/members/{sam}"
    assert call(DIRECTOR, "PATCH", member, {"access": {"nope": True}})[0] == 400
    assert call.ok(DIRECTOR, "PATCH", member, {"access": {"notes": True, "props": True}})["access"] == [
        "notes",
        "props",
    ]
    # Turning one off leaves the others as they were.
    assert call.ok(DIRECTOR, "PATCH", member, {"access": {"notes": False}})["access"] == ["props"]
    # Cast and crew don't get the options.
    assert "accessOptions" not in call.ok("sam@example.org", "GET", f"/api/shows/{show_id}")
