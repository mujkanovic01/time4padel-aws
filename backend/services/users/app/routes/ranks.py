from fastapi import APIRouter, Depends

from app.dependencies import RanksRepository, get_ranks_repo
from app.schemas import RankItemResponse

router = APIRouter(prefix="/ranks", tags=["ranks"])


@router.get("", response_model=list[RankItemResponse])
def list_ranks(
    repo: RanksRepository = Depends(get_ranks_repo),
) -> list[RankItemResponse]:
    return [RankItemResponse.model_validate(x) for x in repo.list_ranks()]
