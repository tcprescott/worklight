import os
from functools import cache

import boto3

from places_please.fcm import FcmSender, ServiceAccount
from places_please.payments import Payments, StripePayments
from places_please.push import Pusher, PushSender, WebPushChannel
from places_please.webpush import VapidKey, WebPushSender


def require_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"Missing environment variable {name}")
    return value


@cache
def get_app_url() -> str:
    """The public site URL for emailed links.

    Set APP_URL directly once a custom domain exists; until then the stack writes the CloudFront URL to SSM
    (an environment variable would make a dependency cycle).
    """
    if url := os.environ.get("APP_URL"):
        return url.rstrip("/")
    name = os.environ.get("APP_URL_PARAM")
    if not name:
        raise RuntimeError("Set APP_URL or APP_URL_PARAM")
    value = boto3.client("ssm").get_parameter(Name=name)["Parameter"].get("Value")
    if not value:
        raise RuntimeError(f"SSM parameter {name} is empty")
    return value.rstrip("/")


@cache
def get_pusher() -> Pusher:
    """The push channels this deployment has: web push when VAPID_KEY_PARAM is set, and the iOS and Android
    apps once the Firebase service account key has been put in SSM at FCM_CREDENTIALS_PARAM."""
    senders: list[PushSender] = []
    if web := _web_push():
        senders.append(web)
    if native := _native_push():
        senders.append(native)
    return Pusher(senders)


def _web_push() -> WebPushChannel | None:
    """Web push, signed with the VAPID key in SSM.

    The key is made on first use and saved as a SecureString, so a deploy needs no manual step. Two cold
    starts racing both try to save; the loser reads the winner's key.
    """
    name = os.environ.get("VAPID_KEY_PARAM")
    if not name:
        return None
    ssm = boto3.client("ssm")
    try:
        pem = ssm.get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]
    except ssm.exceptions.ParameterNotFound:
        pem = VapidKey.generate().to_pem()
        try:
            ssm.put_parameter(
                Name=name,
                Value=pem,
                Type="SecureString",
                Overwrite=False,
                Description=(
                    "Places, Please web push (VAPID) private key. Replacing it ends every subscription."
                ),
            )
        except ssm.exceptions.ParameterAlreadyExists:
            pem = ssm.get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]
    return WebPushChannel(WebPushSender(VapidKey.from_pem(pem), require_env("FROM_EMAIL")))


def _native_push() -> FcmSender | None:
    """FCM, with the service account key you put in SSM by hand (see README). Off until it's there."""
    name = os.environ.get("FCM_CREDENTIALS_PARAM")
    if not name:
        return None
    ssm = boto3.client("ssm")
    try:
        raw = ssm.get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]
    except ssm.exceptions.ParameterNotFound:
        return None
    return FcmSender(ServiceAccount.from_json(raw))


@cache
def get_payments() -> Payments | None:
    """Stripe, with the secret key and webhook signing secret you put in SSM by hand (README). Until the
    key is there, ticket sales still take reservations and door sales but not card payments."""
    name = os.environ.get("STRIPE_SECRET_PARAM")
    if not name:
        return None
    ssm = boto3.client("ssm")
    try:
        key = ssm.get_parameter(Name=name, WithDecryption=True)["Parameter"]["Value"]
    except ssm.exceptions.ParameterNotFound:
        return None
    webhook: str | None = None
    if hook_name := os.environ.get("STRIPE_WEBHOOK_PARAM"):
        try:
            webhook = ssm.get_parameter(Name=hook_name, WithDecryption=True)["Parameter"]["Value"]
        except ssm.exceptions.ParameterNotFound:
            webhook = None
    return StripePayments(key, webhook)
