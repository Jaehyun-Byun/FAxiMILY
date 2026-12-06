# (2026-11-30) @Gomchiiii 환경변수 로드와 Mock·SOLAPI 라우터 등록을 포함한 FastAPI 애플리케이션 진입점입니다.

from contextlib import asynccontextmanager
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware


PROJECT_ROOT = Path(__file__).resolve().parents[3]
load_dotenv(PROJECT_ROOT / ".env")
load_dotenv(PROJECT_ROOT / "solapi.env", override=False)

from app.dashboard import router as dashboard_router
from app.family import router as family_router
from app.fax import router as fax_router, status_router as fax_status_router
from app.fax_auto_reply import (
    AutoReplySettings,
    monitor_router as fax_monitor_router,
    router as fax_auto_reply_router,
    worker as auto_reply_worker,
)
from app.fax_macro import router as fax_macro_router
from app.letter import router as letter_router
from app.memory import router as memory_router
from app.solapi_fax import router as solapi_fax_router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if "pytest" not in sys.modules and AutoReplySettings.from_environment().enabled:
        auto_reply_worker.start()
    try:
        yield
    finally:
        auto_reply_worker.stop()


app = FastAPI(title="FAXAI API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(dashboard_router)
app.include_router(family_router)
app.include_router(fax_router)
app.include_router(fax_status_router)
app.include_router(fax_auto_reply_router)
app.include_router(fax_monitor_router)
app.include_router(fax_macro_router)
app.include_router(letter_router)
app.include_router(memory_router)
app.include_router(solapi_fax_router)

if os.getenv("FAXAI_DEV_MODE") == "1":
    from app.dev import router as dev_router

    app.include_router(dev_router)


@app.get("/health", tags=["system"])
def get_health() -> dict[str, str]:
    return {"status": "ok"}

