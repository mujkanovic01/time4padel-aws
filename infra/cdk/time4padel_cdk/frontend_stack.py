from __future__ import annotations

import aws_cdk as cdk
from aws_cdk import Duration, RemovalPolicy, Stack
from aws_cdk import aws_cloudfront as cloudfront
from aws_cdk import aws_cloudfront_origins as cloudfront_origins
from aws_cdk import aws_s3 as s3
from constructs import Construct


class Time4padelFrontendStack(Stack):
    """
    Static website bucket for time4padel (Vite dist). Upload with `time-for-padel/deploy.sh`.

    When use_cloudfront is True (default): private bucket + CloudFront (HTTPS, SPA routing).
    When False: public S3 website endpoint (HTTP only); simpler and slightly cheaper.
    """

    def __init__(
        self,
        scope: Construct,
        id: str,
        *,
        stage: str,
        use_cloudfront: bool = True,
        **kwargs,
    ) -> None:
        super().__init__(scope, id, **kwargs)

        if use_cloudfront:
            self.website_bucket = s3.Bucket(
                self,
                "Time4padelFeBucket",
                block_public_access=s3.BlockPublicAccess.BLOCK_ALL,
                encryption=s3.BucketEncryption.S3_MANAGED,
                removal_policy=RemovalPolicy.DESTROY,
                auto_delete_objects=True,
            )
            oai = cloudfront.OriginAccessIdentity(
                self,
                "Time4padelFeOAI",
                comment=f"time4padel fe {stage}",
            )
            self.website_bucket.grant_read(oai)

            dist = cloudfront.Distribution(
                self,
                "Time4padelFeDistribution",
                comment=f"time4padel web {stage}",
                default_root_object="index.html",
                default_behavior=cloudfront.BehaviorOptions(
                    origin=cloudfront_origins.S3BucketOrigin.with_origin_access_identity(
                        self.website_bucket,
                        origin_access_identity=oai,
                    ),
                    viewer_protocol_policy=cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
                    allowed_methods=cloudfront.AllowedMethods.ALLOW_GET_HEAD_OPTIONS,
                    cached_methods=cloudfront.CachedMethods.CACHE_GET_HEAD_OPTIONS,
                    compress=True,
                ),
                error_responses=[
                    cloudfront.ErrorResponse(
                        http_status=403,
                        response_http_status=200,
                        response_page_path="/index.html",
                        ttl=Duration.seconds(0),
                    ),
                    cloudfront.ErrorResponse(
                        http_status=404,
                        response_http_status=200,
                        response_page_path="/index.html",
                        ttl=Duration.seconds(0),
                    ),
                ],
                price_class=cloudfront.PriceClass.PRICE_CLASS_100,
            )

            public_url = f"https://{dist.distribution_domain_name}"
            cdk.CfnOutput(
                self,
                "FrontendBucketName",
                value=self.website_bucket.bucket_name,
                description="Target for aws s3 sync (see time-for-padel/deploy.sh)",
                export_name=f"Time4padel-FrontendBucket-{stage}",
            )
            cdk.CfnOutput(
                self,
                "FrontendPublicUrl",
                value=public_url,
                description="HTTPS URL (CloudFront)",
                export_name=f"Time4padel-FrontendPublicUrl-{stage}",
            )
            cdk.CfnOutput(
                self,
                "FrontendDistributionId",
                value=dist.distribution_id,
                description="Invalidate after S3 sync (see time-for-padel/deploy.sh)",
                export_name=f"Time4padel-FrontendDistributionId-{stage}",
            )
        else:
            self.website_bucket = s3.Bucket(
                self,
                "Time4padelFeBucket",
                block_public_access=s3.BlockPublicAccess(
                    block_public_acls=False,
                    block_public_policy=False,
                    ignore_public_acls=False,
                    restrict_public_buckets=False,
                ),
                public_read_access=True,
                website_index_document="index.html",
                website_error_document="index.html",
                encryption=s3.BucketEncryption.S3_MANAGED,
                removal_policy=RemovalPolicy.DESTROY,
                auto_delete_objects=True,
            )
            website_host = self.website_bucket.bucket_website_domain_name
            public_url = f"http://{website_host}"
            cdk.CfnOutput(
                self,
                "FrontendBucketName",
                value=self.website_bucket.bucket_name,
                description="Target for aws s3 sync (see time-for-padel/deploy.sh)",
                export_name=f"Time4padel-FrontendBucket-{stage}",
            )
            cdk.CfnOutput(
                self,
                "FrontendPublicUrl",
                value=public_url,
                description="HTTP URL (S3 website hosting)",
                export_name=f"Time4padel-FrontendPublicUrl-{stage}",
            )
