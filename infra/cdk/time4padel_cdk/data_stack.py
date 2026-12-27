from __future__ import annotations

import aws_cdk as cdk
from aws_cdk import RemovalPolicy, Stack
from aws_cdk import aws_dynamodb as dynamodb
from aws_cdk import aws_s3 as s3
from constructs import Construct


class Time4padelDataStack(Stack):
    def __init__(self, scope: Construct, id: str, stage: str, **kwargs) -> None:
        super().__init__(scope, id, **kwargs)
        pfx = f"time4padel-{stage}"

        self.media_bucket: s3.Bucket = s3.Bucket(
            self,
            "Time4padelMedia",
            bucket_name=None,
            block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
            encryption=s3.BucketEncryption.S3_MANAGED,
            removal_policy=RemovalPolicy.RETAIN,
            auto_delete_objects=False,
            cors=[s3.CorsRule(allowed_methods=[s3.HttpMethods.GET, s3.HttpMethods.PUT, s3.HttpMethods.HEAD], allowed_origins=["*"], allowed_headers=["*"], max_age=3000)],
        )

        self.profiles_table = dynamodb.Table(
            self,
            "Time4padelProfiles",
            table_name=f"{pfx}-profiles",
            partition_key=dynamodb.Attribute(name="userId", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.friends_table = dynamodb.Table(
            self,
            "Time4padelFriends",
            table_name=f"{pfx}-friends",
            partition_key=dynamodb.Attribute(name="userId", type=dynamodb.AttributeType.STRING),
            sort_key=dynamodb.Attribute(name="friendId", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.ranks_table = dynamodb.Table(
            self,
            "Time4padelRanks",
            table_name=f"{pfx}-ranks",
            partition_key=dynamodb.Attribute(name="id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.venues_table = dynamodb.Table(
            self,
            "Time4padelVenues",
            table_name=f"{pfx}-venues",
            partition_key=dynamodb.Attribute(name="venueId", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.reservations_table = dynamodb.Table(
            self,
            "Time4padelReservations",
            table_name=f"{pfx}-reservations",
            partition_key=dynamodb.Attribute(name="id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN,
        )
        self.reservations_table.add_global_secondary_index(
            index_name="userIdIndex",
            partition_key=dynamodb.Attribute(name="user_id", type=dynamodb.AttributeType.STRING),
            projection_type=dynamodb.ProjectionType.ALL,
        )

        self.public_matches_table = dynamodb.Table(
            self,
            "Time4padelPublicMatches",
            table_name=f"{pfx}-public-matches",
            partition_key=dynamodb.Attribute(name="id", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN,
        )

        self.slot_blocks_table = dynamodb.Table(
            self,
            "Time4padelSlotBlocks",
            table_name=f"{pfx}-slot-blocks",
            partition_key=dynamodb.Attribute(name="slotKey", type=dynamodb.AttributeType.STRING),
            billing_mode=dynamodb.BillingMode.PAY_PER_REQUEST,
            removal_policy=RemovalPolicy.RETAIN,
        )

        cdk.CfnOutput(self, "MediaBucketName", value=self.media_bucket.bucket_name, export_name=f"Time4padel-MediaBucket-{stage}")
