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

### Company feature switches

Anything beyond the core (scheduling, conflicts, breakdown, reminders, callboard, contacts, attendance,
reports, places and safety) gets a per-company switch, so a small company sees a simple app:

- Declare it in the feature's service module:
  `FEATURE = features.register(features.Toggle(name="strike", label=..., hint=..., default=False))`.
  `plans=("paid",)` limits it to a plan (a premium feature); leave it out for every plan.
- Set `FEATURE = "strike"` at the top of the feature's REST, MCP and GraphQL modules. Every route with a
  `show_id` or `theater_id` is refused while the company has it off, on `/api` and `/api/v1`; MCP tools
  are refused through `t.scoped`, and GraphQL top-level fields by their `showId` argument. Routes with
  neither (public token links) check `features.show_on(ctx, show, FEATURE)` in the service.
- An `AccessGrant` belonging to it sets `feature="strike"` so its tick hides with it.
- On the web, set `switch: "strike"` on the feature's `Feature`; its pages, tabs, cards and panels follow.

Companies store only the switches their admins changed (`Theater.features`), so a new feature starts at its
default everywhere. Tests run with every feature on; mark a test `@pytest.mark.feature_defaults` to get the
real defaults.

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

- `switch`: the company feature switch it needs on (see above). Leave out for core features.

- `showPages`: pages at `/shows/{showId}/<page>`, with who may open them (staff only by default).
- `staffTabs`: pages in the staff nav. Give each a `group` (`rehearsals`, `company`, `production` or `shownight`), an
  `order` within it (Schedule 10, Breakdown 20, People 30), and an icon no other tab uses. A new tab doesn't add to
  the phone's tab bar: the bar keeps four tabs chosen by the show's phase (`PRIMARY` in `web/src/shell.tsx`), and
  everything else is listed by group in More on phones and in group menus on desktop.
- `companyPages` and `companyPanels`: pages at `/c/{theaterId}/<page>` and panels on company home.
- `accountCards`, `showHome` and `myCalls`: cards placed by `order` among those pages' own sections.

Put the feature's API calls in `web/src/features/<feature>/api.ts`, using `request` and friends from
`web/src/http.ts`, and its type aliases there too rather than in `types.ts`.

## Generated files

`backend/openapi.json` and `web/src/api-types.ts` are generated, not committed. `npm run dev`, `build` and
`typecheck` regenerate them first (`npm run gen:api` does it by hand), so they never conflict.
