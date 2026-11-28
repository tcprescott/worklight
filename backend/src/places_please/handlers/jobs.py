"""Lambda entry point for scheduled jobs (EventBridge, hourly)."""

import logging
from typing import Any

from places_please.config import get_app_url, get_pusher, require_env
from places_please.mailer import SesMailer
from places_please.services.base import Ctx
from places_please.services.notify import send_reminders
from places_please.store import DynamoStore

log = logging.getLogger(__name__)


def reminders(event: dict[str, Any], context: Any) -> dict[str, int]:
    ctx = Ctx(
        store=DynamoStore(require_env("TABLE_NAME")),
        mailer=SesMailer(require_env("FROM_EMAIL")),
        app_url=get_app_url(),
        push=get_pusher(),
    )
    sent = send_reminders(ctx)
    log.info("Sent %d call reminders", sent)
    return {"sent": sent}
