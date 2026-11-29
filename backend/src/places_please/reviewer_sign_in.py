"""A passcode sign-in for one demo address, for App Store and Google Play review.

Reviewers can't receive the emailed sign-in link, so the address in an SSM SecureString may sign in with a
long passcode instead. It's off unless that parameter exists, and only ever works for its one address. Put it
in (and delete it after review) by hand, see docs/mobile.md:

    aws ssm put-parameter --type SecureString --name /PlacesPlease-<stage>/reviewer-sign-in \\
        --value '{"email": "<demo address>", "passcode": "<at least 24 random characters>"}'
"""

from __future__ import annotations

import hmac
import json
import os
import time
from collections.abc import Callable
from dataclasses import dataclass

import boto3

from places_please import keys

# Passcodes shorter than this are ignored, so a weak one can't be set by mistake.
MIN_PASSCODE = 24
# How long a Lambda container keeps what it read, so deleting the parameter turns it off within minutes.
CACHE_SECONDS = 300


@dataclass(frozen=True)
class Reviewer:
    email: str
    passcode: str


def _read_ssm(name: str) -> str | None:
    ssm = boto3.client("ssm")
    try:
        return str(ssm.get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"])
    except ssm.exceptions.ParameterNotFound:
        return None


def parse(raw: str | None) -> Reviewer | None:
    if not raw:
        return None
    try:
        data = json.loads(raw)
        email, passcode = str(data["email"]), str(data["passcode"])
    except (ValueError, KeyError, TypeError):
        return None
    if not keys.is_email(email) or len(passcode) < MIN_PASSCODE:
        return None
    return Reviewer(email=keys.normalize_email(email), passcode=passcode)


_cached: tuple[float, Reviewer | None] | None = None


def reviewer(
    read: Callable[[str], str | None] | None = None, now: Callable[[], float] | None = None
) -> Reviewer | None:
    global _cached
    name = os.environ.get("REVIEWER_SIGN_IN_PARAM")
    if not name:
        return None
    at = (now or time.time)()
    if _cached is None or at - _cached[0] > CACHE_SECONDS:
        _cached = (at, parse((read or _read_ssm)(name)))
    return _cached[1]


def passcode_ok(email: str, passcode: str, found: Reviewer | None) -> bool:
    if found is None or keys.normalize_email(email) != found.email:
        return False
    return hmac.compare_digest(passcode.encode(), found.passcode.encode())
