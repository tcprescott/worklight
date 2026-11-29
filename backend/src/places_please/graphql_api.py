"""GraphQL at /api/graphql: the same service layer as REST, signed in with an API key.

Reads cover the company, its shows, breakdowns, people, conflicts, the schedule and the callboard. Writes
(read and write keys only) cover building and publishing the schedule, posting notices, and the strike
checklist."""

from typing import Any

import strawberry
from fastapi import Request
from strawberry.fastapi import GraphQLRouter

from places_please.gql import GqlContext, gated_fields, root_types
from places_please.services import features
from places_please.services.apikeys import principal_for
from places_please.services.base import Ctx, ServiceError


class _ServiceErrors(strawberry.extensions.SchemaExtension):
    """Service errors come back as plain messages in GraphQL errors, like the REST error field."""

    def on_execute(self) -> Any:
        yield
        result = self.execution_context.result
        if result and result.errors:
            for error in result.errors:
                original = error.original_error
                if isinstance(original, ServiceError):
                    error.message = original.message
                    error.extensions = {"status": original.status}


_GATED = gated_fields()


class _FeatureSwitches(strawberry.extensions.SchemaExtension):
    """A feature module's top-level fields are refused while the show's company has that feature off."""

    def resolve(self, _next: Any, root: Any, info: Any, *args: Any, **kwargs: Any) -> Any:
        if info.path.prev is None and (feature := _GATED.get(info.field_name)):
            show_id = kwargs.get("showId", kwargs.get("show_id"))
            if show_id is not None:
                features.require_show(info.context.ctx, str(show_id), feature)
        return _next(root, info, *args, **kwargs)


Query, Mutation = root_types()
schema = strawberry.Schema(query=Query, mutation=Mutation, extensions=[_ServiceErrors, _FeatureSwitches])


def graphql_router(ctx: Ctx) -> GraphQLRouter[GqlContext, None]:
    def context(request: Request) -> GqlContext:
        return GqlContext(ctx=ctx, principal=principal_for(ctx, request.headers.get("authorization")))

    return GraphQLRouter(schema, context_getter=context, graphql_ide=None)
