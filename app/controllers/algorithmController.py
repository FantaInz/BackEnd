from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.controllers.auth.common import get_current_user
from app.models.user import User
from app.services.algorithm import algorithmService
from app.utils.database import get_db
from app.views.optimizerConstrains import (
    SensitivityAnalysisRequest,
    SensitivityAnalysisResponse,
)


router = APIRouter(prefix="/algorithm", tags=["algorithm"])


@router.post("/sensitivity", response_model=SensitivityAnalysisResponse)
def run_sensitivity_analysis(
    constrains: SensitivityAnalysisRequest,
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
) -> SensitivityAnalysisResponse:
    return algorithmService.run_sensitivity_analysis(constrains, db, user)
