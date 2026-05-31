import uuid

from fastapi import APIRouter

router = APIRouter(prefix="/analyze", tags=["analysis"])


@router.post("", status_code=202)
async def submit_analysis():
    raise NotImplementedError


@router.get("/{report_id}")
async def get_report(report_id: uuid.UUID):
    raise NotImplementedError
