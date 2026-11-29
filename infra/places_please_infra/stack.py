import re
from dataclasses import dataclass
from pathlib import Path

from aws_cdk import (
    AssetHashType,
    BundlingOptions,
    CfnOutput,
    Duration,
    RemovalPolicy,
    SecretValue,
    Stack,
)
from aws_cdk import aws_apigatewayv2 as apigw
from aws_cdk import aws_apigatewayv2_authorizers as authorizers
from aws_cdk import aws_apigatewayv2_integrations as integrations
from aws_cdk import aws_budgets as budgets
from aws_cdk import aws_cloudfront as cloudfront
from aws_cdk import aws_cloudfront_origins as origins
from aws_cdk import aws_cognito as cognito
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_events as events
from aws_cdk import aws_events_targets as targets
from aws_cdk import aws_iam as iam
from aws_cdk import aws_lambda as lambda_
from aws_cdk import aws_logs as logs
from aws_cdk import aws_s3 as s3
from aws_cdk import aws_s3_deployment as s3deploy
from aws_cdk import aws_ses as ses
from aws_cdk import aws_ssm as ssm
from constructs import Construct

from places_please_infra.bundling import BACKEND, UvBundling, backend_hash

# Where the iOS and Android apps (Capacitor) serve the web app from. The apps call the API and read
# config.json across origins, so these two, and only these, are allowed by CORS. The website itself is
# same-origin and needs none.
APP_ORIGINS = ("capacitor://localhost", "https://localhost")
# The apps' bundle ID (iOS) and application ID (Android). Matches web/capacitor.config.ts.
APP_ID = "com.tcprescott.placesplease"
# Site paths that open the app when it's installed (Universal Links / App Links): sign-in links.
APP_LINK_PATHS = ("/auth/*",)
# Where Google and Facebook sign-in return to in the apps (their URL scheme; see web/src/auth.ts).
APP_OAUTH_REDIRECT = "placesplease://auth/callback"


@dataclass(frozen=True)
class GoogleSignIn:
    client_id: str
    # The client secret lives in Secrets Manager under this name.
    client_secret_name: str


@dataclass(frozen=True)
class FacebookSignIn:
    # The Meta app's App ID.
    app_id: str
    # The App Secret lives in Secrets Manager under this name.
    app_secret_name: str


@dataclass(frozen=True)
class Settings:
    # Address every email is sent from. Must be verified in SES (or sit on ses_domain).
    from_email: str
    # Domain to verify in SES. DKIM records are output for you to add to DNS.
    ses_domain: str | None = None
    # Public URL once a custom domain exists. Defaults to the CloudFront URL.
    app_url: str | None = None
    # Prefix for the Cognito hosted sign-in domain. Required for Google and Facebook sign-in.
    cognito_domain_prefix: str | None = None
    google: GoogleSignIn | None = None
    facebook: FacebookSignIn | None = None
    # Gets an email when spend passes 80% of the budget, or is forecast to pass 100%.
    alert_email: str | None = None
    # Shown on the privacy policy and terms (/privacy, /terms) as the address for privacy and support
    # questions, e.g. privacy@<your domain>. The pages say "not set yet" until it is.
    contact_email: str | None = None
    monthly_budget_usd: float = 5
    # Built web app (web/dist). Skipped when the folder doesn't exist, e.g. in tests.
    web_dist_path: Path | None = None
    # Apple developer Team ID (10 characters). Publishes apple-app-site-association so sign-in links open
    # the iOS app.
    apple_team_id: str | None = None
    # SHA-256 fingerprints of the Android signing certificates (AA:BB:...; the Play App Signing key and any
    # upload/debug key to test with). Publishes assetlinks.json so sign-in links open the Android app.
    android_cert_sha256: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if self.apple_team_id is not None and not re.fullmatch(r"[A-Z0-9]{10}", self.apple_team_id):
            raise ValueError(f"appleTeamId should be 10 letters and digits, got {self.apple_team_id!r}")
        for fp in self.android_cert_sha256:
            if not re.fullmatch(r"(?:[0-9A-F]{2}:){31}[0-9A-F]{2}", fp):
                raise ValueError(f"androidCertSha256 should be 32 hex pairs separated by colons, got {fp!r}")


def apple_app_site_association(team_id: str) -> dict[str, object]:
    """Tells iOS which site paths open the app (Universal Links)."""
    return {
        "applinks": {
            "details": [
                {"appIDs": [f"{team_id}.{APP_ID}"], "components": [{"/": path} for path in APP_LINK_PATHS]}
            ]
        }
    }


