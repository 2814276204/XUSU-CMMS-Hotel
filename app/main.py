import asyncio
from contextlib import asynccontextmanager, suppress
import logging

from fastapi import Depends, FastAPI
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal, get_db
from app.routes_admin import router as admin_router
from app.routes_auth import router as auth_router
from app.routes_reports import router as reports_router
from app.routes_users import router as users_router
from app.routes_work_orders import router as work_orders_router
from app.services import auto_close_completed_orders, deliver_pending_notifications

logger = logging.getLogger(__name__)


def _run_housekeeping() -> None:
    with SessionLocal() as db:
        auto_close_completed_orders(db)
    deliver_pending_notifications(limit=100)


async def _housekeeping_loop() -> None:
    while True:
        try:
            await asyncio.to_thread(_run_housekeeping)
        except Exception:  # noqa: BLE001
            logger.exception("后台维护任务执行失败")
        await asyncio.sleep(3600)


@asynccontextmanager
async def lifespan(_: FastAPI):
    if len(settings.jwt_secret_key) < 32:
        raise RuntimeError("JWT_SECRET_KEY must contain at least 32 characters")
    task = asyncio.create_task(_housekeeping_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app = FastAPI(title="酒店工单系统", version="0.2.0", lifespan=lifespan)
app.include_router(auth_router)
app.include_router(users_router)
app.include_router(admin_router)
app.include_router(work_orders_router)
app.include_router(reports_router)


@app.get("/health")
def health(db: Session = Depends(get_db)) -> JSONResponse:
    try:
        db.execute(text("SELECT 1"))
    except Exception:  # noqa: BLE001
        logger.exception("健康检查数据库连接失败")
        return JSONResponse({"status": "error"}, status_code=503)
    return JSONResponse({"status": "ok"})

