from fastapi import APIRouter

from state import model_state

router = APIRouter()


@router.get("/historical-spreads")
def get_historical():
    return model_state["payloads"]["historical-spreads"]


@router.get("/backtest")
def get_backtest():
    """Real-time backtest: each month scored by a model fitted only on data up to that month."""
    return model_state["payloads"]["backtest"]


@router.get("/metrics")
def get_metrics():
    """Out-of-sample AUC, Brier score, calibration and episode lead times."""
    return model_state["payloads"]["metrics"]
