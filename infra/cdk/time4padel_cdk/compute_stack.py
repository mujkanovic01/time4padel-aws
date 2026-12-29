from __future__ import annotations

from pathlib import Path

import aws_cdk as cdk
from aws_cdk import Duration, Stack
from aws_cdk import (
    aws_apigatewayv2 as apigwv2,
    aws_apigatewayv2_integrations as apigwv2_integrations,
    aws_events as events,
    aws_events_targets as events_targets,
    aws_iam as iam,
    aws_lambda as _lambda,
)
from constructs import Construct

from time4padel_cdk.bundling import (
    _bundle_admin_service,
    _bundle_bookings_service,
    _bundle_gateway,
    _bundle_user_service,
    _bundle_venues_service,
)
from time4padel_cdk.data_stack import Time4padelDataStack


def _repo_backend() -> Path:
    return Path(__file__).resolve().parent.parent.parent.parent / "backend"


class Time4padelComputeStack(Stack):
    def __init__(
        self,
        scope: Construct,
        id: str,
        stage: str,
        user_pool_id: str,
        user_pool_client_id: str,
        data_stack: Time4padelDataStack,
        **kwargs,
    ) -> None:
        super().__init__(scope, id, **kwargs)
        backend = str(_repo_backend())
        issuer = f"https://cognito-idp.{self.region}.amazonaws.com/{user_pool_id}"
        common_env = {
            "TIME4PADEL_AUTH_MODE": "production",
            "AWS_ENV": "1",
            "T4P_PERSISTENCE": "dynamodb",
            "T4P_STAGE": stage,
            "DYNAMODB_PROFILES_TABLE": data_stack.profiles_table.table_name,
            "DYNAMODB_FRIENDS_TABLE": data_stack.friends_table.table_name,
            "DYNAMODB_RANKS_TABLE": data_stack.ranks_table.table_name,
            "DYNAMODB_VENUES_TABLE": data_stack.venues_table.table_name,
            "DYNAMODB_RESERVATIONS_TABLE": data_stack.reservations_table.table_name,
            "DYNAMODB_PUBLIC_MATCHES_TABLE": data_stack.public_matches_table.table_name,
            "DYNAMODB_SLOT_BLOCKS_TABLE": data_stack.slot_blocks_table.table_name,
            "T4P_MEDIA_BUCKET": data_stack.media_bucket.bucket_name,
            "TIME4PADEL_COGNITO_USER_POOL_ID": user_pool_id,
            "TIME4PADEL_COGNITO_CLIENT_ID": user_pool_client_id,
            "TIME4PADEL_COGNITO_ISSUER": issuer,
            "TIME4PADEL_AWS_REGION": self.region or "",
        }

        users_fn = _lambda.Function(
            self,
            "Time4padelUsersFn",
            runtime=_lambda.Runtime.PYTHON_3_12,
            architecture=_lambda.Architecture.ARM_64,
            handler="handler.handler",
            code=_lambda.Code.from_asset(
                backend,
                bundling=_bundle_user_service(),
            ),
            timeout=Duration.seconds(30),
            memory_size=512,
            environment=common_env,
        )
        for t in [
            data_stack.profiles_table,
            data_stack.friends_table,
            data_stack.ranks_table,
        ]:
            t.grant_read_write_data(users_fn)
        data_stack.media_bucket.grant_read_write(users_fn)
        users_fn.add_to_role_policy(
            iam.PolicyStatement(
                actions=[
                    "cognito-idp:InitiateAuth",
                    "cognito-idp:ForgotPassword",
                    "cognito-idp:ConfirmForgotPassword",
                    "cognito-idp:ChangePassword",
                    "cognito-idp:ListUsers",
                    "cognito-idp:AdminCreateUser",
                    "cognito-idp:AdminSetUserPassword",
                ],
                resources=[
                    f"arn:aws:cognito-idp:{self.region}:{self.account}:userpool/{user_pool_id}",
                ],
            )
        )

        venues_fn = _lambda.Function(
            self,
            "Time4padelVenuesFn",
            runtime=_lambda.Runtime.PYTHON_3_12,
            architecture=_lambda.Architecture.ARM_64,
            handler="handler.handler",
            code=_lambda.Code.from_asset(
                backend,
                bundling=_bundle_venues_service(),
            ),
            timeout=Duration.seconds(30),
            memory_size=256,
            environment=common_env,
        )
        data_stack.venues_table.grant_read_data(venues_fn)
        data_stack.media_bucket.grant_read(venues_fn)

        book_env = {**common_env}
        bookings_fn = _lambda.Function(
            self,
            "Time4padelBookingsFn",
            runtime=_lambda.Runtime.PYTHON_3_12,
            architecture=_lambda.Architecture.ARM_64,
            handler="handler.handler",
            code=_lambda.Code.from_asset(
                backend,
                bundling=_bundle_bookings_service(),
            ),
            timeout=Duration.seconds(30),
            memory_size=512,
            environment=book_env,
        )
        for t in [
            data_stack.reservations_table,
            data_stack.public_matches_table,
            data_stack.slot_blocks_table,
            data_stack.venues_table,
        ]:
            t.grant_read_write_data(bookings_fn)
        data_stack.profiles_table.grant_read_data(bookings_fn)

        admin_env = {
            **common_env,
            "T4P_SEED_USERS_MOCK_DIR": "/var/task/seed_mock/users",
            "T4P_SEED_BOOKINGS_MOCK_DIR": "/var/task/seed_mock/bookings",
        }
        admin_code = _lambda.Code.from_asset(backend, bundling=_bundle_admin_service())
        admin_fn = _lambda.Function(
            self,
            "Time4padelAdminFn",
            runtime=_lambda.Runtime.PYTHON_3_12,
            architecture=_lambda.Architecture.ARM_64,
            handler="handler.handler",
            code=admin_code,
            timeout=Duration.seconds(120),
            memory_size=512,
            environment=admin_env,
        )
        for t in [
            data_stack.profiles_table,
            data_stack.friends_table,
            data_stack.ranks_table,
            data_stack.venues_table,
            data_stack.reservations_table,
            data_stack.public_matches_table,
            data_stack.slot_blocks_table,
        ]:
            t.grant_read_write_data(admin_fn)
        data_stack.media_bucket.grant_read_write(admin_fn)

        refresh_fn = _lambda.Function(
            self,
            "Time4padelRefreshSamplesFn",
            runtime=_lambda.Runtime.PYTHON_3_12,
            architecture=_lambda.Architecture.ARM_64,
            handler="refresh_samples.handler",
            code=admin_code,
            timeout=Duration.seconds(60),
            memory_size=256,
            environment=admin_env,
        )
        data_stack.public_matches_table.grant_read_write_data(refresh_fn)
        data_stack.slot_blocks_table.grant_read_write_data(refresh_fn)
        events.Rule(
            self,
            "Time4padelRefreshSamplesDaily",
            schedule=events.Schedule.cron(hour="2", minute="0"),
            targets=[events_targets.LambdaFunction(refresh_fn)],
        )

        users_furl = users_fn.add_function_url(
            auth_type=_lambda.FunctionUrlAuthType.NONE,
        )
        venues_furl = venues_fn.add_function_url(
            auth_type=_lambda.FunctionUrlAuthType.NONE,
        )
        book_furl = bookings_fn.add_function_url(
            auth_type=_lambda.FunctionUrlAuthType.NONE,
        )
        admin_furl = admin_fn.add_function_url(
            auth_type=_lambda.FunctionUrlAuthType.NONE,
        )

        gw_env = {
            "TIME4PADEL_GATEWAY_USERS_URL": users_furl.url.rstrip("/"),
            "TIME4PADEL_GATEWAY_VENUES_URL": venues_furl.url.rstrip("/"),
            "TIME4PADEL_GATEWAY_BOOKINGS_URL": book_furl.url.rstrip("/"),
            "TIME4PADEL_GATEWAY_ADMIN_URL": admin_furl.url.rstrip("/"),
        }
        gateway_fn = _lambda.Function(
            self,
            "Time4padelGatewayFn",
            runtime=_lambda.Runtime.PYTHON_3_12,
            architecture=_lambda.Architecture.ARM_64,
            handler="handler.handler",
            code=_lambda.Code.from_asset(
                backend,
                bundling=_bundle_gateway(),
            ),
            timeout=Duration.seconds(29),
            memory_size=256,
            environment=gw_env,
        )

        http_api = apigwv2.HttpApi(
            self,
            "Time4padelHttpApi",
            api_name=f"time4padel-api-{stage}",
            description="time4padel public API (proxied to service Lambdas)",
            cors_preflight=apigwv2.CorsPreflightOptions(
                allow_headers=["*"],
                allow_methods=[
                    apigwv2.CorsHttpMethod(c)
                    for c in (
                        "GET",
                        "POST",
                        "PUT",
                        "PATCH",
                        "DELETE",
                        "HEAD",
                        "OPTIONS",
                    )
                ],
                allow_origins=["*"],
                max_age=Duration.hours(1),
            ),
        )
        integ = apigwv2_integrations.HttpLambdaIntegration("GatewayInt", gateway_fn)
        http_api.add_routes(
            path="/api/{proxy+}",
            methods=[
                apigwv2.HttpMethod(c)
                for c in ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD", "OPTIONS")
            ],
            integration=integ,
        )
        cdk.CfnOutput(
            self,
            "HttpApiUrl",
            value=http_api.api_endpoint,
            export_name=f"Time4padel-HttpApiUrl-{stage}",
        )
        cdk.CfnOutput(
            self,
            "UsersFunctionUrl",
            value=users_furl.url,
            export_name=f"Time4padel-UsersFurl-{stage}",
        )
        cdk.CfnOutput(
            self,
            "ViteApiBase",
            value=http_api.api_endpoint,
            description="Set VITE_API_BASE to this (no trailing slash). FE appends /api/...",
            export_name=f"Time4padel-ViteApiBase-{stage}",
        )