def asset_links(fingerprints: tuple[str, ...]) -> list[dict[str, object]]:
    """Tells Android the app may open this site's links (App Links). Android matches paths in the manifest."""
    return [
        {
            "relation": ["delegate_permission/common.handle_all_urls"],
            "target": {
                "namespace": "android_app",
                "package_name": APP_ID,
                "sha256_cert_fingerprints": list(fingerprints),
            },
        }
    ]


class PlacesPleaseStack(Stack):
    def __init__(self, scope: Construct, construct_id: str, *, settings: Settings, **kwargs: object) -> None:
        super().__init__(scope, construct_id, **kwargs)  # type: ignore[arg-type]
        s = settings

        # ---- Data -------------------------------------------------------------------------------

        table = dynamodb.TableV2(
            self,
            "Table",
            partition_key=dynamodb.Attribute(name="PK", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="SK", type=dynamodb.AttributeType.STRING),
            billing=dynamodb.Billing.on_demand(),
            time_to_live_attribute="expiresAt",
            global_secondary_indexes=[
                dynamodb.GlobalSecondaryIndexPropsV2(
                    index_name="GSI1",
                    partition_key=dynamodb.Attribute(name="GSI1PK", type=dynamodb.AttributeType.STRING),
                    sort_key=dynamodb.Attribute(name="GSI1SK", type=dynamodb.AttributeType.STRING),
                )
            ],
            deletion_protection=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        # Emergency contacts, medical notes and who looked at them. A table of its own so only the API
        # function is granted it, and its backups and exports are separate from the main table's.
        # Encrypted at rest with DynamoDB's default AWS-owned key.
        safety_table = dynamodb.TableV2(
            self,
            "SafetyTable",
            partition_key=dynamodb.Attribute(name="PK", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="SK", type=dynamodb.AttributeType.STRING),
            billing=dynamodb.Billing.on_demand(),
            time_to_live_attribute="expiresAt",
            deletion_protection=True,
            removal_policy=RemovalPolicy.RETAIN,
        )

        # ---- Site (S3 + CloudFront) -------------------------------------------------------------

        site_bucket = s3.Bucket(
            self,
            "SiteBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            removal_policy=RemovalPolicy.DESTROY,
            auto_delete_objects=True,
        )

        # Costume and prop pictures. Private: the API hands out short-lived links to people who may see them.
        photo_bucket = s3.Bucket(
            self,
            "PhotoBucket",
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            enforce_ssl=True,
            encryption=s3.BucketEncryption.S3_MANAGED,
            removal_policy=RemovalPolicy.RETAIN,
        )

        http_api = apigw.HttpApi(
            self,
            "Api",
            create_default_stage=True,
            # API Gateway answers the apps' preflight requests itself (before the Cognito authorizer) and adds
            # the CORS headers to every response. Bearer tokens, not cookies, so no credentials.
            cors_preflight=apigw.CorsPreflightOptions(
                allow_origins=list(APP_ORIGINS),
                allow_methods=[
                    apigw.CorsHttpMethod.GET,
                    apigw.CorsHttpMethod.POST,
                    apigw.CorsHttpMethod.PUT,
                    apigw.CorsHttpMethod.PATCH,
                    apigw.CorsHttpMethod.DELETE,
                ],
                allow_headers=["authorization", "content-type"],
                max_age=Duration.hours(1),
            ),
        )

        # Client-side routes such as /join/abc load the app shell. Done per request on the site's behavior
        # rather than with distribution-wide error pages, which would turn API 403s and 404s into the app.
        spa_routes = cloudfront.Function(
            self,
            "SpaRoutes",
            runtime=cloudfront.FunctionRuntime.JS_2_0,
            code=cloudfront.FunctionCode.from_inline(
                "function handler(event) {\n"
                "  var request = event.request;\n"
                "  if (request.uri.indexOf('.') === -1) request.uri = '/index.html';\n"
                "  return request;\n"
                "}\n"
            ),
        )
        api_behavior = cloudfront.BehaviorOptions(
            origin=origins.HttpOrigin(f"{http_api.api_id}.execute-api.{self.region}.{self.url_suffix}"),
            viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
            allowed_methods=cloudfront.AllowedMethods.ALLOW_ALL,
            cache_policy=cloudfront.CachePolicy.CACHING_DISABLED,
            origin_request_policy=cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
        )
        site_origin = origins.S3BucketOrigin.with_origin_access_control(site_bucket)
        # The apps read config.json (the stack's Cognito settings) from the site, so it alone of the site's
        # files carries CORS headers for them.
        app_config_cors = cloudfront.ResponseHeadersPolicy(
            self,
            "AppConfigCors",
            cors_behavior=cloudfront.ResponseHeadersCorsBehavior(
                access_control_allow_origins=list(APP_ORIGINS),
                access_control_allow_methods=["GET", "HEAD"],
                access_control_allow_headers=["content-type"],
                access_control_allow_credentials=False,
                origin_override=True,
            ),
        )
        app_link_files = cloudfront.BehaviorOptions(
            origin=site_origin,
            viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
            cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
        )
        distribution = cloudfront.Distribution(
            self,
            "Site",
            default_root_object="index.html",
            price_class=cloudfront.PriceClass.PRICE_CLASS_100,
            default_behavior=cloudfront.BehaviorOptions(
                origin=site_origin,
                function_associations=[
                    cloudfront.FunctionAssociation(
                        function=spa_routes, event_type=cloudfront.FunctionEventType.VIEWER_REQUEST
                    )
                ],
                viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
            ),
            additional_behaviors={
                # Same origin as the site, so the website needs no CORS (the apps get it from API Gateway).
                "/api/*": api_behavior,
                # The MCP endpoint lives at the root so assistants can be given https://<site>/mcp.
                "/mcp": api_behavior,
                # The files that let sign-in links open the iOS and Android apps. Static, from the site
                # bucket; listed before /.well-known/* so they don't reach the API.
                "/.well-known/apple-app-site-association": app_link_files,
                "/.well-known/assetlinks.json": app_link_files,
                # Apps such as Claude sign people in through these (OAuth discovery, registration, tokens).
                "/.well-known/*": api_behavior,
                "/oauth/*": api_behavior,
                "/config.json": cloudfront.BehaviorOptions(
                    origin=site_origin,
                    viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                    cache_policy=cloudfront.CachePolicy.CACHING_OPTIMIZED,
                    response_headers_policy=app_config_cors,
                ),
            },
        )

        app_url = s.app_url or f"https://{distribution.distribution_domain_name}"
        # Lambdas read the URL from here: putting the distribution in their environment would be a cycle.
        app_url_param = ssm.StringParameter(
            self, "AppUrl", parameter_name=f"/{self.stack_name}/app-url", string_value=app_url
        )

        # ---- Functions --------------------------------------------------------------------------

        code = lambda_.Code.from_asset(
            str(BACKEND),
            asset_hash=backend_hash(),
            asset_hash_type=AssetHashType.CUSTOM,
            bundling=BundlingOptions(image=lambda_.Runtime.PYTHON_3_13.bundling_image, local=UvBundling()),
        )
        # Web push (VAPID) private key. The first function to need it makes it and saves it here as a
        # SecureString (CloudFormation can't create those), so it outlives the stack. Delete it by hand to
        # reset; that ends every subscription.
        vapid_param_name = f"/{self.stack_name}/vapid-key"
        # Native push (FCM) service account key. You put it here by hand as a SecureString (README); until
        # then the apps can't turn push on and everything else works as before.
        fcm_param_name = f"/{self.stack_name}/fcm-service-account"
        shared_env = {
            "TABLE_NAME": table.table_name,
            "FROM_EMAIL": s.from_email,
            "APP_URL_PARAM": app_url_param.parameter_name,
            "PHOTO_BUCKET": photo_bucket.bucket_name,
            "VAPID_KEY_PARAM": vapid_param_name,
            "FCM_CREDENTIALS_PARAM": fcm_param_name,
        }

        def fn(
            construct_id: str,
            handler: str,
            *,
            sends_email: bool,
            memory: int = 256,
            timeout: int = 10,
            retention: logs.RetentionDays = logs.RetentionDays.ONE_WEEK,
        ) -> lambda_.Function:
            f = lambda_.Function(
                self,
                construct_id,
                code=code,
                handler=f"places_please.handlers.{handler}",
                runtime=lambda_.Runtime.PYTHON_3_13,
                architecture=lambda_.Architecture.ARM_64,
                memory_size=memory,
                timeout=Duration.seconds(timeout),
                environment=shared_env,
                log_group=logs.LogGroup(
                    self,
                    f"{construct_id}Logs",
                    retention=retention,
                    removal_policy=RemovalPolicy.DESTROY,
                ),
            )
            table.grant_read_write_data(f)
            # Built from the name so the policy doesn't depend on the parameter's value (the distribution).
            f.add_to_role_policy(
                iam.PolicyStatement(
                    actions=["ssm:GetParameter"],
                    resources=[
                        self.format_arn(
                            service="ssm",
                            resource="parameter",
                            resource_name=app_url_param.parameter_name[1:],
                        )
                    ],
                )
            )
            if sends_email:
                # Everything that emails also pushes.
                f.add_to_role_policy(
                    iam.PolicyStatement(
                        actions=["ssm:GetParameter", "ssm:PutParameter"],
                        resources=[
                            self.format_arn(
                                service="ssm", resource="parameter", resource_name=vapid_param_name[1:]
                            )
                        ],
                    )
                )
                f.add_to_role_policy(
                    iam.PolicyStatement(
                        actions=["ssm:GetParameter"],
                        resources=[
                            self.format_arn(
                                service="ssm", resource="parameter", resource_name=fcm_param_name[1:]
                            )
                        ],
                    )
                )
                f.add_to_role_policy(
                    iam.PolicyStatement(
                        actions=["ses:SendEmail"],
                        resources=["*"],
                        conditions={"StringEquals": {"ses:FromAddress": s.from_email}},
                    )
                )
            return f

        # FastAPI imports more than the small triggers, so the API gets more memory (and CPU) for cold starts.
        # Its log group also holds the usage telemetry (places_please.usage), kept 90 days.
        api_fn = fn(
            "ApiFunction",
            "api.handler",
            sends_email=True,
            memory=512,
            retention=logs.RetentionDays.THREE_MONTHS,
        )
        add_usage_queries(self, api_fn.log_group)
        safety_table.grant_read_write_data(api_fn)
        api_fn.add_environment("SAFETY_TABLE_NAME", safety_table.table_name)
        photo_bucket.grant_read_write(api_fn)
        photo_bucket.grant_delete(api_fn)
        # Ticket sales (Stripe Connect). You put the secret key and the webhook signing secret here by hand
        # as SecureStrings (docs/tickets.md); until then reservations and door sales work but card payments
        # don't. The webhook comes in at /api/public/stripe/webhook.
        stripe_params = [f"/{self.stack_name}/stripe-secret-key", f"/{self.stack_name}/stripe-webhook-secret"]
        api_fn.add_environment("STRIPE_SECRET_PARAM", stripe_params[0])
        api_fn.add_environment("STRIPE_WEBHOOK_PARAM", stripe_params[1])
        api_fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ssm:GetParameter"],
                resources=[
                    self.format_arn(service="ssm", resource="parameter", resource_name=name[1:])
                    for name in stripe_params
                ],
            )
        )
        pre_sign_up = fn("PreSignUpFunction", "auth.pre_sign_up", sends_email=False)
        define_challenge = fn("DefineAuthChallengeFunction", "auth.define_auth_challenge", sends_email=False)
        create_challenge = fn("CreateAuthChallengeFunction", "auth.create_auth_challenge", sends_email=True)
        verify_challenge = fn("VerifyAuthChallengeFunction", "auth.verify_auth_challenge", sends_email=False)
        # Sign in with Apple tokens from the iOS app are made out to its bundle ID.
        verify_challenge.add_environment("APPLE_AUDIENCE", APP_ID)
        # App review's demo sign-in (reviewer_sign_in.py): off until the parameter is put in by hand.
        reviewer_param_name = f"/{self.stack_name}/reviewer-sign-in"
        verify_challenge.add_environment("REVIEWER_SIGN_IN_PARAM", reviewer_param_name)
        verify_challenge.add_to_role_policy(
            iam.PolicyStatement(
                actions=["ssm:GetParameter"],
                resources=[
                    self.format_arn(
                        service="ssm", resource="parameter", resource_name=reviewer_param_name[1:]
                    )
                ],
            )
        )

        # Hourly: the day-before call reminders. One Query for live shows, then one per show for its calls.
        reminders_fn = fn("RemindersFunction", "jobs.reminders", sends_email=True, timeout=120)
        events.Rule(
            self,
            "HourlyReminders",
            schedule=events.Schedule.rate(Duration.hours(1)),
            targets=[targets.LambdaFunction(reminders_fn, retry_attempts=0)],
        )

        # ---- Auth (Cognito) ---------------------------------------------------------------------

        user_pool = cognito.UserPool(
            self,
            "Users",
            feature_plan=cognito.FeaturePlan.LITE,
            self_sign_up_enabled=True,
            sign_in_aliases=cognito.SignInAliases(email=True),
            sign_in_case_sensitive=False,
            standard_attributes=cognito.StandardAttributes(
                email=cognito.StandardAttribute(required=True, mutable=True)
            ),
            account_recovery=cognito.AccountRecovery.NONE,
            lambda_triggers=cognito.UserPoolTriggers(
                pre_sign_up=pre_sign_up,
                define_auth_challenge=define_challenge,
                create_auth_challenge=create_challenge,
                verify_auth_challenge_response=verify_challenge,
            ),
            removal_policy=RemovalPolicy.RETAIN,
        )
        # "Delete my account" removes the person's Cognito users (services.accounts.delete_account).
        api_fn.add_environment("USER_POOL_ID", user_pool.user_pool_id)
        api_fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=["cognito-idp:ListUsers", "cognito-idp:AdminDeleteUser"],
                resources=[user_pool.user_pool_arn],
            )
        )

        identity_providers = [cognito.UserPoolClientIdentityProvider.COGNITO]
        google_provider: cognito.UserPoolIdentityProviderGoogle | None = None
        if s.google:
            google_provider = cognito.UserPoolIdentityProviderGoogle(
                self,
                "Google",
                user_pool=user_pool,
                client_id=s.google.client_id,
                client_secret_value=SecretValue.secrets_manager(s.google.client_secret_name),
                scopes=["openid", "email", "profile"],
                attribute_mapping=cognito.AttributeMapping(
                    email=cognito.ProviderAttribute.GOOGLE_EMAIL,
                    email_verified=cognito.ProviderAttribute.GOOGLE_EMAIL_VERIFIED,
                    given_name=cognito.ProviderAttribute.GOOGLE_GIVEN_NAME,
                    family_name=cognito.ProviderAttribute.GOOGLE_FAMILY_NAME,
                ),
            )
            identity_providers.append(cognito.UserPoolClientIdentityProvider.GOOGLE)
        facebook_provider: cognito.UserPoolIdentityProviderFacebook | None = None
        if s.facebook:
            facebook_provider = cognito.UserPoolIdentityProviderFacebook(
                self,
                "Facebook",
                user_pool=user_pool,
                client_id=s.facebook.app_id,
                # A {{resolve:secretsmanager}} reference: CloudFormation reads it at deploy time, so the
                # secret isn't in the template.
                client_secret=SecretValue.secrets_manager(s.facebook.app_secret_name).unsafe_unwrap(),
                scopes=["public_profile", "email"],
                # Facebook has no "email verified" flag. It only shares addresses its users have confirmed,
                # and the pre-sign-up trigger marks the email verified, so Facebook users sign in to the same
                # account as a magic link to that address.
                attribute_mapping=cognito.AttributeMapping(
                    email=cognito.ProviderAttribute.FACEBOOK_EMAIL,
                    given_name=cognito.ProviderAttribute.FACEBOOK_FIRST_NAME,
                    family_name=cognito.ProviderAttribute.FACEBOOK_LAST_NAME,
                ),
            )
            identity_providers.append(cognito.UserPoolClientIdentityProvider.FACEBOOK)

        hosted_ui = (
            user_pool.add_domain(
                "Domain", cognito_domain=cognito.CognitoDomainOptions(domain_prefix=s.cognito_domain_prefix)
            )
            if s.cognito_domain_prefix
            else None
        )
        if (s.google or s.facebook) and not hosted_ui:
            raise ValueError("Google and Facebook sign-in need cognito_domain_prefix for the hosted page")

        client = user_pool.add_client(
            "WebClient",
            generate_secret=False,
            auth_flows=cognito.AuthFlow(custom=True),
            prevent_user_existence_errors=True,
            supported_identity_providers=identity_providers,
            id_token_validity=Duration.hours(1),
            refresh_token_validity=Duration.days(90),
            o_auth=cognito.OAuthSettings(
                flows=cognito.OAuthFlows(authorization_code_grant=True),
                scopes=[cognito.OAuthScope.OPENID, cognito.OAuthScope.EMAIL, cognito.OAuthScope.PROFILE],
                callback_urls=[
                    f"{app_url}/auth/callback",
                    "http://localhost:5173/auth/callback",
                    # The iOS and Android apps: Google and Facebook hand back to the app through its own URL
                    # scheme (iOS won't reliably open a universal link reached by a redirect). PKCE keeps the
                    # code useless to any other app claiming the scheme.
                    APP_OAUTH_REDIRECT,
                ],
                logout_urls=[f"{app_url}/", "http://localhost:5173/"],
            )
            if hosted_ui
            else None,
        )
        for provider in (google_provider, facebook_provider):
            if provider:
                client.node.add_dependency(provider)

        # ---- API routes -------------------------------------------------------------------------

        # The web app sends the Cognito ID token, which carries the verified email.
        authorizer = authorizers.HttpJwtAuthorizer(
            "CognitoJwt", user_pool.user_pool_provider_url, jwt_audience=[client.user_pool_client_id]
        )
        http_api.add_routes(
            path="/api/{proxy+}",
            methods=[
                apigw.HttpMethod.GET,
                apigw.HttpMethod.POST,
                apigw.HttpMethod.PUT,
                apigw.HttpMethod.PATCH,
                apigw.HttpMethod.DELETE,
            ],
            integration=integrations.HttpLambdaIntegration("ApiIntegration", api_fn),
            authorizer=authorizer,
        )
        # Public routes that work before sign-in, such as what an invite link is for, and the audition
        # sign-up form. The more specific route wins over /api/{proxy+}; the app itself never trusts a
        # caller on these paths.
        http_api.add_routes(
            path="/api/public/{proxy+}",
            methods=[
                apigw.HttpMethod.GET,
                apigw.HttpMethod.POST,
                apigw.HttpMethod.PUT,
                apigw.HttpMethod.DELETE,
            ],
            integration=integrations.HttpLambdaIntegration("PublicApiIntegration", api_fn),
        )
        # The public APIs sign in with an API key, which the app checks itself (by its hash, with a
        # per-key rate limit), so API Gateway's Cognito authorizer stays off these routes.
        key_integration = integrations.HttpLambdaIntegration("KeyApiIntegration", api_fn)
        for key_path, key_methods in (
            ("/api/v1/{proxy+}", [apigw.HttpMethod.ANY]),
            ("/api/graphql", [apigw.HttpMethod.POST]),
            ("/mcp", [apigw.HttpMethod.POST, apigw.HttpMethod.GET, apigw.HttpMethod.DELETE]),
            # OAuth for apps: public by design; the app checks codes, tokens and PKCE itself.
            ("/.well-known/{proxy+}", [apigw.HttpMethod.GET]),
            ("/oauth/{proxy+}", [apigw.HttpMethod.POST]),
        ):
            http_api.add_routes(path=key_path, methods=key_methods, integration=key_integration)
        # Throttle every route so a runaway client can't run up the bill.
        stage = http_api.default_stage
        assert stage is not None
        cfn_stage = stage.node.default_child
        assert isinstance(cfn_stage, apigw.CfnStage)
        cfn_stage.default_route_settings = apigw.CfnStage.RouteSettingsProperty(
            throttling_burst_limit=100, throttling_rate_limit=50
        )

        # ---- Email (SES) ------------------------------------------------------------------------

        if s.ses_domain:
            identity = ses.EmailIdentity(self, "EmailDomain", identity=ses.Identity.domain(s.ses_domain))
            for i, record in enumerate(identity.dkim_records, start=1):
                CfnOutput(self, f"DkimRecord{i}", value=f"{record.name} CNAME {record.value}")

        # ---- Web app deploy ---------------------------------------------------------------------

        if s.web_dist_path and s.web_dist_path.exists():
            s3deploy.BucketDeployment(
                self,
                "DeploySite",
                destination_bucket=site_bucket,
                distribution=distribution,
                sources=[
                    s3deploy.Source.asset(str(s.web_dist_path)),
                    s3deploy.Source.json_data(
                        "config.json",
                        {
                            "region": self.region,
                            "userPoolId": user_pool.user_pool_id,
                            "userPoolClientId": client.user_pool_client_id,
                            "hostedUiUrl": hosted_ui.base_url() if hosted_ui else None,
                            "googleEnabled": bool(s.google),
                            "facebookEnabled": bool(s.facebook),
                            "contactEmail": s.contact_email,
                        },
                    ),
                ],
                # Deployed separately below; keeps this deployment from deleting them.
                exclude=[".well-known/*"],
            )

        # Universal Links (iOS) and App Links (Android): with these, the sign-in link in an email opens the
        # app when it's installed and the website when it isn't. Each is published once its ID is set.
        app_link_sources = []
        if s.apple_team_id:
            app_link_sources.append(
                s3deploy.Source.json_data(
                    "apple-app-site-association", apple_app_site_association(s.apple_team_id)
                )
            )
        if s.android_cert_sha256:
            app_link_sources.append(
                s3deploy.Source.json_data("assetlinks.json", asset_links(s.android_cert_sha256))
            )
        if app_link_sources:
            s3deploy.BucketDeployment(
                self,
                "DeployAppLinks",
                destination_bucket=site_bucket,
                destination_key_prefix=".well-known/",
                distribution=distribution,
                distribution_paths=[
                    "/.well-known/apple-app-site-association",
                    "/.well-known/assetlinks.json",
                ],
                # apple-app-site-association has no extension, so the type is set rather than guessed.
                content_type="application/json",
                sources=app_link_sources,
            )

        # ---- Cost guardrail ---------------------------------------------------------------------

        if s.alert_email:
            subscribers = [
                budgets.CfnBudget.SubscriberProperty(subscription_type="EMAIL", address=s.alert_email)
            ]
            budgets.CfnBudget(
                self,
                "Budget",
                budget=budgets.CfnBudget.BudgetDataProperty(
                    budget_name=f"{self.stack_name}-monthly",
                    budget_type="COST",
                    time_unit="MONTHLY",
                    budget_limit=budgets.CfnBudget.SpendProperty(amount=s.monthly_budget_usd, unit="USD"),
                ),
                notifications_with_subscribers=[
                    budgets.CfnBudget.NotificationWithSubscribersProperty(
                        notification=budgets.CfnBudget.NotificationProperty(
                            notification_type=kind, comparison_operator="GREATER_THAN", threshold=threshold
                        ),
                        subscribers=subscribers,
                    )
                    for kind, threshold in (("ACTUAL", 80), ("FORECASTED", 100))
                ],
            )

        CfnOutput(self, "SiteUrl", value=app_url)
        CfnOutput(self, "TableName", value=table.table_name)
        CfnOutput(self, "UserPoolId", value=user_pool.user_pool_id)
        CfnOutput(self, "UserPoolClientId", value=client.user_pool_client_id)


