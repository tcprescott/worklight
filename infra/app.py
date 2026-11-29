import os
from pathlib import Path

import aws_cdk as cdk

from places_please_infra.github import GithubDeployStack
from places_please_infra.stack import FacebookSignIn, GoogleSignIn, PlacesPleaseStack, Settings

app = cdk.App()


def ctx(key: str) -> str | None:
    value = app.node.try_get_context(key)
    return value.strip() if isinstance(value, str) and value.strip() else None


from_email = ctx("fromEmail")
if not from_email:
    raise SystemExit(
        'Set the "fromEmail" context value (cdk.json or -c fromEmail=...) to an address SES can send from.'
    )

google_client_id, google_secret = ctx("googleClientId"), ctx("googleClientSecretName")
facebook_app_id, facebook_secret = ctx("facebookAppId"), ctx("facebookAppSecretName")

env = cdk.Environment(
    account=os.environ.get("CDK_DEFAULT_ACCOUNT"),
    region=os.environ.get("CDK_DEFAULT_REGION", "us-east-1"),
)

# Each environment is its own stack: PlacesPlease-staging now, PlacesPlease-production when it's ready.
stage = ctx("stage") or "staging"

PlacesPleaseStack(
    app,
    f"PlacesPlease-{stage}",
    env=env,
    settings=Settings(
        from_email=from_email,
        ses_domain=ctx("sesDomain"),
        app_url=ctx("appUrl"),
        cognito_domain_prefix=ctx("cognitoDomainPrefix"),
        google=GoogleSignIn(google_client_id, google_secret) if google_client_id and google_secret else None,
        facebook=(
            FacebookSignIn(facebook_app_id, facebook_secret) if facebook_app_id and facebook_secret else None
        ),
        alert_email=ctx("alertEmail"),
        contact_email=ctx("contactEmail"),
        monthly_budget_usd=float(app.node.try_get_context("monthlyBudgetUsd") or 5),
        web_dist_path=Path(__file__).resolve().parent.parent / "web" / "dist",
        apple_team_id=ctx("appleTeamId"),
        android_cert_sha256=tuple(
            fp.strip().upper() for fp in (ctx("androidCertSha256") or "").split(",") if fp.strip()
        ),
    ),
)

# One-time per environment: the role the Deploy workflow assumes (see README, "Deploying from GitHub").
GithubDeployStack(
    app,
    f"PlacesPleaseGithubDeploy-{stage}",
    env=env,
    environment=stage,
    repo=ctx("githubRepo") or "tcprescott/places-please",
    existing_provider_arn=ctx("githubOidcProviderArn"),
)

app.synth()
