from time4padel_shared.models.base import ApiModel


class UserProfileRecord(ApiModel):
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
