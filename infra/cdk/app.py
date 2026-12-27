#!/usr/bin/env python3
import os

import aws_cdk as cdk

from time4padel_cdk.cognito_stack import Time4padelCognitoStack
from time4padel_cdk.compute_stack import Time4padelComputeStack
from time4padel_cdk.data_stack import Time4padelDataStack
from time4padel_cdk.frontend_stack import Time4padelFrontendStack

app = cdk.App()

stage: str = str(app.node.try_get_context("stage") or os.environ.get("TIME4PADEL_STAGE", "dev"))
# The live app is in us-east-1. CDK_DEFAULT_REGION is deliberately ignored: the CDK CLI sets it
# from the AWS profile, which would silently target another region.
region: str = os.environ.get("TIME4PADEL_REGION", "us-east-1")
frontend_cloudfront = str(app.node.try_get_context("frontendCloudFront")).lower() not in (
    "0",
    "false",
    "no",
)
cdk_env = cdk.Environment(
    account=os.environ.get("CDK_DEFAULT_ACCOUNT", os.environ.get("AWS_DEFAULT_ACCOUNT")),
    region=region,
)

cog = Time4padelCognitoStack(app, f"Time4padelCognito{stage.title()}", stage=stage, env=cdk_env)
data = Time4padelDataStack(app, f"Time4padelData{stage.title()}", stage=stage, env=cdk_env)
compute = Time4padelComputeStack(
    app,
    f"Time4padelCompute{stage.title()}",
    stage=stage,
    user_pool_id=cog.user_pool.user_pool_id,
    user_pool_client_id=cog.app_client.user_pool_client_id,
    data_stack=data,
    env=cdk_env,
)
compute.add_dependency(cog)
compute.add_dependency(data)

frontend = Time4padelFrontendStack(
    app,
    f"Time4padelFrontend{stage.title()}",
    stage=stage,
    use_cloudfront=frontend_cloudfront,
    env=cdk_env,
)

cdk.Tags.of(app).add("Project", "time4padel")
cdk.Tags.of(app).add("Stage", stage)

app.synth()
