import json

import aws_cdk as cdk
import pytest
from aws_cdk.assertions import Match, Template

from places_please_infra.stack import (
    APP_ID,
    APP_ORIGINS,
    FacebookSignIn,
    GoogleSignIn,
    PlacesPleaseStack,
    Settings,
    apple_app_site_association,
    asset_links,
)


def synth(**overrides: object) -> Template:
    # Skip bundling: these tests check the template, not the Lambda bundle.
    app = cdk.App(context={"aws:cdk:bundling-stacks": []})
    settings = Settings(from_email="no-reply@places-please.test", **overrides)  # type: ignore[arg-type]
    stack = PlacesPleaseStack(
        app, "Test", env=cdk.Environment(account="123456789012", region="us-east-1"), settings=settings
    )
    return Template.from_stack(stack)


@pytest.fixture(scope="module")
def template() -> Template:
    return synth()


def test_uses_an_on_demand_table_with_a_user_index_and_ttl(template: Template) -> None:
    template.has_resource_properties(
        "AWS::DynamoDB::GlobalTable",
        {
            "BillingMode": "PAY_PER_REQUEST",
            "TimeToLiveSpecification": {"AttributeName": "expiresAt", "Enabled": True},
            "GlobalSecondaryIndexes": [Match.object_like({"IndexName": "GSI1"})],
        },
    )


def test_wires_the_magic_link_triggers_into_a_lite_user_pool(template: Template) -> None:
    template.has_resource_properties(
        "AWS::Cognito::UserPool",
        {
            "UserPoolTier": "LITE",
            "LambdaConfig": Match.object_like(
                {
                    "PreSignUp": Match.any_value(),
                    "DefineAuthChallenge": Match.any_value(),
                    "CreateAuthChallenge": Match.any_value(),
                    "VerifyAuthChallengeResponse": Match.any_value(),
                }
            ),
        },
    )
    template.has_resource_properties(
        "AWS::Cognito::UserPoolClient", {"ExplicitAuthFlows": Match.array_with(["ALLOW_CUSTOM_AUTH"])}
    )


def test_protects_the_api_with_a_cognito_jwt_authorizer(template: Template) -> None:
    template.has_resource_properties("AWS::ApiGatewayV2::Authorizer", {"AuthorizerType": "JWT"})
    template.has_resource_properties(
        "AWS::ApiGatewayV2::Route", {"RouteKey": "GET /api/{proxy+}", "AuthorizationType": "JWT"}
    )
    template.has_resource_properties(
        "AWS::ApiGatewayV2::Route", {"RouteKey": "GET /api/public/{proxy+}", "AuthorizationType": "NONE"}
    )
    # The audition sign-up form posts without an account.
    template.has_resource_properties(
        "AWS::ApiGatewayV2::Route", {"RouteKey": "POST /api/public/{proxy+}", "AuthorizationType": "NONE"}
    )


def test_runs_python_arm64_functions_with_short_log_retention(template: Template) -> None:
    fns = template.find_resources(
        "AWS::Lambda::Function", {"Properties": {"Architectures": ["arm64"], "Runtime": "python3.13"}}
    )
    assert len(fns) == 6
    handlers = sorted(f["Properties"]["Handler"] for f in fns.values())
    assert handlers == [
        "places_please.handlers.api.handler",
        "places_please.handlers.auth.create_auth_challenge",
        "places_please.handlers.auth.define_auth_challenge",
        "places_please.handlers.auth.pre_sign_up",
        "places_please.handlers.auth.verify_auth_challenge",
        "places_please.handlers.jobs.reminders",
    ]
    groups = template.find_resources("AWS::Logs::LogGroup")
    retention = sorted(g["Properties"]["RetentionInDays"] for g in groups.values())
    # The API's group also holds usage telemetry, kept 90 days; the rest keep a week.
    assert retention == [7, 7, 7, 7, 7, 90]


def test_saves_usage_queries_over_the_api_log_group(template: Template) -> None:
    queries = template.find_resources("AWS::Logs::QueryDefinition")
    names = sorted(q["Properties"]["Name"] for q in queries.values())
    assert "Places, Please usage/Test/Screens by role" in names
    assert len(names) == 8
    for q in queries.values():
        assert len(q["Properties"]["LogGroupNames"]) == 1


