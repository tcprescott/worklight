"""Lambda entry point for the HTTP API."""

from typing import Any

from mangum import Mangum

from places_please.app import AppDeps, create_app
from places_please.config import get_app_url, get_payments, get_pusher, require_env
from places_please.mailer import SesMailer
from places_please.photos import S3Photos
from places_please.safety_store import SafetyStore
from places_please.sign_ins import CognitoSignIns
from places_please.store import DynamoStore

_handler: Mangum | None = None


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    global _handler
    if _handler is None:
        deps = AppDeps(
            store=DynamoStore(require_env("TABLE_NAME")),
            mailer=SesMailer(require_env("FROM_EMAIL")),
            app_url=get_app_url(),
            photos=S3Photos(require_env("PHOTO_BUCKET")),
            push=get_pusher(),
            safety=SafetyStore(require_env("SAFETY_TABLE_NAME")),
            sign_ins=CognitoSignIns(require_env("USER_POOL_ID")),
            payments=get_payments(),
        )
        _handler = Mangum(create_app(deps), lifespan="off")
    return _handler(event, context)
