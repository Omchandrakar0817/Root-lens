import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.services.cloud_execution import (
    acquire_cloud_lease,
    consume_cloud_nonce,
    release_cloud_advisory_lock,
    release_cloud_lease,
    run_cloud_execution,
    try_acquire_cloud_advisory_lock,
    verify_cloud_signature,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["internal"])
_CRON_PATH = "/internal/cron"


@router.post(_CRON_PATH)
def run_scheduled_execution(request: Request, db: Session = Depends(get_db)) -> dict:
    settings = get_settings()
    if settings.scheduled_execution_mode != "cloud":
        raise HTTPException(status_code=404, detail="Not found")

    timestamp = request.headers.get("x-rootlens-timestamp", "")
    nonce = request.headers.get("x-rootlens-nonce", "")
    signature = request.headers.get("x-rootlens-signature", "")
    if request.headers.get("content-length", "0") not in {"", "0"} or "transfer-encoding" in request.headers:
        raise HTTPException(status_code=413, detail="Request body is not accepted")
    if not verify_cloud_signature(
        settings.cloud_cron_hmac_secret,
        timestamp,
        nonce,
        signature,
        request.url.path,
    ):
        raise HTTPException(status_code=401, detail="Invalid scheduler authentication")
    if not consume_cloud_nonce(db, nonce):
        raise HTTPException(status_code=409, detail="Scheduler request replayed")

    advisory_connection, lock_acquired = try_acquire_cloud_advisory_lock()
    if not lock_acquired:
        return {"status": "already_running"}
    lease_token = None
    try:
        lease_token = acquire_cloud_lease(db)
        if lease_token is None:
            return {"status": "already_running"}
        return {"status": "completed", **run_cloud_execution(db, lease_token)}
    except Exception as exc:
        logger.exception("Cloud scheduled execution failed")
        raise HTTPException(status_code=500, detail="Scheduled execution failed") from exc
    finally:
        try:
            if lease_token is not None:
                release_cloud_lease(db, lease_token)
        finally:
            release_cloud_advisory_lock(advisory_connection)