def test_serves_the_site_and_api_from_one_cloudfront_distribution(template: Template) -> None:
    template.has_resource_properties(
        "AWS::CloudFront::Distribution",
        {
            "DistributionConfig": Match.object_like(
                {
                    "CacheBehaviors": [
                        Match.object_like({"PathPattern": "/api/*"}),
                        Match.object_like({"PathPattern": "/mcp"}),
                        Match.object_like({"PathPattern": "/.well-known/apple-app-site-association"}),
                        Match.object_like({"PathPattern": "/.well-known/assetlinks.json"}),
                        Match.object_like({"PathPattern": "/.well-known/*"}),
                        Match.object_like({"PathPattern": "/oauth/*"}),
                        Match.object_like({"PathPattern": "/config.json"}),
                    ]
                }
            )
        },
    )


def test_only_adds_google_ses_and_the_budget_when_configured(template: Template) -> None:
    template.resource_count_is("AWS::Cognito::UserPoolIdentityProvider", 0)
    template.resource_count_is("AWS::SES::EmailIdentity", 0)
    template.resource_count_is("AWS::Budgets::Budget", 0)

    full = synth(
        ses_domain="places-please.test",
        cognito_domain_prefix="places-please-test",
        google=GoogleSignIn("google-client", "places-please/google"),
        alert_email="owner@places-please.test",
    )
    full.resource_count_is("AWS::Cognito::UserPoolIdentityProvider", 1)
    full.resource_count_is("AWS::SES::EmailIdentity", 1)
    full.has_resource_properties(
        "AWS::Budgets::Budget", {"Budget": Match.object_like({"BudgetLimit": {"Amount": 5, "Unit": "USD"}})}
    )


def test_requires_a_hosted_sign_in_domain_for_google() -> None:
    with pytest.raises(ValueError, match="cognito_domain_prefix"):
        synth(google=GoogleSignIn("x", "y"))
    with pytest.raises(ValueError, match="cognito_domain_prefix"):
        synth(facebook=FacebookSignIn("x", "y"))


def test_adds_facebook_sign_in_with_its_secret_resolved_at_deploy() -> None:
    facebook = FacebookSignIn("1234", "places-please/fb")
    fb = synth(cognito_domain_prefix="places-please-test", facebook=facebook)
    fb.has_resource_properties(
        "AWS::Cognito::UserPoolIdentityProvider",
        {
            "ProviderName": "Facebook",
            "ProviderType": "Facebook",
            "ProviderDetails": Match.object_like(
                {
                    "client_id": "1234",
                    "authorize_scopes": "public_profile,email",
                    "client_secret": Match.string_like_regexp(r"resolve:secretsmanager:places-please/fb"),
                }
            ),
            "AttributeMapping": Match.object_like({"email": "email"}),
        },
    )
    fb.has_resource_properties(
        "AWS::Cognito::UserPoolClient",
        {"SupportedIdentityProviders": Match.array_with(["Facebook"])},
    )


def test_app_routes_load_the_shell_without_hiding_api_errors(template: Template) -> None:
    config = next(iter(template.find_resources("AWS::CloudFront::Distribution").values()))["Properties"][
        "DistributionConfig"
    ]
    assert "CustomErrorResponses" not in config
    associations = config["DefaultCacheBehavior"]["FunctionAssociations"]
    assert associations[0]["EventType"] == "viewer-request"


def test_runs_call_reminders_hourly(template: Template) -> None:
    template.has_resource_properties(
        "AWS::Lambda::Function", {"Handler": "places_please.handlers.jobs.reminders", "Timeout": 120}
    )
    template.has_resource_properties("AWS::Events::Rule", {"ScheduleExpression": "rate(1 hour)"})


def test_public_apis_skip_the_cognito_authorizer(template: Template) -> None:
    for route in (
        "ANY /api/v1/{proxy+}",
        "POST /api/graphql",
        "POST /mcp",
        "GET /.well-known/{proxy+}",
        "POST /oauth/{proxy+}",
    ):
        template.has_resource_properties(
            "AWS::ApiGatewayV2::Route", {"RouteKey": route, "AuthorizationType": "NONE"}
        )
    template.has_resource_properties(
        "AWS::ApiGatewayV2::Stage",
        {"DefaultRouteSettings": {"ThrottlingBurstLimit": 100, "ThrottlingRateLimit": 50}},
    )


