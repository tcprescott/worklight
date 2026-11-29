# Usage telemetry

Places, Please records how people use the app so we can see which features matter. It stays in our own AWS
account: no third-party analytics, no cookies, and it costs only CloudWatch log ingestion (a few cents a month).

## What is recorded

Every record is one JSON line in the API function's log group (`ApiFunctionLogs`), kept **90 days**.

| `usage` | Source | Fields |
| --- | --- | --- |
| `request` | Backend middleware (`places_please/app.py`, `places_please/usage.py`), one per API call. Always on. | `method`, `route` (template such as `/api/shows/{show_id}/calls`), `status`, `ms`, `via` (`app`, `api_key`, `graphql`, `mcp`, `oauth`), `user`, `theater`, `show` |
| `event` | Web app (`web/src/lib/telemetry.ts`) via `POST /api/events`. Off for people who turn off **Account > Usage data**. | `name` (`screen` or a key action such as `schedule_published`), `screen` (pattern such as `/shows/:show/schedule`), `role`, `user`, `theater`, `show`, `session` (random per tab), `at`, optional `props` |

People are identified by their Places, Please user id only. Records never hold names, emails, typed text or
anything from the safety form. Keep it that way when adding events.

## Adding a key action

- If it's an API call, add a row to `ACTIONS` in `web/src/lib/telemetry.ts` (method, path pattern, name).
- If it happens only in the browser, call `track("snake_case_name")` where it happens.

## Looking at the data

CloudWatch console > Logs Insights > Saved queries > `Places, Please usage/<stack>/...`. The queries are defined in
`USAGE_QUERIES` in `infra/places_please_infra/stack.py`: screens by role, key actions by role, daily active people,
weekly active companies, API routes by use and speed, server errors, calls by door, and one person's activity.
