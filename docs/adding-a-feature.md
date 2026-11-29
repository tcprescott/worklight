# Adding a feature

Features plug in from their own files, so two features built at the same time don't edit the same lines.
If you find yourself adding a line to a shared list, there's probably a hook for it below.

## Backend

| What | Where | How it's found |
| --- | --- | --- |
| REST routes | `backend/src/places_please/rest/<feature>.py` with `router(ctx, current_user, base="/api")` | Every module in `places_please.rest` with a `router`. Set `PUBLIC_API = False` to keep it off `/api/v1` (API keys). `extra_routers(ctx, current_user)` adds routers outside that pattern. |
| MCP tools | `backend/src/places_please/mcp_tools/<feature>.py` with `register(t: Tools)` | Every module in `places_please.mcp_tools`. Use `t.tool(description=...)`, `t.who()`, `t.scoped(show_id)`, `t.write()`. |
| GraphQL | `backend/src/places_please/gql/<feature>.py` with a strawberry `Query` and/or `Mutation` class | Every module in `places_please.gql`, merged into one schema. |
| Stored records | `backend/src/places_please/records/<feature>.py`: the models, their key functions, and any reads that need more than one call | Every module in `places_please.records`. See below. |
| Per-member access | `member_access.register(AccessGrant(name=..., label=..., hint=..., roles=...))` in the feature's service module | The People edit dialog shows a tick for it (unless `in_member_dialog=False`); check it with `membership.has(name)`. |
| Sample data | `dev/seeds/<feature>.py` with `seed(ctx, director, users)` and `ORDER` | Every module in `dev/seeds`, lowest `ORDER` first. |

### Stored records

Leave `models.py`, `keys.py` and `store.py` alone: they hold the core records (shows, people, calls,
breakdown). A feature's records live in `records/<feature>.py` (`records/strike.py` is the example):

- Each model subclasses `Model`, sets `ENTITY = "thing"` and defines `db_key()` from a key function in
  the same file. Then `ctx.store.put(*things)`, `ctx.store.get(Thing, key)`,
  `ctx.store.query(Thing, pk, "THING#")` and `ctx.store.delete(*keys)` work with no new store methods.
- A model kept under a show (PK `SHOW#<showId>`) also sets `SHOW_PREFIX = "THING#"`, and
  `store.load_show` hands its records out as `part.of(Thing)`.
- List the rows you add in the module docstring, the way `keys.py` lists the core ones. A test checks that
  no two features claim the same prefix.
- API shapes (views, request bodies) stay in the feature's service module.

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
