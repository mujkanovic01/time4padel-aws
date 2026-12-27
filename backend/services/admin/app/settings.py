from functools import lru_cache

from time4padel_shared.auth.cognito import CognitoSettings


@lru_cache
def get_settings() -> CognitoSettings:
    return CognitoSettings()
