from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas import ConfigRequest, ConfigResponse
from app.services.config_engine import generate_config

router = APIRouter(prefix="/api/config", tags=["config"])


@router.post("/generate", response_model=ConfigResponse)
def generate(request: ConfigRequest, db: Session = Depends(get_db)):
    return generate_config(request, db)
