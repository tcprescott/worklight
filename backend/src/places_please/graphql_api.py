"""GraphQL at /api/graphql: the same service layer as REST, signed in with an API key.

Reads cover the company, its shows, breakdowns, people, conflicts, the schedule and the callboard. Writes
(read and write keys only) cover building and publishing the schedule, posting notices, and the strike
checklist."""

from typing import Any

import strawberry
from fastapi import Request
from strawberry.fastapi import GraphQLRouter

from places_please.gql import GqlContext, root_types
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


Query, Mutation = root_types()
schema = strawberry.Schema(query=Query, mutation=Mutation, extensions=[_ServiceErrors])


def graphql_router(ctx: Ctx) -> GraphQLRouter[GqlContext, None]:
    def context(request: Request) -> GqlContext:
        return GqlContext(ctx=ctx, principal=principal_for(ctx, request.headers.get("authorization")))

    return GraphQLRouter(schema, context_getter=context, graphql_ide=None)
