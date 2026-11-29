from collections.abc import Iterator
from datetime import date

import boto3
import pytest
from moto import mock_aws

from places_please import clock
from places_please.localdb import create_table
from places_please.safety_store import SafetyStore, create_safety_table
from places_please.services import features
from places_please.store import DynamoStore
from tests.client import Client
from tests.fakes import FakeMailer, FakePush


@pytest.fixture
def store(monkeypatch: pytest.MonkeyPatch) -> Iterator[DynamoStore]:
    """DynamoStore against moto's DynamoDB, with the same table shape the stack creates."""
    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    with mock_aws():
        client = boto3.client("dynamodb")
        create_table(client)
        create_safety_table(client)
        yield DynamoStore("places-please", client)


@pytest.fixture
def safety_store(store: DynamoStore) -> SafetyStore:
    return SafetyStore("places-please-safety", store.db)


@pytest.fixture
def mailer() -> FakeMailer:
    return FakeMailer()


@pytest.fixture
def pusher() -> FakePush:
    return FakePush()


@pytest.fixture
def call(store: DynamoStore, mailer: FakeMailer, pusher: FakePush) -> Client:
    return Client(store, mailer, pusher)


@pytest.fixture(autouse=True)
def _today(monkeypatch: pytest.MonkeyPatch) -> None:
    """Tests run on 2026-10-29, the week before the sample show's first rehearsal."""
    monkeypatch.setattr(clock, "today", lambda: date(2026, 10, 29))


@pytest.fixture(autouse=True)
def _all_features_on(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every optional feature starts on, so each feature's tests don't have to switch it on first. Tests
    marked feature_defaults get the real defaults."""
    if not request.node.get_closest_marker("feature_defaults"):
        monkeypatch.setattr(features, "ALL_ON", True)
