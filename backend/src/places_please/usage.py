"""Usage telemetry: how people actually use Places, Please.

Each record is one JSON line on stdout. In Lambda that lands in the API function's log group, which keeps
it 90 days; CloudWatch Logs Insights reads the JSON fields directly (saved queries are in the stack). This
costs only log ingestion, a few cents a month, with no metrics or third-party service.

Records name people only by their Places, Please user id, and companies and shows by theirs. Never put names,
emails, free text or anything from the safety form in a record.

Two kinds, told apart by the `usage` field:
- "request": one per API call (route template, status, time taken, who). Always on.
- "event": screens and key actions the web app reports. Skipped for people who turned analytics off.
"""

import contextlib
import json
import sys
from collections.abc import Callable, Mapping
from typing import Any

from places_please import ids


def _stdout(line: str) -> None:
    sys.stdout.write(line + "\n")
    sys.stdout.flush()


# Tests swap this to collect records.
write: Callable[[str], None] = _stdout


def emit(kind: str, **fields: Any) -> None:
    record = {"usage": kind, "ts": ids.now_iso(), **{k: v for k, v in fields.items() if v is not None}}
    # Telemetry must never break a request.
    with contextlib.suppress(Exception):
        write(json.dumps(record, separators=(",", ":"), default=str))


def via_for(path: str) -> str:
    """Which door a request came through: the web app, an API key, GraphQL or MCP."""
    if path.startswith("/api/v1/"):
        return "api_key"
    if path.startswith("/api/graphql"):
        return "graphql"
    if path.startswith("/mcp"):
        return "mcp"
    if path.startswith(("/oauth/", "/.well-known/")):
        return "oauth"
    return "app"


def log_request(scope: Mapping[str, Any], status: int, ms: float, user_id: str | None) -> None:
    path: str = scope.get("path", "")
    route = scope.get("route")
    params = scope.get("path_params") or {}
    emit(
        "request",
        method=scope.get("method"),
        # The template ("/api/shows/{show_id}/calls"), never the raw path, so ids and tokens stay out.
        route=getattr(route, "path", None) or "unmatched",
        status=status,
        ms=round(ms, 1),
        via=via_for(path),
        user=user_id,
        theater=params.get("theater_id"),
        show=params.get("show_id"),
    )
