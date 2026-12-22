from fastapi import APIRouter

from state import model_state

router = APIRouter()


@router.get("/")
def get_scores():
    return model_state["payloads"]["scores"]
