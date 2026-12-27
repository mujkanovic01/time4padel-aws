from time4padel_shared.models.base import ApiModel


class UserPublicResponse(ApiModel):
    id: str
    name: str
    nick: str
    rank: str
    avatar: str
    avatarUrl: str | None = None


class UserMeResponse(ApiModel):
    id: str
    name: str
    nick: str
    rank: str
    avatar: str
    email: str | None = None
    firstName: str | None = None
    lastName: str | None = None
    nickname: str | None = None
    bio: str | None = None
    avatarS3Key: str | None = None
    """Short-lived URL to display avatar (when avatarS3Key is set in deployed env)."""
    avatarUrl: str | None = None


class PatchMeRequest(ApiModel):
    firstName: str | None = None
    lastName: str | None = None
    nickname: str | None = None
    bio: str | None = None
    rank: str | None = None
    email: str | None = None
    avatarS3Key: str | None = None


class AvatarPresignRequest(ApiModel):
    contentType: str = "image/jpeg"


class AvatarPresignResponse(ApiModel):
    uploadUrl: str
    key: str
    bucket: str


class AuthEmailPasswordRequest(ApiModel):
    email: str
    password: str | None = None
    """Optional human-friendly username captured during signup onboarding."""
    nickname: str | None = None


class RefreshRequest(ApiModel):
    refresh_token: str


class ForgotPasswordRequest(ApiModel):
    email: str


class ConfirmForgotPasswordRequest(ApiModel):
    email: str
    confirmation_code: str
    new_password: str


class ChangePasswordRequest(ApiModel):
    current_password: str
    new_password: str


class TokenResponse(ApiModel):
    access_token: str
    id_token: str
    refresh_token: str
    expires_in: int
    token_type: str = "Bearer"


class RankItemResponse(ApiModel):
    v: str
    name: str
    desc: str
    tier: int
