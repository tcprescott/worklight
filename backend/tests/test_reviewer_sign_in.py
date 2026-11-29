import json

import pytest

from places_please import reviewer_sign_in
from places_please.handlers import auth
from places_please.reviewer_sign_in import Reviewer, parse, passcode_ok, reviewer

PASSCODE = "correct-horse-battery-staple-42"
PARAM = json.dumps({"email": "Review@Example.org", "passcode": PASSCODE})


@pytest.fixture(autouse=True)
def _fresh(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(reviewer_sign_in, "_cached", None)


def test_reads_one_address_and_a_long_passcode() -> None:
    assert parse(PARAM) == Reviewer(email="review@example.org", passcode=PASSCODE)
    assert parse(None) is None
    assert parse("not json") is None
    assert parse(json.dumps({"email": "review@example.org", "passcode": "short"})) is None
    assert parse(json.dumps({"email": "not an email", "passcode": PASSCODE})) is None


def test_only_that_address_with_that_passcode() -> None:
    found = parse(PARAM)
    assert passcode_ok(" review@EXAMPLE.org", PASSCODE, found)
    assert not passcode_ok("someone@example.org", PASSCODE, found)
    assert not passcode_ok("review@example.org", PASSCODE + "x", found)
    assert not passcode_ok("review@example.org", PASSCODE, None)


def test_off_without_the_parameter_and_rereads_it_after_a_while(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("REVIEWER_SIGN_IN_PARAM", raising=False)
    assert reviewer(read=lambda _: PARAM) is None

    monkeypatch.setenv("REVIEWER_SIGN_IN_PARAM", "/Test/reviewer-sign-in")
    stored: dict[str, str | None] = {"value": PARAM}
    reads: list[str] = []

    def read(name: str) -> str | None:
        reads.append(name)
        return stored["value"]

    assert reviewer(read=read, now=lambda: 1000) is not None
    stored["value"] = None  # deleted after review
    assert reviewer(read=read, now=lambda: 1100) is not None  # still cached
    assert reviewer(read=read, now=lambda: 1000 + reviewer_sign_in.CACHE_SECONDS + 1) is None
    assert reads == ["/Test/reviewer-sign-in", "/Test/reviewer-sign-in"]


def test_verify_trigger_accepts_the_passcode_for_the_demo_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REVIEWER_SIGN_IN_PARAM", "/Test/reviewer-sign-in")
    monkeypatch.setattr(reviewer_sign_in, "_read_ssm", lambda _: PARAM)

    def correct(email: str, answer: str, mode: str) -> bool:
        event = {
            "request": {
                "userAttributes": {"email": email},
                "session": [{}],
                "clientMetadata": {"mode": mode},
                "challengeAnswer": answer,
            },
            "response": {},
        }
        return bool(auth.verify_auth_challenge(event, None)["response"]["answerCorrect"])

    assert correct("review@example.org", PASSCODE, "passcode")
    assert not correct("pat@example.org", PASSCODE, "passcode")
    # A passcode is no good as a magic-link code.
    monkeypatch.setattr(auth, "_store", lambda: None)
    monkeypatch.setattr(auth, "redeem_magic_link", lambda *_: False)
    assert not correct("review@example.org", PASSCODE, "redeem")
