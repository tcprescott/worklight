import base64
import json
from typing import Any

import pytest
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import padding, rsa

from places_please import apple_sign_in
from places_please.apple_sign_in import APPLE_ISSUER, nonce_hash, verify_apple_token
from places_please.handlers import auth
from places_please.store import DynamoStore

AUDIENCE = "com.example.app"
NOW = 1_800_000_000
NONCE = "a-secret-the-app-picked-for-this-sign-in"

# A key of our own stands in for Apple's.
KEY = rsa.generate_private_key(public_exponent=65537, key_size=2048)


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def _num(n: int) -> str:
    return _b64(n.to_bytes((n.bit_length() + 7) // 8, "big"))


def jwks(kid: str = "k1") -> list[dict[str, str]]:
    numbers = KEY.public_key().public_numbers()
    return [{"kty": "RSA", "kid": kid, "alg": "RS256", "n": _num(numbers.n), "e": _num(numbers.e)}]


def token(key: rsa.RSAPrivateKey = KEY, kid: str = "k1", alg: str = "RS256", **overrides: Any) -> str:
    claims: dict[str, Any] = {
        "iss": APPLE_ISSUER,
        "aud": AUDIENCE,
        "exp": NOW + 600,
        "iat": NOW - 5,
        "sub": "001234.abcdef",
        "email": "Pat@Example.org",
        "email_verified": True,
        "nonce": nonce_hash(NONCE),
    } | overrides
    claims = {k: v for k, v in claims.items() if v is not None}
    header = {"alg": alg, "kid": kid}
    signing_input = f"{_b64(json.dumps(header).encode())}.{_b64(json.dumps(claims).encode())}"
    signature = key.sign(signing_input.encode(), padding.PKCS1v15(), hashes.SHA256())
    return f"{signing_input}.{_b64(signature)}"


@pytest.fixture(autouse=True)
def _fresh_keys(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(apple_sign_in, "_keys", {})
    monkeypatch.setattr(apple_sign_in, "fetch_apple_keys", jwks)


def verify(tok: str, email: str = "pat@example.org", nonce: str = NONCE) -> bool:
    return verify_apple_token(tok, email=email, nonce=nonce, audience=AUDIENCE, fetch=jwks, now=lambda: NOW)


def test_accepts_a_token_apple_signed_for_this_app_and_address() -> None:
    assert verify(token())
    assert verify(token(email_verified="true"))


@pytest.mark.parametrize(
    "tok",
    [
        token(aud="com.someone.else"),
        token(iss="https://evil.example"),
        token(exp=NOW - 120),
        token(iat=NOW + 3600),
        token(email_verified=False),
        token(email=None),
        token(email="someone@example.org"),
        token(nonce=None),
        token(nonce=nonce_hash("another nonce")),
        token(key=rsa.generate_private_key(public_exponent=65537, key_size=2048)),
        token(kid="unknown"),
        token(alg="HS256"),
        "not.a-jwt",
        "only-one-part",
    ],
)
def test_rejects_anything_else(tok: str) -> None:
    assert not verify(tok)


def test_rejects_the_wrong_nonce_and_an_empty_one() -> None:
    assert not verify(token(), nonce="guess")
    assert not verify(token(nonce=nonce_hash("")), nonce="")


def test_fetches_keys_once_and_again_for_a_new_key() -> None:
    calls: list[str] = []

    def fetch() -> list[dict[str, str]]:
        calls.append("fetch")
        return jwks("k1") + jwks("k2")

    def check(tok: str) -> bool:
        return verify_apple_token(
            tok, email="pat@example.org", nonce=NONCE, audience=AUDIENCE, fetch=fetch, now=lambda: NOW
        )

    assert check(token()) and check(token())
    assert calls == ["fetch"]
    assert check(token(kid="k2"))
    assert not check(token(kid="k3"))
    assert calls == ["fetch", "fetch"]


class TestVerifyTrigger:
    @pytest.fixture(autouse=True)
    def _wire(self, monkeypatch: pytest.MonkeyPatch, store: DynamoStore) -> None:
        monkeypatch.setattr(auth, "_store", lambda: store)

    @staticmethod
    def event(answer: str, metadata: dict[str, str]) -> dict[str, object]:
        return {
            "request": {
                "userAttributes": {"email": "pat@example.org"},
                "session": [{}],
                "clientMetadata": metadata,
                "challengeAnswer": answer,
            },
            "response": {},
        }

    def correct(self, answer: str, metadata: dict[str, str]) -> bool:
        response = auth.verify_auth_challenge(self.event(answer, metadata), None)["response"]
        return bool(response["answerCorrect"])

    def test_signs_in_with_a_valid_apple_token(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("APPLE_AUDIENCE", AUDIENCE)
        monkeypatch.setattr(apple_sign_in.time, "time", lambda: NOW)
        assert self.correct(token(), {"mode": "apple", "nonce": NONCE})
        assert not self.correct(token(), {"mode": "apple"})
        assert not self.correct(token(), {"mode": "apple", "nonce": "guess"})
        # An Apple token is no good as a magic-link code or invite.
        assert not self.correct(token(), {"mode": "redeem", "nonce": NONCE})

    def test_is_off_until_the_audience_is_configured(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.delenv("APPLE_AUDIENCE", raising=False)
        monkeypatch.setattr(apple_sign_in.time, "time", lambda: NOW)
        assert not self.correct(token(), {"mode": "apple", "nonce": NONCE})