# Saved CloudWatch Logs Insights queries over the usage telemetry (see backend places_please/usage.py).
# Find them in the CloudWatch console under Logs Insights > Saved queries > Places, Please usage.
USAGE_QUERIES: dict[str, str] = {
    "Screens by role": """filter usage = "event" and name = "screen"
| stats count(*) as views, count_distinct(user) as people by screen, role
| sort views desc""",
    "Key actions by role": """filter usage = "event" and name != "screen"
| stats count(*) as times, count_distinct(user) as people by name, role
| sort times desc""",
    "Daily active people": """filter ispresent(user)
| stats count_distinct(user) as people by bin(1d) as day
| sort day desc""",
    "Weekly active companies": """filter ispresent(theater)
| stats count_distinct(theater) as companies, count_distinct(user) as people by bin(7d) as week
| sort week desc""",
    "API routes by use and speed": """filter usage = "request"
| stats count(*) as calls, count_distinct(user) as people, avg(ms) as avg_ms, pct(ms, 95) as p95_ms
  by method, route
| sort calls desc""",
    "Server errors by route": """filter usage = "request" and status >= 500
| stats count(*) as errors by method, route
| sort errors desc""",
    "Calls by door (app, API key, MCP)": """filter usage = "request"
| stats count(*) as calls, count_distinct(user) as people by via""",
    "One person's activity (edit the id)": """filter user = "PUT_USER_ID_HERE"
| fields @timestamp, usage, name, screen, method, route, status
| sort @timestamp desc
| limit 200""",
}


def add_usage_queries(scope: Construct, log_group: logs.ILogGroup) -> None:
    for i, (name, query) in enumerate(USAGE_QUERIES.items()):
        # The L1 construct takes the query as written; QueryString only builds simple ones.
        logs.CfnQueryDefinition(
            scope,
            f"UsageQuery{i}",
            name=f"Places, Please usage/{Stack.of(scope).stack_name}/{name}",
            query_string=query,
            log_group_names=[log_group.log_group_name],
        )
