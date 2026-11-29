from __future__ import annotations

import contextlib
from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import boto3
from boto3.dynamodb.types import TypeDeserializer, TypeSerializer

from places_please import keys, records
from places_please.ids import now_iso
from places_please.models import (
    Act,
    ApiKey,
    ApiKeyRecord,
    Appearance,
    BlockingBeat,
    BlockingSeen,
    Call,
    Character,
    CheckIn,
    CostumeNeeds,
    DateConflict,
    DeptNote,
    Invite,
    Keeper,
    LineNote,
    LineNoteRead,
    LineNoteSet,
    MagicLinkRecord,
    Measurements,
    Membership,
    Model,
    MyBlockingNote,
    Notice,
    NoticeRead,
    OAuthClient,
    OAuthCode,
    OAuthToken,
    PersonalNote,
    PlacesNight,
    PushDevice,
    Report,
    Scene,
    Show,
    ShowDepartments,
    ShowItem,
    StockItem,
    Theater,
    User,
    WeeklyConflict,
)

if TYPE_CHECKING:
    from mypy_boto3_dynamodb.client import DynamoDBClient


_KEY_ATTRS = ("PK", "SK", "GSI1PK", "GSI1SK", "entity")
_serializer = TypeSerializer()
_deserializer = TypeDeserializer()


def _plain(value: Any) -> Any:
    """DynamoDB numbers come back as Decimal; models want int or float."""
    from decimal import Decimal

    if isinstance(value, Decimal):
        return int(value) if value == value.to_integral_value() else float(value)
    if isinstance(value, list):
        return [_plain(v) for v in value]
    if isinstance(value, dict):
        return {k: _plain(v) for k, v in value.items()}
    return value


def _to_ddb(item: dict[str, Any]) -> dict[str, Any]:
    from decimal import Decimal

    def prep(v: Any) -> Any:
        if isinstance(v, float):
            return Decimal(str(v))
        if isinstance(v, list):
            return [prep(x) for x in v]
        if isinstance(v, dict):
            return {k: prep(x) for k, x in v.items()}
        return v

    return {k: _serializer.serialize(prep(v)) for k, v in item.items()}


def _from_ddb(item: dict[str, Any]) -> dict[str, Any]:
    return {k: _plain(_deserializer.deserialize(v)) for k, v in item.items() if k not in _KEY_ATTRS}


def _raw_from_ddb(item: dict[str, Any]) -> dict[str, Any]:
    return {k: _plain(_deserializer.deserialize(v)) for k, v in item.items()}


def _item(key: keys.Key, kind: str, record: Model) -> dict[str, Any]:
    return {**key, "entity": kind, **record.to_item()}


def _show_item(show: Show) -> dict[str, Any]:
    """A show's item, listed in GSI1 while it isn't archived. Archiving rewrites the item without them."""
    key = keys.show(show.theater_id, show.show_id)
    if show.status != "archived":
        key = {**key, **keys.active_show_index(show.show_id)}
    return _item(key, "show", show)


def _chunks[T](items: list[T], size: int) -> Iterable[list[T]]:
    for i in range(0, len(items), size):
        yield items[i : i + size]


@dataclass
class ShowPartition:
    """Everything stored under one show, read with a single Query."""

    members: list[Membership] = field(default_factory=list)
    acts: list[Act] = field(default_factory=list)
    scenes: list[Scene] = field(default_factory=list)
    characters: list[Character] = field(default_factory=list)
    appearances: list[Appearance] = field(default_factory=list)
    calls: list[Call] = field(default_factory=list)
    checkins: list[CheckIn] = field(default_factory=list)
    notices: list[Notice] = field(default_factory=list)
    reads: list[NoticeRead] = field(default_factory=list)
    # Everything else under the show, by model: a feature's records (models with SHOW_PREFIX).
    features: dict[type[Model], list[Model]] = field(default_factory=dict)

    def of[M: Model](self, model: type[M]) -> list[M]:
        """A feature's records in this show, e.g. part.of(StrikeTask)."""
        return self.features.setdefault(model, [])  # type: ignore[return-value]


def _show_models() -> dict[str, type[Model]]:
    """Every model kept under a show, by its sort key prefix (subclasses of subclasses too).

    Only the class that sets SHOW_PREFIX itself counts, not views that subclass it."""
    records.load_all()
    found: dict[str, type[Model]] = {}
    pending: list[type[Model]] = [Model]
    while pending:
        cls = pending.pop()
        pending.extend(cls.__subclasses__())
        prefix = cls.__dict__.get("SHOW_PREFIX")
        if prefix:
            found[prefix] = cls
    return found


