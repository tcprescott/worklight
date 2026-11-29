"""The person's sign-ins in Cognito, removed when they delete their account.

One email can have several Cognito users: the email one (magic links and Sign in with Apple) and one each for
Google and Facebook (named google_... and facebook_...). All of them go, so the address can start fresh.
"""

from __future__ import annotations

import contextlib
import logging
from typing import TYPE_CHECKING, Protocol

import boto3

if TYPE_CHECKING:
    from mypy_boto3_cognito_idp.client import CognitoIdentityProviderClient

log = logging.getLogger(__name__)


class SignIns(Protocol):
    def delete(self, email: str) -> None: ...


class CognitoSignIns:
    def __init__(self, user_pool_id: str, client: CognitoIdentityProviderClient | None = None) -> None:
        self.pool = user_pool_id
        self.cognito: CognitoIdentityProviderClient = client or boto3.client("cognito-idp")

    def delete(self, email: str) -> None:
        # A quote would end Cognito's filter string early; normalized addresses never have one.
        if '"' in email or "\\" in email:
            raise ValueError("Unexpected character in email")
        names: list[str] = []
        pages = self.cognito.get_paginator("list_users").paginate(
            UserPoolId=self.pool, Filter=f'email = "{email}"', AttributesToGet=[]
        )
        for page in pages:
            names.extend(u["Username"] for u in page.get("Users", []) if "Username" in u)
        for name in names:
            with contextlib.suppress(self.cognito.exceptions.UserNotFoundException):
                self.cognito.admin_delete_user(UserPoolId=self.pool, Username=name)
        log.info("Deleted %d sign-in(s) for a deleted account", len(names))
