from fastapi.middleware.gzip import GZipMiddleware
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.auth import router as auth_router
from app.api.v1.dashboard import router as dashboard_router
from app.api.v1.stocks import router as stocks_router
from app.api.v1.screener import router as screener_router
from app.api.v1.watchlists import router as watchlists_router
from app.api.v1.admin_users import router as admin_users_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.admin_notifications import router as admin_notifications_router
from app.api.v1.realtime_ingest import router as realtime_ingest_router
from app.api.v1.ws import router as ws_router
from app.api.v1.live_ohlc import router as live_ohlc_router
from app.api.v1.market_insight import router as market_insight_router

app = FastAPI(title="DatCapital Stock API", version="1.0.0")
app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "https://datcap.com.vn",
        "https://www.datcap.com.vn",
        "http://localhost:3000",
        "http://127.0.0.1:3000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(admin_users_router, prefix="/api/v1")
app.include_router(auth_router, prefix="/api/v1")
app.include_router(screener_router, prefix="/api/v1")
app.include_router(watchlists_router, prefix="/api/v1")
app.include_router(dashboard_router, prefix="/api/v1")
app.include_router(stocks_router, prefix="/api/v1")
app.include_router(notifications_router, prefix="/api/v1")
app.include_router(admin_notifications_router, prefix="/api/v1")
app.include_router(realtime_ingest_router, prefix="/api/v1")
app.include_router(ws_router, prefix="/api/v1")
app.include_router(live_ohlc_router, prefix="/api/v1")
app.include_router(market_insight_router, prefix="/api/v1")

@app.get("/health")
def health():
    return {"status": "ok"}