def test_keeps_safety_info_in_its_own_table_only_the_api_can_reach(template: Template) -> None:
    tables = template.find_resources("AWS::DynamoDB::GlobalTable")
    assert len(tables) == 2
    safety_id = next(k for k in tables if k.startswith("SafetyTable"))
    functions = template.find_resources("AWS::Lambda::Function")
    with_env = [
        k
        for k, f in functions.items()
        if "SAFETY_TABLE_NAME" in f["Properties"].get("Environment", {}).get("Variables", {})
    ]
    assert len(with_env) == 1 and with_env[0].startswith("ApiFunction")
    policies = template.find_resources("AWS::IAM::Policy")
    granted = [k for k, p in policies.items() if safety_id in str(p["Properties"]["PolicyDocument"])]
    assert len(granted) == 1 and granted[0].startswith("ApiFunction")


def test_keeps_photos_in_a_private_bucket_the_api_can_use(template: Template) -> None:
    template.has_resource_properties(
        "AWS::S3::Bucket",
        {
            "PublicAccessBlockConfiguration": Match.object_like({"BlockPublicAcls": True}),
            "BucketEncryption": Match.any_value(),
        },
    )
    template.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "Handler": "places_please.handlers.api.handler",
            "Environment": {"Variables": Match.object_like({"PHOTO_BUCKET": Match.any_value()})},
        },
    )


def test_allows_only_the_native_app_origins_to_call_the_api(template: Template) -> None:
    assert APP_ORIGINS == ("capacitor://localhost", "https://localhost")
    apis = template.find_resources("AWS::ApiGatewayV2::Api")
    (api,) = apis.values()
    cors = api["Properties"]["CorsConfiguration"]
    assert cors["AllowOrigins"] == ["capacitor://localhost", "https://localhost"]
    assert "authorization" in cors["AllowHeaders"]
    assert set(cors["AllowMethods"]) == {"GET", "POST", "PUT", "PATCH", "DELETE"}
    # Bearer tokens only: no cookies, and nothing open to every origin.
    assert not cors.get("AllowCredentials")
    for values in (cors["AllowOrigins"], cors["AllowHeaders"], cors["AllowMethods"]):
        assert "*" not in values


def test_lets_the_native_apps_read_config_json_and_nothing_else_of_the_site(template: Template) -> None:
    policies = template.find_resources("AWS::CloudFront::ResponseHeadersPolicy")
    (policy,) = policies.values()
    cors = policy["Properties"]["ResponseHeadersPolicyConfig"]["CorsConfig"]
    assert cors["AccessControlAllowOrigins"]["Items"] == ["capacitor://localhost", "https://localhost"]
    assert cors["AccessControlAllowMethods"]["Items"] == ["GET", "HEAD"]
    assert cors["AccessControlAllowCredentials"] is False
    (policy_id,) = policies.keys()
    config = template.to_json()["Resources"]
    (dist,) = (r for r in config.values() if r["Type"] == "AWS::CloudFront::Distribution")
    behaviors = dist["Properties"]["DistributionConfig"]["CacheBehaviors"]
    with_cors = [
        b["PathPattern"] for b in behaviors if b.get("ResponseHeadersPolicyId") == {"Ref": policy_id}
    ]
    assert with_cors == ["/config.json"]
    assert "ResponseHeadersPolicyId" not in dist["Properties"]["DistributionConfig"]["DefaultCacheBehavior"]


TEAM_ID = "ABCDE12345"
FINGERPRINT = ":".join(["AB"] * 32)


def test_describes_which_sign_in_links_open_the_apps() -> None:
    assert apple_app_site_association(TEAM_ID) == {
        "applinks": {
            "details": [
                {"appIDs": ["ABCDE12345.com.tcprescott.placesplease"], "components": [{"/": "/auth/*"}]}
            ]
        }
    }
    (link,) = asset_links((FINGERPRINT,))
    assert link["relation"] == ["delegate_permission/common.handle_all_urls"]
    assert link["target"] == {
        "namespace": "android_app",
        "package_name": "com.tcprescott.placesplease",
        "sha256_cert_fingerprints": [FINGERPRINT],
    }


