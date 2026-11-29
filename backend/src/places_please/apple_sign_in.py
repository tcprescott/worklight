"""Sign in with Apple, checked inside the custom-auth verify trigger.

The iOS app shows Apple's own sign-in sheet and gets back an identity token: a JWT signed by Apple that names
the app it was made for and the person's email. The app then signs in to Cognito by email like a magic link,
with the token as the answer. Here the token is trusted only if Apple signed it, it was made for our app,
it hasn't expired, its email is verified and is the address signing in, and its nonce is the hash of the
one the app sent alongside (so a token can't be replayed without the secret the app picked for it).

Apple's signing keys are public and rotate rarely; they're fetched once per Lambda container and again only
when a token names a key we haven't seen.
"""

import base64
import hashlib
import hmac
import json
import time
import urllib.request
from collections.abc import Callable

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from places_please.keys import normalize_email

APPLE_ISSUER = "https://appleid.apple.com"
APPLE_KEYS_URL = "https://appleid.apple.com/auth/keys"
# Clock drift allowed between Apple and Lambda when checking exp/iat.
LEEWAY_SECONDS = 60

Jwk = dict[str, str]
KeyFetcher = Callable[[], list[Jwk]]


def fetch_apple_keys() -> list[Jwk]:
    with urllib.request.urlopen(APPLE_KEYS_URL, timeout=3) as res:  # noqa: S310 (fixed https URL)
        keys: list[Jwk] = json.load(res)["keys"]
    return keys


_keys: dict[str, rsa.RSAPublicKey] = {}


def _b64(part: str) -> bytes:
    return base64.urlsafe_b64decode(part + "=" * (-len(part) % 4))


def _int(part: str) -> int:
    return int.from_bytes(_b64(part), "big")


def _public_key(kid: str, fetch: KeyFetcher) -> rsa.RSAPublicKey | None:
    if kid not in _keys:
        for jwk in fetch():
            if jwk.get("kty") == "RSA" and jwk.get("kid"):
                _keys[jwk["kid"]] = rsa.RSAPublicNumbers(_int(jwk["e"]), _int(jwk["n"])).public_key()
    return _keys.get(kid)


def nonce_hash(nonce: str) -> str:
    """What the app hands Apple: the hex SHA-256 of its secret nonce, which Apple copies into the token."""
    return hashlib.sha256(nonce.encode()).hexdigest()


def verify_apple_token(
    token: str,
    *,
    email: str,
    nonce: str,
    audience: str,
    fetch: KeyFetcher | None = None,
    now: Callable[[], float] | None = None,
) -> bool:
    try:
        header_b64, payload_b64, signature_b64 = token.split(".")
        header = json.loads(_b64(header_b64))
        claims = json.loads(_b64(payload_b64))
        signature = _b64(signature_b64)
    except ValueError:
        return False
    if not isinstance(header, dict) or not isinstance(claims, dict):
        return False
    if header.get("alg") != "RS256" or not isinstance(header.get("kid"), str) or not nonce:
        return False
    key = _public_key(header["kid"], fetch or fetch_apple_keys)
    if key is None:
        return False
    try:
        key.verify(signature, f"{header_b64}.{payload_b64}".encode(), padding.PKCS1v15(), hashes.SHA256())
    except InvalidSignature:
        return False

    t = now() if now else time.time()
    token_email = claims.get("email")
    return (
        claims.get("iss") == APPLE_ISSUER
        and claims.get("aud") == audience
        and isinstance(claims.get("exp"), int)
        and claims["exp"] + LEEWAY_SECONDS > t
        and isinstance(claims.get("iat"), int)
        and claims["iat"] - LEEWAY_SECONDS < t
        # Apple sends true, or "true" in older tokens.
        and str(claims.get("email_verified")).lower() == "true"
        and isinstance(token_email, str)
        and normalize_email(token_email) == normalize_email(email)
        and isinstance(claims.get("nonce"), str)
        and hmac.compare_digest(claims["nonce"], nonce_hash(nonce))
    )
