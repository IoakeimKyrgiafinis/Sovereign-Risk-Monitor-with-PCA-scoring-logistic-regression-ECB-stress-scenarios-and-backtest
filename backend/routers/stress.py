from fastapi import APIRouter, HTTPException

from state import model_state

router = APIRouter()


@router.get("/scenarios")
def get_scenarios():
    return model_state["payloads"]["scenarios"]


@router.get("/{scenario_name}")
def get_stress(scenario_name: str):
    stress = model_state["payloads"]["stress"]
    if scenario_name not in stress:
        raise HTTPException(
            status_code=404,
            detail=f"Scenario '{scenario_name}' not found. Available: {list(stress)}",
        )
    return stress[scenario_name]