def test_publishes_the_app_link_files_as_json_once_their_ids_are_set(template: Template) -> None:
    template.resource_count_is("Custom::CDKBucketDeployment", 0)
    with_ids = synth(apple_team_id=TEAM_ID, android_cert_sha256=(FINGERPRINT,))
    with_ids.has_resource_properties(
        "Custom::CDKBucketDeployment",
        {
            "DestinationBucketKeyPrefix": ".well-known/",
            "SystemMetadata": Match.object_like({"content-type": "application/json"}),
        },
    )
    # They come from the site bucket, not the API that serves the rest of /.well-known/.
    dist = next(iter(with_ids.find_resources("AWS::CloudFront::Distribution").values()))
    behaviors = {b["PathPattern"]: b for b in dist["Properties"]["DistributionConfig"]["CacheBehaviors"]}
    default_origin = dist["Properties"]["DistributionConfig"]["DefaultCacheBehavior"]["TargetOriginId"]
    for path in ("/.well-known/apple-app-site-association", "/.well-known/assetlinks.json"):
        assert behaviors[path]["TargetOriginId"] == default_origin
    assert behaviors["/.well-known/*"]["TargetOriginId"] != default_origin


def test_rejects_malformed_app_ids() -> None:
    with pytest.raises(ValueError, match="appleTeamId"):
        Settings(from_email="x@places-please.test", apple_team_id="abc")
    with pytest.raises(ValueError, match="androidCertSha256"):
        Settings(from_email="x@places-please.test", android_cert_sha256=("AB:CD",))


def test_google_sign_in_can_return_to_the_apps() -> None:
    google = synth(
        cognito_domain_prefix="places-please-test", google=GoogleSignIn("c", "places-please/google")
    )
    google.has_resource_properties(
        "AWS::Cognito::UserPoolClient",
        {"CallbackURLs": Match.array_with(["placesplease://auth/callback"])},
    )


def test_checks_sign_in_with_apple_tokens_are_for_the_app(template: Template) -> None:
    template.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "Handler": "places_please.handlers.auth.verify_auth_challenge",
            "Environment": {"Variables": Match.object_like({"APPLE_AUDIENCE": APP_ID})},
        },
    )


def test_lets_the_sending_functions_read_the_native_push_key(template: Template) -> None:
    template.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "Handler": "places_please.handlers.api.handler",
            "Environment": {
                "Variables": Match.object_like({"FCM_CREDENTIALS_PARAM": "/Test/fcm-service-account"})
            },
        },
    )
    api_policy = next(
        p
        for name, p in template.find_resources("AWS::IAM::Policy").items()
        if name.startswith("ApiFunctionServiceRole")
    )
    reads = [
        st
        for st in api_policy["Properties"]["PolicyDocument"]["Statement"]
        if st["Action"] == "ssm:GetParameter"
        and "parameter/Test/fcm-service-account" in json.dumps(st["Resource"])
    ]
    assert len(reads) == 1


def test_lets_the_api_delete_a_persons_sign_ins(template: Template) -> None:
    template.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "Handler": "places_please.handlers.api.handler",
            "Environment": {"Variables": Match.object_like({"USER_POOL_ID": Match.any_value()})},
        },
    )
    api_policy = next(
        p
        for name, p in template.find_resources("AWS::IAM::Policy").items()
        if name.startswith("ApiFunctionServiceRole")
    )
    grants = [
        st
        for st in api_policy["Properties"]["PolicyDocument"]["Statement"]
        if st["Action"] == ["cognito-idp:ListUsers", "cognito-idp:AdminDeleteUser"]
    ]
    assert len(grants) == 1 and "Users" in json.dumps(grants[0]["Resource"])


def test_lets_the_sign_in_check_read_the_reviewer_passcode(template: Template) -> None:
    template.has_resource_properties(
        "AWS::Lambda::Function",
        {
            "Handler": "places_please.handlers.auth.verify_auth_challenge",
            "Environment": {
                "Variables": Match.object_like({"REVIEWER_SIGN_IN_PARAM": "/Test/reviewer-sign-in"})
            },
        },
    )
    policy = next(
        p
        for name, p in template.find_resources("AWS::IAM::Policy").items()
        if name.startswith("VerifyAuthChallengeFunctionServiceRole")
    )
    reads = [
        st
        for st in policy["Properties"]["PolicyDocument"]["Statement"]
        if st["Action"] == "ssm:GetParameter"
        and "parameter/Test/reviewer-sign-in" in json.dumps(st["Resource"])
    ]
    assert len(reads) == 1