class DynamoStore:
    """Everything the API reads and writes, over one DynamoDB table (see keys.py for the layout)."""

    def __init__(self, table: str, client: DynamoDBClient | None = None) -> None:
        self.table = table
        self.db: DynamoDBClient = client or boto3.client("dynamodb")

    # ---- helpers ------------------------------------------------------------------------------

    def _get(self, key: keys.Key) -> dict[str, Any] | None:
        res = self.db.get_item(TableName=self.table, Key=_to_ddb(keys.primary(key)))
        item = res.get("Item")
        return _from_ddb(item) if item else None

    def _put(self, item: dict[str, Any]) -> Any:
        return {"TableName": self.table, "Item": _to_ddb(item)}

    def _put_item(self, key: keys.Key, kind: str, record: Model) -> None:
        self.db.put_item(**self._put(_item(key, kind, record)))

    def _delete(self, key: keys.Key) -> None:
        self.db.delete_item(TableName=self.table, Key=_to_ddb(keys.primary(key)))

    def _tx_put(self, item: dict[str, Any], *, new: bool = False) -> Any:
        """A transaction Put; new=True fails the transaction if the key already exists."""
        put = self._put(item)
        if new:
            put["ConditionExpression"] = "attribute_not_exists(PK)"
        return {"Put": put}

    def _batch_get(self, key_list: list[keys.Key]) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        for group in _chunks(key_list, 100):
            pending: list[Any] = [_to_ddb(keys.primary(k)) for k in group]
            while pending:
                res = self.db.batch_get_item(RequestItems={self.table: {"Keys": pending}})
                out.extend(_from_ddb(item) for item in res.get("Responses", {}).get(self.table, []))
                unprocessed: Any = res.get("UnprocessedKeys", {}).get(self.table, {})
                pending = list(unprocessed.get("Keys", []))
        return out

    def _batch_delete(self, key_list: list[keys.Key]) -> None:
        for group in _chunks(key_list, 25):
            pending: list[Any] = [{"DeleteRequest": {"Key": _to_ddb(keys.primary(k))}} for k in group]
            while pending:
                res = self.db.batch_write_item(RequestItems={self.table: pending})
                pending = list(res.get("UnprocessedItems", {}).get(self.table, []))

    def _batch_put(self, records: list[tuple[keys.Key, str, Model]]) -> None:
        for group in _chunks(records, 25):
            pending: list[Any] = [
                {"PutRequest": {"Item": _to_ddb(_item(k, kind, r))}} for k, kind, r in group
            ]
            while pending:
                res = self.db.batch_write_item(RequestItems={self.table: pending})
                pending = list(res.get("UnprocessedItems", {}).get(self.table, []))

    def _query_raw(self, pk: str, sk_prefix: str, index: str | None = None) -> list[dict[str, Any]]:
        """Every item under pk whose sort key starts with sk_prefix ("" for the whole partition)."""
        pk_name, sk_name = ("GSI1PK", "GSI1SK") if index else ("PK", "SK")
        params: dict[str, Any] = {
            "TableName": self.table,
            "KeyConditionExpression": "#pk = :pk",
            "ExpressionAttributeNames": {"#pk": pk_name},
            "ExpressionAttributeValues": {":pk": {"S": pk}},
        }
        if sk_prefix:
            params["KeyConditionExpression"] += " AND begins_with(#sk, :sk)"
            params["ExpressionAttributeNames"]["#sk"] = sk_name
            params["ExpressionAttributeValues"][":sk"] = {"S": sk_prefix}
        if index:
            params["IndexName"] = index
        items: list[dict[str, Any]] = []
        while True:
            res = self.db.query(**params)
            items.extend(_raw_from_ddb(item) for item in res.get("Items", []))
            if "LastEvaluatedKey" not in res:
                return items
            params["ExclusiveStartKey"] = res["LastEvaluatedKey"]

    def _query_all(self, pk: str, sk_prefix: str, index: str | None = None) -> list[dict[str, Any]]:
        return [
            {k: v for k, v in item.items() if k not in _KEY_ATTRS}
            for item in self._query_raw(pk, sk_prefix, index)
        ]

    # ---- feature records (see records/) ------------------------------------------------------

    def get[M: Model](self, model: type[M], key: keys.Key) -> M | None:
        item = self._get(key)
        return model.model_validate(item) if item else None

    def query[M: Model](self, model: type[M], pk: str, sk_prefix: str, index: str | None = None) -> list[M]:
        return [model.model_validate(i) for i in self._query_all(pk, sk_prefix, index)]

    def put(self, *items: Model) -> None:
        """Writes records that say where they go (ENTITY and db_key()), batched when there are several."""
        if len(items) == 1:
            self._put_item(items[0].db_key(), items[0].ENTITY, items[0])
        elif items:
            self._batch_put([(r.db_key(), r.ENTITY, r) for r in items])

    def delete(self, *key_list: keys.Key) -> None:
        if len(key_list) == 1:
            self._delete(key_list[0])
        elif key_list:
            self._batch_delete(list(key_list))

    # ---- users --------------------------------------------------------------------------------

    def get_user(self, user_id: str) -> User | None:
        item = self._get(keys.user(user_id))
        return User.model_validate(item) if item else None

    def get_user_id_by_email(self, email: str) -> str | None:
        item = self._get(keys.email(email))
        return str(item["userId"]) if item else None

    def create_user(self, user: User) -> str:
        """Creates the user and its email mapping. Returns the existing userId if the email is mapped."""
        user = user.model_copy(update={"email": keys.normalize_email(user.email)})
        try:
            self.db.transact_write_items(
                TransactItems=[
                    self._tx_put(
                        {**keys.email(user.email), "entity": "email", "userId": user.user_id}, new=True
                    ),
                    self._tx_put(_item(keys.user(user.user_id), "user", user)),
                ]
            )
            return user.user_id
        except self.db.exceptions.TransactionCanceledException:
            # Two first requests raced; the other one won, so use its user.
            existing = self.get_user_id_by_email(user.email)
            if existing:
                return existing
            raise

    def update_user_name(self, user_id: str, name: str) -> None:
        self.db.update_item(
            TableName=self.table,
            Key=_to_ddb(keys.user(user_id)),
            UpdateExpression="SET #name = :name",
            ConditionExpression="attribute_exists(PK)",
            ExpressionAttributeNames={"#name": "name"},
            ExpressionAttributeValues={":name": {"S": name}},
        )

    def put_user(self, user: User) -> None:
        """Saves the profile (name, preferences, feed token). The email never changes."""
        self._put_item(keys.user(user.user_id), "user", user)

    # ---- API keys -----------------------------------------------------------------------------

    @staticmethod
    def _api_key_key(key: ApiKey) -> keys.Key:
        if key.kind != "company":
            return keys.connection_key(key.created_by, key.key_id)
        return keys.api_key(str(key.theater_id), key.key_id)

    def put_api_key(self, key: ApiKeyRecord) -> None:
        secret_hash = key.secret_hash
        owner = {"userId": key.created_by} if key.kind != "company" else {"theaterId": key.theater_id}
        self.db.transact_write_items(
            TransactItems=[
                self._tx_put(_item(self._api_key_key(key), "apiKey", key), new=True),
                self._tx_put(
                    {
                        **keys.api_key_secret(secret_hash),
                        "entity": "apiKeySecret",
                        **owner,
                        "keyId": key.key_id,
                    },
                    new=True,
                ),
            ]
        )

    def list_api_keys(self, theater_id: str) -> list[ApiKeyRecord]:
        items = self._query_all(f"THEATER#{theater_id}", keys.APIKEY_PREFIX)
        return [ApiKeyRecord.model_validate(i) for i in items]

    def list_connections(self, user_id: str) -> list[ApiKeyRecord]:
        items = self._query_all(f"USER#{user_id}", keys.APIKEY_PREFIX)
        return [ApiKeyRecord.model_validate(i) for i in items]

    def get_connection(self, user_id: str, key_id: str) -> ApiKeyRecord | None:
        item = self._get(keys.connection_key(user_id, key_id))
        return ApiKeyRecord.model_validate(item) if item else None

    def get_api_key_by_secret(self, secret_hash: str) -> ApiKeyRecord | None:
        pointer = self._get(keys.api_key_secret(secret_hash))
        if not pointer:
            return None
        if "userId" in pointer:
            key = keys.connection_key(str(pointer["userId"]), str(pointer["keyId"]))
        else:
            key = keys.api_key(str(pointer["theaterId"]), str(pointer["keyId"]))
        item = self._get(key)
        return ApiKeyRecord.model_validate(item) if item else None

    def delete_api_key(self, key: ApiKeyRecord) -> None:
        self._batch_delete([self._api_key_key(key), keys.api_key_secret(key.secret_hash)])

    def touch_api_key(self, key: ApiKey, at: str) -> None:
        self.db.update_item(
            TableName=self.table,
            Key=_to_ddb(self._api_key_key(key)),
            UpdateExpression="SET lastUsedAt = :at",
            ConditionExpression="attribute_exists(PK)",
            ExpressionAttributeValues={":at": {"S": at}},
        )

    def rotate_api_key_secret(self, key: ApiKeyRecord, new_hash: str) -> bool:
        """Swaps a key's secret (a connection's refresh token). False if the old one was already used."""
        try:
            self.db.transact_write_items(
                TransactItems=[
                    {
                        "Delete": {
                            "TableName": self.table,
                            "Key": _to_ddb(keys.api_key_secret(key.secret_hash)),
                            "ConditionExpression": "attribute_exists(PK)",
                        }
                    },
                    self._tx_put(
                        {
                            **keys.api_key_secret(new_hash),
                            "entity": "apiKeySecret",
                            "userId": key.created_by,
                            "keyId": key.key_id,
                        },
                        new=True,
                    ),
                    {
                        "Update": {
                            "TableName": self.table,
                            "Key": _to_ddb(self._api_key_key(key)),
                            "UpdateExpression": "SET secretHash = :h",
                            "ConditionExpression": "attribute_exists(PK)",
                            "ExpressionAttributeValues": {":h": {"S": new_hash}},
                        }
                    },
                ]
            )
        except self.db.exceptions.TransactionCanceledException:
            return False
        return True

    # ---- OAuth sign-in for apps ---------------------------------------------------------------

    def put_oauth_client(self, client: OAuthClient) -> None:
        self._put_item(keys.oauth_client(client.client_id), "oauthClient", client)

    def get_oauth_client(self, client_id: str) -> OAuthClient | None:
        item = self._get(keys.oauth_client(client_id))
        return OAuthClient.model_validate(item) if item else None

    def put_oauth_code(self, code: OAuthCode) -> None:
        self._put_item(keys.oauth_code(code.code_hash), "oauthCode", code)

    def take_oauth_code(self, code_hash: str) -> OAuthCode | None:
        """Deletes a code and returns it, so each code works once."""
        res = self.db.delete_item(
            TableName=self.table, Key=_to_ddb(keys.oauth_code(code_hash)), ReturnValues="ALL_OLD"
        )
        item = res.get("Attributes")
        return OAuthCode.model_validate(_from_ddb(item)) if item else None

    def put_oauth_token(self, token: OAuthToken) -> None:
        self._put_item(keys.oauth_token(token.token_hash), "oauthToken", token)

    def get_oauth_token(self, token_hash: str) -> OAuthToken | None:
        item = self._get(keys.oauth_token(token_hash))
        return OAuthToken.model_validate(item) if item else None

    def count_request(self, key_id: str, minute: int, expires_at: int) -> int:
        """Adds one to this key's count for the minute and returns the new count."""
        res = self.db.update_item(
            TableName=self.table,
            Key=_to_ddb(keys.rate(key_id, minute)),
            UpdateExpression="ADD #n :one SET expiresAt = :exp",
            ExpressionAttributeNames={"#n": "count"},
            ExpressionAttributeValues={":one": {"N": "1"}, ":exp": {"N": str(expires_at)}},
            ReturnValues="UPDATED_NEW",
        )
        return int(res["Attributes"]["count"]["N"])

    # ---- calendar feeds -----------------------------------------------------------------------

    def put_feed(self, token: str, user_id: str) -> None:
        self.db.put_item(**self._put({**keys.feed(token), "entity": "feed", "userId": user_id}))

    def get_feed_user_id(self, token: str) -> str | None:
        item = self._get(keys.feed(token))
        return str(item["userId"]) if item else None

    def delete_feed(self, token: str) -> None:
        self._delete(keys.feed(token))

    def get_users(self, user_ids: Iterable[str]) -> list[User]:
        return [
            User.model_validate(i) for i in self._batch_get([keys.user(u) for u in dict.fromkeys(user_ids)])
        ]

    # ---- theaters -----------------------------------------------------------------------------

    def create_theater(self, theater: Theater, admin_user_id: str, admin_title: str | None = None) -> None:
        self.db.transact_write_items(
            TransactItems=[
                self._tx_put(_item(keys.theater(theater.theater_id), "theater", theater), new=True),
                self._tx_put(self._admin_item(theater.theater_id, admin_user_id, admin_title)),
            ]
        )

    def _admin_item(self, theater_id: str, user_id: str, title: str | None) -> dict[str, Any]:
        item: dict[str, Any] = {
            **keys.theater_admin(theater_id, user_id),
            "entity": "theaterAdmin",
            "theaterId": theater_id,
            "userId": user_id,
        }
        if title:
            item["title"] = title
        return item

    def get_theater(self, theater_id: str) -> Theater | None:
        item = self._get(keys.theater(theater_id))
        return Theater.model_validate(item) if item else None

    def get_theaters(self, theater_ids: Iterable[str]) -> list[Theater]:
        refs = [keys.theater(t) for t in dict.fromkeys(theater_ids)]
        return [Theater.model_validate(i) for i in self._batch_get(refs)]

    def list_admin_theater_ids(self, user_id: str) -> list[str]:
        items = self._query_all(keys.user_gsi(user_id), keys.THEATER_PREFIX, index="GSI1")
        return [str(i["theaterId"]) for i in items]

    def is_theater_admin(self, theater_id: str, user_id: str) -> bool:
        return self._get(keys.theater_admin(theater_id, user_id)) is not None

    def list_admins(self, theater_id: str) -> list[tuple[str, str | None]]:
        """(userId, title) for each company admin."""
        items = self._query_all(keys.theater(theater_id)["PK"], keys.ADMIN_PREFIX)
        return [(str(i["userId"]), i.get("title")) for i in items]

    def put_admin(self, theater_id: str, user_id: str, title: str | None) -> None:
        self.db.put_item(**self._put(self._admin_item(theater_id, user_id, title)))

    def delete_admin(self, theater_id: str, user_id: str) -> None:
        self._delete(keys.theater_admin(theater_id, user_id))

    def list_theater_shows(self, theater_id: str) -> list[Show]:
        items = self._query_all(keys.theater(theater_id)["PK"], keys.SHOW_PREFIX)
        return [Show.model_validate(i) for i in items]

    # ---- shows --------------------------------------------------------------------------------

    def create_show(self, show: Show, creator: Membership) -> None:
        pointer = {
            **keys.show_pointer(show.show_id),
            "entity": "showPointer",
            "showId": show.show_id,
            "theaterId": show.theater_id,
        }
        self.db.transact_write_items(
            TransactItems=[
                self._tx_put(_show_item(show), new=True),
                self._tx_put(pointer),
                self._tx_put(_item(keys.member(creator.show_id, creator.user_id), "member", creator)),
            ]
        )

    def put_show(self, show: Show) -> None:
        self.db.put_item(**self._put(_show_item(show)))

    def get_show(self, show_id: str) -> Show | None:
        pointer = self._get(keys.show_pointer(show_id))
        if not pointer:
            return None
        item = self._get(keys.show(str(pointer["theaterId"]), show_id))
        return Show.model_validate(item) if item else None

    def get_shows(self, refs: Iterable[tuple[str, str]]) -> list[Show]:
        """refs are (theaterId, showId) pairs."""
        return [Show.model_validate(i) for i in self._batch_get([keys.show(t, s) for t, s in refs])]

    def load_show(self, show_id: str) -> ShowPartition:
        part = ShowPartition()
        # Longest prefix first, so one prefix that starts another can't take its records.
        features = sorted(_show_models().items(), key=lambda kv: -len(kv[0]))
        for item in self._query_raw(keys.show_pointer(show_id)["PK"], ""):
            sk = str(item["SK"])
            data = {k: v for k, v in item.items() if k not in _KEY_ATTRS}
            if sk.startswith(keys.MEMBER_PREFIX):
                part.members.append(Membership.model_validate(data))
            elif sk.startswith(keys.ACT_PREFIX):
                part.acts.append(Act.model_validate(data))
            elif sk.startswith(keys.SCENE_PREFIX):
                part.scenes.append(Scene.model_validate(data))
            elif sk.startswith(keys.CHAR_PREFIX):
                part.characters.append(Character.model_validate(data))
            elif sk.startswith(keys.APPEAR_PREFIX):
                part.appearances.append(Appearance.model_validate(data))
            elif sk.startswith(keys.CALL_PREFIX):
                part.calls.append(Call.model_validate(data))
            elif sk.startswith(keys.CHECKIN_PREFIX):
                part.checkins.append(CheckIn.model_validate(data))
            elif sk.startswith(keys.NOTICE_PREFIX):
                part.notices.append(Notice.model_validate(data))
            elif sk.startswith(keys.READ_PREFIX):
                part.reads.append(NoticeRead.model_validate(data))
            else:
                model = next((m for prefix, m in features if sk.startswith(prefix)), None)
                if model:
                    part.of(model).append(model.model_validate(data))
        part.acts.sort(key=lambda a: a.order)
        part.scenes.sort(key=lambda s: s.order)
        part.characters.sort(key=lambda c: c.order)
        return part

    # ---- memberships --------------------------------------------------------------------------

    def list_memberships(self, user_id: str) -> list[Membership]:
        items = self._query_all(keys.user_gsi(user_id), keys.SHOW_PREFIX, index="GSI1")
        return [Membership.model_validate(i) for i in items]

    def get_membership(self, show_id: str, user_id: str) -> Membership | None:
        item = self._get(keys.member(show_id, user_id))
        return Membership.model_validate(item) if item else None

    def list_members(self, show_id: str) -> list[Membership]:
        items = self._query_all(keys.show_pointer(show_id)["PK"], keys.MEMBER_PREFIX)
        return [Membership.model_validate(i) for i in items]

    def put_membership(self, membership: Membership) -> None:
        self._put_item(keys.member(membership.show_id, membership.user_id), "member", membership)

    def delete_membership(self, show_id: str, user_id: str) -> None:
        self._delete(keys.member(show_id, user_id))

    # ---- invites ------------------------------------------------------------------------------

    def put_invite(self, invite: Invite) -> None:
        self._put_item(keys.invite(invite.token), "invite", invite)

    def get_invite(self, token: str) -> Invite | None:
        item = self._get(keys.invite(token))
        return Invite.model_validate(item) if item else None

    def delete_invite(self, token: str) -> None:
        self._delete(keys.invite(token))

    # ---- script breakdown ---------------------------------------------------------------------

    def put_act(self, act: Act) -> None:
        self._put_item(keys.act(act.show_id, act.act_id), "act", act)

    def delete_act(self, show_id: str, act_id: str) -> None:
        self._delete(keys.act(show_id, act_id))

    def put_scene(self, scene: Scene) -> None:
        self._put_item(keys.scene(scene.show_id, scene.scene_id), "scene", scene)

    def delete_scene(self, show_id: str, scene_id: str, appearances: Iterable[Appearance]) -> None:
        self._batch_delete(
            [keys.scene(show_id, scene_id)]
            + [keys.appearance(show_id, a.scene_id, a.char_id) for a in appearances]
        )

    def put_character(self, character: Character) -> None:
        self._put_item(keys.character(character.show_id, character.char_id), "character", character)

    def delete_character(self, show_id: str, char_id: str, appearances: Iterable[Appearance]) -> None:
        self._batch_delete(
            [keys.character(show_id, char_id)]
            + [keys.appearance(show_id, a.scene_id, a.char_id) for a in appearances]
        )

    def put_appearance(self, appearance: Appearance) -> None:
        key = keys.appearance(appearance.show_id, appearance.scene_id, appearance.char_id)
        self._put_item(key, "appearance", appearance)

    def delete_appearance(self, show_id: str, scene_id: str, char_id: str) -> None:
        self._delete(keys.appearance(show_id, scene_id, char_id))

    # ---- calls --------------------------------------------------------------------------------

    def list_calls(self, show_id: str, start: str | None = None, end: str | None = None) -> list[Call]:
        """Calls in date order, optionally only those from start through end (YYYY-MM-DD)."""
        pk = keys.show_pointer(show_id)["PK"]
        if start is None and end is None:
            items = self._query_all(pk, keys.CALL_PREFIX)
        else:
            items = self._query_between(pk, f"CALL#{start or ''}", f"CALL#{end or '9999'}#~")
        return [Call.model_validate(i) for i in items]

    def _query_between(self, pk: str, low: str, high: str) -> list[dict[str, Any]]:
        params: dict[str, Any] = {
            "TableName": self.table,
            "KeyConditionExpression": "PK = :pk AND SK BETWEEN :lo AND :hi",
            "ExpressionAttributeValues": {":pk": {"S": pk}, ":lo": {"S": low}, ":hi": {"S": high}},
        }
        items: list[dict[str, Any]] = []
        while True:
            res = self.db.query(**params)
            items.extend(_from_ddb(item) for item in res.get("Items", []))
            if "LastEvaluatedKey" not in res:
                return items
            params["ExclusiveStartKey"] = res["LastEvaluatedKey"]

    def get_call(self, show_id: str, date: str, call_id: str) -> Call | None:
        item = self._get(keys.call(show_id, date, call_id))
        return Call.model_validate(item) if item else None

    def put_call(self, call: Call, previous_date: str | None = None) -> None:
        """Saves a call; moving it to another date moves its item, since the date is in the key."""
        if previous_date and previous_date != call.date:
            self.db.transact_write_items(
                TransactItems=[
                    {
                        "Delete": {
                            "TableName": self.table,
                            "Key": _to_ddb(keys.call(call.show_id, previous_date, call.call_id)),
                        }
                    },
                    self._tx_put(_item(keys.call(call.show_id, call.date, call.call_id), "call", call)),
                ]
            )
        else:
            self._put_item(keys.call(call.show_id, call.date, call.call_id), "call", call)

    def delete_call(self, show_id: str, date: str, call_id: str) -> None:
        self._delete(keys.call(show_id, date, call_id))

    def active_shows(self) -> list[Show]:
        """Every show that isn't archived, in every company, for the hourly reminder job. One Query on GSI1,
        so its cost follows the number of live shows, not everything ever stored."""
        self._index_existing_shows()
        return [
            Show.model_validate(i)
            for i in self._query_all(keys.ACTIVE_SHOWS_GSI, keys.SHOW_PREFIX, index="GSI1")
        ]

    def _index_existing_shows(self) -> None:
        """Shows saved before the active-shows index existed aren't in it. The first run after deploy finds
        them with one Scan, rewrites them with their index attributes, and leaves a marker so this never
        runs again."""
        marker = keys.migration("active-shows-index")
        if self._get(marker):
            return
        params: dict[str, Any] = {
            "TableName": self.table,
            "FilterExpression": "#e = :show",
            "ExpressionAttributeNames": {"#e": "entity"},
            "ExpressionAttributeValues": {":show": {"S": "show"}},
        }
        while True:
            res = self.db.scan(**params)
            for item in res.get("Items", []):
                show = Show.model_validate(_from_ddb(item))
                if show.status != "archived" and "GSI1PK" not in item:
                    self.put_show(show)
            if "LastEvaluatedKey" not in res:
                break
            params["ExclusiveStartKey"] = res["LastEvaluatedKey"]
        self.db.put_item(
            TableName=self.table, Item=_to_ddb({**marker, "entity": "migration", "ranAt": now_iso()})
        )

    # ---- callboard ----------------------------------------------------------------------------

    def put_notice(self, notice: Notice) -> None:
        self._put_item(keys.notice(notice.show_id, notice.notice_id), "notice", notice)

    def delete_notice(self, show_id: str, notice_id: str, reads: Iterable[NoticeRead]) -> None:
        self._batch_delete(
            [
                keys.notice(show_id, notice_id),
                *(keys.notice_read(show_id, notice_id, r.user_id) for r in reads),
            ]
        )

    def put_notice_read(self, read: NoticeRead) -> None:
        self._put_item(keys.notice_read(read.show_id, read.notice_id, read.user_id), "noticeRead", read)

    # ---- line notes ---------------------------------------------------------------------------

    def list_line_note_sets(self, show_id: str) -> list[LineNoteSet]:
        items = self._query_all(keys.show_pointer(show_id)["PK"], keys.NOTESET_PREFIX)
        return [LineNoteSet.model_validate(i) for i in items]

    def get_line_note_set(self, show_id: str, set_id: str) -> LineNoteSet | None:
        item = self._get(keys.line_note_set(show_id, set_id))
        return LineNoteSet.model_validate(item) if item else None

    def put_line_note_set(self, note_set: LineNoteSet) -> None:
        self._put_item(keys.line_note_set(note_set.show_id, note_set.set_id), "lineNoteSet", note_set)

    def list_line_notes(self, show_id: str, set_id: str) -> list[LineNote]:
        items = self._query_all(keys.show_pointer(show_id)["PK"], f"{keys.LINENOTE_PREFIX}{set_id}#")
        return [LineNote.model_validate(i) for i in items]

    def put_line_notes(self, notes: list[LineNote]) -> None:
        self._batch_put([(keys.line_note(n.show_id, n.set_id, n.note_id), "lineNote", n) for n in notes])

    def delete_line_note(self, show_id: str, set_id: str, note_id: str) -> None:
        self._delete(keys.line_note(show_id, set_id, note_id))

    def list_line_note_reads(self, show_id: str, set_id: str) -> list[LineNoteRead]:
        items = self._query_all(keys.show_pointer(show_id)["PK"], f"{keys.NOTEREAD_PREFIX}{set_id}#")
        return [LineNoteRead.model_validate(i) for i in items]

    def put_line_note_read(self, read: LineNoteRead) -> None:
        self._put_item(keys.line_note_read(read.show_id, read.set_id, read.user_id), "lineNoteRead", read)

    def delete_line_note_set(self, show_id: str, set_id: str) -> None:
        """The set, every note in it, and who opened it."""
        doomed = [keys.line_note(show_id, set_id, n.note_id) for n in self.list_line_notes(show_id, set_id)]
        doomed += [
            keys.line_note_read(show_id, set_id, r.user_id)
            for r in self.list_line_note_reads(show_id, set_id)
        ]
        self._batch_delete(doomed)
        self._delete(keys.line_note_set(show_id, set_id))

    # ---- departments and reports --------------------------------------------------------------

    def put_show_departments(self, record: ShowDepartments) -> None:
        self._put_item(keys.show_departments(record.show_id), "showDepartments", record)

    def get_dept_note(self, show_id: str, note_id: str) -> DeptNote | None:
        item = self._get(keys.dept_note(show_id, note_id))
        return DeptNote.model_validate(item) if item else None

    def put_dept_notes(self, notes: list[DeptNote]) -> None:
        self._batch_put([(keys.dept_note(n.show_id, n.note_id), "deptNote", n) for n in notes])

    def delete_dept_notes(self, show_id: str, note_ids: list[str]) -> None:
        self._batch_delete([keys.dept_note(show_id, i) for i in note_ids])

    def get_report(self, show_id: str, report_id: str) -> Report | None:
        item = self._get(keys.report(show_id, report_id))
        return Report.model_validate(item) if item else None

    def put_report(self, report: Report) -> None:
        self._put_item(keys.report(report.show_id, report.report_id), "report", report)

    def delete_report(self, show_id: str, report_id: str) -> None:
        self._delete(keys.report(show_id, report_id))

    # ---- costumes and props -------------------------------------------------------------------

    def list_show_items(self, show_id: str) -> list[ShowItem]:
        items = self._query_all(keys.show_pointer(show_id)["PK"], keys.ITEM_PREFIX)
        return sorted((ShowItem.model_validate(i) for i in items), key=lambda i: i.name.lower())

    def get_show_item(self, show_id: str, item_id: str) -> ShowItem | None:
        item = self._get(keys.show_item(show_id, item_id))
        return ShowItem.model_validate(item) if item else None

    def put_show_item(self, item: ShowItem) -> None:
        self._put_item(keys.show_item(item.show_id, item.item_id), "showItem", item)

    def put_show_items(self, items: list[ShowItem]) -> None:
        self._batch_put([(keys.show_item(i.show_id, i.item_id), "showItem", i) for i in items])

    def delete_show_item(self, show_id: str, item_id: str) -> None:
        self._delete(keys.show_item(show_id, item_id))

    def list_costume_needs(self, show_id: str) -> list[CostumeNeeds]:
        items = self._query_all(keys.show_pointer(show_id)["PK"], keys.NEEDS_PREFIX)
        return [CostumeNeeds.model_validate(i) for i in items]

    def get_costume_needs(self, show_id: str, user_id: str) -> CostumeNeeds | None:
        item = self._get(keys.costume_needs(show_id, user_id))
        return CostumeNeeds.model_validate(item) if item else None

    def put_costume_needs(self, needs: CostumeNeeds) -> None:
        self._put_item(keys.costume_needs(needs.show_id, needs.user_id), "costumeNeeds", needs)

    def list_stock(self, theater_id: str) -> list[StockItem]:
        items = self._query_all(keys.theater(theater_id)["PK"], keys.STOCK_PREFIX)
        return sorted((StockItem.model_validate(i) for i in items), key=lambda i: i.name.lower())

    def get_stock_item(self, theater_id: str, item_id: str) -> StockItem | None:
        item = self._get(keys.stock_item(theater_id, item_id))
        return StockItem.model_validate(item) if item else None

    def put_stock_item(self, item: StockItem) -> None:
        self._put_item(keys.stock_item(item.theater_id, item.item_id), "stockItem", item)

    def put_stock_items(self, items: list[StockItem]) -> None:
        self._batch_put([(keys.stock_item(i.theater_id, i.item_id), "stockItem", i) for i in items])

    def delete_stock_item(self, theater_id: str, item_id: str) -> None:
        self._delete(keys.stock_item(theater_id, item_id))

    def list_keepers(self, theater_id: str) -> list[Keeper]:
        items = self._query_all(keys.theater(theater_id)["PK"], keys.KEEPER_PREFIX)
        return [Keeper.model_validate(i) for i in items]

    def get_keeper(self, theater_id: str, user_id: str) -> Keeper | None:
        item = self._get(keys.keeper(theater_id, user_id))
        return Keeper.model_validate(item) if item else None

    def list_kept_theater_ids(self, user_id: str) -> list[str]:
        items = self._query_all(keys.user_gsi(user_id), keys.KEEPER_PREFIX, index="GSI1")
        return [str(i["theaterId"]) for i in items]

    def put_keeper(self, keeper: Keeper) -> None:
        self._put_item(keys.keeper(keeper.theater_id, keeper.user_id), "keeper", keeper)

    def delete_keeper(self, theater_id: str, user_id: str) -> None:
        self._delete(keys.keeper(theater_id, user_id))

    def get_measurements(self, user_id: str) -> Measurements | None:
        item = self._get(keys.measurements(user_id))
        return Measurements.model_validate(item) if item else None

    def get_many_measurements(self, user_ids: Iterable[str]) -> list[Measurements]:
        refs = [keys.measurements(u) for u in dict.fromkeys(user_ids)]
        return [Measurements.model_validate(i) for i in self._batch_get(refs)]

    def put_measurements(self, m: Measurements) -> None:
        self._put_item(keys.measurements(m.user_id), "measurements", m)

    # ---- any feature's records under a show ---------------------------------------------------

    def put_show_record(self, record: Model, sort_id: str = "") -> None:
        """Stores a model that sets SHOW_PREFIX at SHOW#<showId> / <prefix><sort_id>. It needs a show_id."""
        prefix = type(record).__dict__.get("SHOW_PREFIX")
        assert prefix, f"{type(record).__name__} has no SHOW_PREFIX"
        show_id = str(getattr(record, "show_id"))  # noqa: B009 (any feature model)
        kind = type(record).__name__[0].lower() + type(record).__name__[1:]
        self._put_item({"PK": f"SHOW#{show_id}", "SK": f"{prefix}{sort_id}"}, kind, record)

    def delete_show_record(self, model: type[Model], show_id: str, sort_id: str = "") -> None:
        self._delete({"PK": f"SHOW#{show_id}", "SK": f"{model.__dict__['SHOW_PREFIX']}{sort_id}"})

    # ---- check-ins ----------------------------------------------------------------------------

    def list_checkins(self, show_id: str, date: str | None = None) -> list[CheckIn]:
        prefix = f"CHECKIN#{date}#" if date else keys.CHECKIN_PREFIX
        return [CheckIn.model_validate(i) for i in self._query_all(keys.show_pointer(show_id)["PK"], prefix)]

    def put_checkin(self, checkin: CheckIn) -> None:
        self._put_item(keys.checkin(checkin.show_id, checkin.date, checkin.user_id), "checkin", checkin)

    def delete_checkin(self, show_id: str, date: str, user_id: str) -> None:
        self._delete(keys.checkin(show_id, date, user_id))

    # ---- conflicts ----------------------------------------------------------------------------

    def get_conflicts(self, user_id: str) -> tuple[list[WeeklyConflict], list[DateConflict]]:
        weekly: list[WeeklyConflict] = []
        dates: list[DateConflict] = []
        for item in self._query_raw(keys.user(user_id)["PK"], keys.CONFLICT_PREFIX):
            data = {k: v for k, v in item.items() if k not in _KEY_ATTRS}
            if str(item["SK"]).startswith("CONFLICT#WEEKLY#"):
                weekly.append(WeeklyConflict.model_validate(data))
            else:
                dates.append(DateConflict.model_validate(data))
        weekly.sort(key=lambda w: w.weekday)
        dates.sort(key=lambda d: d.date)
        return weekly, dates

    def put_weekly_conflict(self, conflict: WeeklyConflict) -> None:
        self._put_item(keys.weekly_conflict(conflict.user_id, conflict.weekday), "weeklyConflict", conflict)

    def delete_weekly_conflict(self, user_id: str, weekday: int) -> None:
        self._delete(keys.weekly_conflict(user_id, weekday))

    def put_date_conflict(self, conflict: DateConflict) -> None:
        self._put_item(keys.date_conflict(conflict.user_id, conflict.date), "dateConflict", conflict)

    def delete_date_conflict(self, user_id: str, date: str) -> None:
        self._delete(keys.date_conflict(user_id, date))

    # ---- push devices -------------------------------------------------------------------------

    def list_push_devices(self, user_id: str) -> list[PushDevice]:
        items = self._query_all(keys.user(user_id)["PK"], keys.DEVICE_PREFIX)
        return sorted((PushDevice.model_validate(i) for i in items), key=lambda d: d.created_at)

    def put_push_device(self, device: PushDevice) -> None:
        self._put_item(keys.push_device(device.user_id, device.device_id), "pushDevice", device)

    def delete_push_device(self, user_id: str, device_id: str) -> None:
        self._delete(keys.push_device(user_id, device_id))

    def touch_push_device(self, user_id: str, device_id: str, at: str) -> None:
        # Removed while we were sending: nothing to update.
        with contextlib.suppress(self.db.exceptions.ConditionalCheckFailedException):
            self.db.update_item(
                TableName=self.table,
                Key=_to_ddb(keys.push_device(user_id, device_id)),
                UpdateExpression="SET lastSentAt = :at",
                ConditionExpression="attribute_exists(PK)",
                ExpressionAttributeValues={":at": {"S": at}},
            )

    # ---- magic links --------------------------------------------------------------------------

    def get_magic_link(self, email: str) -> MagicLinkRecord | None:
        item = self._get(keys.magic_link(email))
        return MagicLinkRecord.model_validate(item) if item else None

    def put_magic_link(self, record: MagicLinkRecord) -> None:
        record = record.model_copy(update={"email": keys.normalize_email(record.email)})
        self._put_item(keys.magic_link(record.email), "magicLink", record)

    def consume_magic_link(self, email: str, code_hash: str) -> bool:
        """Deletes the record only if it still holds this hash, so a code can be redeemed once."""
        try:
            self.db.delete_item(
                TableName=self.table,
                Key=_to_ddb(keys.magic_link(email)),
                ConditionExpression="codeHash = :hash",
                ExpressionAttributeValues={":hash": {"S": code_hash}},
            )
            return True
        except self.db.exceptions.ConditionalCheckFailedException:
            return False

    # ---- blocking and the personal notebook ---------------------------------------------------
    # Read through load_show (part.of(BlockingBeat) and so on); these only write.

    def put_blocking_beats(self, beats: list[BlockingBeat]) -> None:
        self._batch_put([(keys.blocking_beat(b.show_id, b.beat_id), "blockingBeat", b) for b in beats])

    def delete_blocking_beat(self, show_id: str, beat_id: str) -> None:
        self._delete(keys.blocking_beat(show_id, beat_id))

    def put_blocking_seen(self, seen: list[BlockingSeen]) -> None:
        self._batch_put(
            [(keys.blocking_seen(s.show_id, s.user_id, s.scene_id), "blockingSeen", s) for s in seen]
        )

    def put_my_blocking_note(self, note: MyBlockingNote) -> None:
        self._put_item(
            keys.my_blocking_note(note.show_id, note.user_id, note.note_id), "myBlockingNote", note
        )

    def delete_my_blocking_note(self, show_id: str, user_id: str, note_id: str) -> None:
        self._delete(keys.my_blocking_note(show_id, user_id, note_id))

    def put_personal_note(self, note: PersonalNote) -> None:
        self._put_item(keys.personal_note(note.show_id, note.user_id, note.note_id), "personalNote", note)

    def delete_personal_note(self, show_id: str, user_id: str, note_id: str) -> None:
        self._delete(keys.personal_note(show_id, user_id, note_id))

    # ---- places calls -------------------------------------------------------------------------

    def get_places_night(self, show_id: str, date: str) -> PlacesNight | None:
        item = self._get(keys.places_night(show_id, date))
        return PlacesNight.model_validate(item) if item else None

    def list_places_nights(self, show_id: str) -> list[PlacesNight]:
        items = self._query_all(keys.show_pointer(show_id)["PK"], "PLACES#")
        return sorted((PlacesNight.model_validate(i) for i in items), key=lambda n: n.date)

    def put_places_night(self, night: PlacesNight) -> None:
        self._put_item(keys.places_night(night.show_id, night.date), "placesNight", night)


# The app and Lambdas depend on this name; tests run it against moto's DynamoDB.
Store = DynamoStore
