from __future__ import annotations

from aws_cdk import BundlingOptions, DockerImage

"""
IMPORTANT: bundling platform MUST match the Lambda Architecture used in compute_stack.
We run Lambdas on ARM64 so pip wheels (e.g. pydantic-core) match the Lambda runtime.
"""
_IMAGE = "public.ecr.aws/sam/build-python3.12:latest-arm64"
_PLATFORM = "linux/arm64"


def _bundle_user_service() -> BundlingOptions:
    return BundlingOptions(
        image=DockerImage.from_registry(_IMAGE),
        platform=_PLATFORM,
        command=[
            "bash",
            "-c",
            r"""
set -euo pipefail
cd /asset-input
pip install 'fastapi>=0.110' mangum 'uvicorn[standard]' 'httpx' 'pydantic>=2' 'pydantic-settings' 'python-jose[cryptography]' 'email-validator' -t /asset-output -q
cp -r shared/time4padel_shared/src/time4padel_shared /asset-output/
cp -r services/users/app /asset-output/
cp services/users/handler.py /asset-output/
            """.strip(),
        ],
    )


def _bundle_venues_service() -> BundlingOptions:
    return BundlingOptions(
        image=DockerImage.from_registry(_IMAGE),
        platform=_PLATFORM,
        command=[
            "bash",
            "-c",
            r"""
set -euo pipefail
cd /asset-input
pip install 'fastapi>=0.110' mangum 'uvicorn[standard]' 'httpx' 'pydantic>=2' 'pydantic-settings' 'email-validator' -t /asset-output -q
cp -r shared/time4padel_shared/src/time4padel_shared /asset-output/
cp -r services/venues/app /asset-output/
cp services/venues/handler.py /asset-output/
            """.strip(),
        ],
    )


def _bundle_bookings_service() -> BundlingOptions:
    return BundlingOptions(
        image=DockerImage.from_registry(_IMAGE),
        platform=_PLATFORM,
        command=[
            "bash",
            "-c",
            r"""
set -euo pipefail
cd /asset-input
pip install 'fastapi>=0.110' mangum 'uvicorn[standard]' 'httpx' 'pydantic>=2' 'pydantic-settings' 'python-jose[cryptography]' 'email-validator' -t /asset-output -q
cp -r shared/time4padel_shared/src/time4padel_shared /asset-output/
cp -r services/bookings/app /asset-output/
cp services/bookings/handler.py /asset-output/
            """.strip(),
        ],
    )


def _bundle_admin_service() -> BundlingOptions:
    return BundlingOptions(
        image=DockerImage.from_registry(_IMAGE),
        platform=_PLATFORM,
        command=[
            "bash",
            "-c",
            r"""
set -euo pipefail
cd /asset-input
pip install 'fastapi>=0.110' mangum 'uvicorn[standard]' 'httpx' 'pydantic>=2' 'pydantic-settings' 'python-jose[cryptography]' 'email-validator' 'boto3>=1.34' -t /asset-output -q
cp -r shared/time4padel_shared/src/time4padel_shared /asset-output/
mkdir -p /asset-output/scripts /asset-output/seed_mock/users /asset-output/seed_mock/bookings
cp scripts/seed_core.py /asset-output/scripts/
cp services/users/mock_data/*.json /asset-output/seed_mock/users/
cp services/bookings/mock_data/*.json /asset-output/seed_mock/bookings/
if [ -d services/bookings/mock_data/venue_heroes ]; then cp -r services/bookings/mock_data/venue_heroes /asset-output/seed_mock/bookings/; fi
cp -r services/admin/app /asset-output/
cp services/admin/handler.py /asset-output/
            """.strip(),
        ],
    )


def _bundle_gateway() -> BundlingOptions:
    return BundlingOptions(
        image=DockerImage.from_registry(_IMAGE),
        platform=_PLATFORM,
        command=[
            "bash",
            "-c",
            r"""
set -euo pipefail
cd /asset-input
pip install 'fastapi>=0.110' mangum 'httpx' 'pydantic>=2' 'pydantic-settings' 'uvicorn[standard]' -t /asset-output -q
cp -r gateway/app /asset-output/
cp gateway/handler.py /asset-output/
            """.strip(),
        ],
    )
