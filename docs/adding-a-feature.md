# Adding a feature

Features plug in from their own files, so two features built at the same time don't edit the same lines.
If you find yourself adding a line to a shared list, there's probably a hook for it below.

## Backend

| What | Where | How it's found |
| --- | --- | --- |
| REST routes | `backend/src/places_please/rest/<feature>.py` with `router(ctx, current_user, base="/api")` | Every module in `places_please.rest` with a `router`. Set `PUBLIC_API = False` to keep it off `/api/v1` (API keys). `extra_routers(ctx, current_user)` adds routers outside that pattern. |
| MCP tools | `backend/src/places_please/mcp_tools/<feature>.py` with `register(t: Tools)` | Every module in `places_please.mcp_tools`. Use `t.tool(description=...)`, `t.who()`, `t.scoped(show_id)`, `t.write()`. |
| GraphQL | `backend/src/places_please/gql/<feature>.py` with a strawberry `Query` and/or `Mutation` class | Every module in `places_please.gql`, merged into one schema. |
| Records under a show | A model in `models.py` with `SHOW_PREFIX = "THING#"` | `store.load_show` hands them out as `part.of(Thing)`. No `ShowPartition` field or `load_show` branch needed. |
| Per-member access | `member_access.register(AccessGrant(name=..., label=..., hint=..., roles=...))` in the feature's service module | The People edit dialog shows a tick for it (unless `in_member_dialog=False`); check it with `membership.has(name)`. |
| Sample data | `dev/seeds/<feature>.py` with `seed(ctx, director, users)` and `ORDER` | Every module in `dev/seeds`, lowest `ORDER` first. |

`models.py`, `keys.py` and the store's methods are still shared files: add your feature's block as its own
section rather than in the middle of someone else's, which keeps any conflict to a trivial one.

## Web app

Make `web/src/features/<feature>/index.tsx` default-export a `Feature` (see `web/src/features/registry.ts`):

- `showPages`: pages at `/shows/{showId}/<page>`, with who may open them (staff only by default).
- `staffTabs`: tabs in the staff shell, placed by `order` (Schedule 10, Breakdown 20, People 30).
- `companyPages` and `companyPanels`: pages at `/c/{theaterId}/<page>` and panels on company home.
- `accountCards`, `showHome` and `myCalls`: cards placed by `order` among those pages' own sections.

Put the feature's API calls in `web/src/features/<feature>/api.ts`, using `request` and friends from
`web/src/http.ts`, and its type aliases there too rather than in `types.ts`.

## Generated files

`backend/openapi.json` and `web/src/api-types.ts` are generated, not committed. `npm run dev`, `build` and
`typecheck` regenerate them first (`npm run gen:api` does it by hand), so they never conflict.
