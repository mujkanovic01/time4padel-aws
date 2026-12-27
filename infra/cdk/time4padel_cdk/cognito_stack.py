from __future__ import annotations

import aws_cdk as cdk
from aws_cdk import Duration, Stack
from aws_cdk import aws_cognito as cognito
from constructs import Construct


class Time4padelCognitoStack(Stack):
    def __init__(self, scope: Construct, id: str, stage: str, **kwargs) -> None:
        super().__init__(scope, id, **kwargs)

        self.user_pool: cognito.UserPool = cognito.UserPool(
            self,
            "Time4padelUserPool",
            user_pool_name=f"time4padel-user-pool-{stage}",
            self_sign_up_enabled=True,
            sign_in_aliases=cognito.SignInAliases(email=True, username=True),
            password_policy=cognito.PasswordPolicy(
                min_length=8,
                require_lowercase=True,
                require_uppercase=True,
                require_digits=True,
                require_symbols=False,
            ),
        )

        self.app_client: cognito.UserPoolClient = self.user_pool.add_client(
            "Time4padelUserPoolClient",
            user_pool_client_name=f"time4padel-spa-client-{stage}",
            auth_flows=cognito.AuthFlow(
                user_password=True,
                user_srp=True,
            ),
            # Cognito allows access/id tokens up to 1 day; default is 60 minutes.
            access_token_validity=Duration.hours(24),
            id_token_validity=Duration.hours(24),
            refresh_token_validity=Duration.days(30),
        )

        cdk.CfnOutput(self, "UserPoolId", value=self.user_pool.user_pool_id, export_name=f"Time4padel-UserPoolId-{stage}")
        cdk.CfnOutput(
            self,
            "UserPoolClientId",
            value=self.app_client.user_pool_client_id,
            export_name=f"Time4padel-UserPoolClientId-{stage}",
        )
        cdk.CfnOutput(
            self,
            "UserPoolIssuer",
            value=f"https://cognito-idp.{self.region}.amazonaws.com/{self.user_pool.user_pool_id}",
            export_name=f"Time4padel-UserPoolIssuer-{stage}",
        )
