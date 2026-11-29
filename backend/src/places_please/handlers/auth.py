"""Cognito custom-auth triggers for magic-link sign-in.

Cognito only passes ClientMetadata to these triggers on RespondToAuthChallenge, never on InitiateAuth,
so every sign-in starts with a no-op challenge:

  Request a link (any browser):
    InitiateAuth(CUSTOM_AUTH)                      -> challenge 1, nothing sent
    Respond("-", { mode: "request", next })        -> verify fails, challenge 2 emails the link

  Redeem the link (any browser or device):
    InitiateAuth(CUSTOM_AUTH)                      -> challenge 1, nothing sent
    Respond(code, { mode: "redeem" })              -> verify checks the code, tokens issued

  Open an invite link (one tap, signs in the invited address):
    InitiateAuth(CUSTOM_AUTH)                      -> challenge 1, nothing sent
    Respond(token, { mode: "invite" })             -> verify checks the invite is live, tokens issued

  Sign in with Apple (iOS app, after Apple's own sheet):
    InitiateAuth(CUSTOM_AUTH)                      -> challenge 1, nothing sent
    Respond(identityToken, { mode: "apple", nonce }) -> verify checks Apple's token, tokens issued

  App review (one demo address, only while its SSM parameter exists; see reviewer_sign_in.py):
    InitiateAuth(CUSTOM_AUTH)                      -> challenge 1, nothing sent
    Respond(passcode, { mode: "passcode" })        -> verify checks the address and passcode, tokens issued
"""

import os
from functools import cache
from typing import Any

from places_please.apple_sign_in import verify_apple_token
from places_please.config import get_app_url, require_env
from places_please.magic_link import MagicLinkDeps, redeem_magic_link, request_magic_link
from places_please.mailer import SesMailer
from places_please.reviewer_sign_in import passcode_ok, reviewer
from places_please.services.shows import invite_sign_in_ok
from places_please.store import DynamoStore

Event = dict[str, Any]


@cache
def _store() -> DynamoStore:
    return DynamoStore(require_env("TABLE_NAME"))


def pre_sign_up(event: Event, _context: Any) -> Event:
    """Magic-link users are created with a throwaway password and proven by the emailed link, so there is no
    separate confirmation step. Google and Facebook users arrive with an address the provider has confirmed
    (Facebook only shares confirmed ones), so it's marked verified too."""
    response = event.setdefault("response", {})
    response["autoConfirmUser"] = True
    if event["request"].get("userAttributes", {}).get("email"):
        response["autoVerifyEmail"] = True
    return event


def define_auth_challenge(event: Event, _context: Any) -> Event:
    """Tokens are issued only when the latest custom challenge was answered with a valid code."""
    session = event["request"].get("session") or []
    response = event.setdefault("response", {})
    last = session[-1] if session else None
    if last and last.get("challengeName") == "CUSTOM_CHALLENGE" and last.get("challengeResult"):
        response.update(issueTokens=True, failAuthentication=False)
    elif len(session) >= 3:
        response.update(issueTokens=False, failAuthentication=True)
    else:
        response.update(challengeName="CUSTOM_CHALLENGE", issueTokens=False, failAuthentication=False)
    return event


def create_auth_challenge(event: Event, _context: Any) -> Event:
    request = event["request"]
    metadata = request.get("clientMetadata") or {}
    email = request.get("userAttributes", {}).get("email")
    step = "choose"
    if request.get("session") and metadata.get("mode") == "request" and email:
        deps = MagicLinkDeps(
            store=_store(), mailer=SesMailer(require_env("FROM_EMAIL")), app_url=get_app_url()
        )
        result = request_magic_link(deps, email, metadata.get("next") or "/")
        step = "email-sent" if result == "sent" else "email-throttled"
    event.setdefault("response", {}).update(
        publicChallengeParameters={"step": step},
        privateChallengeParameters={},
        challengeMetadata=f"MAGIC_LINK_{step.upper().replace('-', '_')}",
    )
    return event


def verify_auth_challenge(event: Event, _context: Any) -> Event:
    request = event["request"]
    metadata = request.get("clientMetadata") or {}
    email = request.get("userAttributes", {}).get("email")
    answer = request.get("challengeAnswer")
    mode = metadata.get("mode")
    correct = False
    if email and isinstance(answer, str) and len(answer) > 20:
        if mode == "redeem":
            correct = redeem_magic_link(_store(), email, answer)
        elif mode == "invite":
            # The invite stays usable until it's accepted, like a long-lived magic link for one address.
            correct = invite_sign_in_ok(_store(), email, answer)
        elif mode == "apple" and (audience := os.environ.get("APPLE_AUDIENCE")):
            nonce = metadata.get("nonce")
            correct = isinstance(nonce, str) and verify_apple_token(
                answer, email=email, nonce=nonce, audience=audience
            )
        elif mode == "passcode":
            correct = passcode_ok(email, answer, reviewer())
    event.setdefault("response", {})["answerCorrect"] = correct
    return event
