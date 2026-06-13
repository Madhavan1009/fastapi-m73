from fastapi import FastAPI, HTTPException, Request
from pydantic import BaseModel
from contextlib import asynccontextmanager
from typing import Optional
import time, logging, os

# ── Structured logging (cloud platforms capture stdout) ────────
logging.basicConfig(
    level=logging.INFO,
    format='{"time":"%(asctime)s","level":"%(levelname)s","message":"%(message)s"}',
)
logger = logging.getLogger(__name__)


# ── App startup / shutdown ─────────────────────────────────────
START_TIME = time.time()

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Application starting up")
    yield
    logger.info("Application shutting down")

app = FastAPI(
    title="Module 7.3 — Cloud Deployment & Monitoring",
    version="1.0.0",
    lifespan=lifespan,
)

# ── Environment config (set via cloud platform env vars) ──────
APP_ENV  = os.getenv("APP_ENV",  "development")
APP_NAME = os.getenv("APP_NAME", "fastapi-m73")


# ── Request logging middleware ─────────────────────────────────
@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.time()
    response = await call_next(request)
    duration_ms = round((time.time() - start) * 1000)
    logger.info(f"{request.method} {request.url.path} → {response.status_code} ({duration_ms}ms)")
    return response


# ── In-memory store ────────────────────────────────────────────
orders_db: dict = {
    1: {"id": 1, "product": "Laptop",  "qty": 1, "status": "pending"},
    2: {"id": 2, "product": "Monitor", "qty": 2, "status": "shipped"},
}
next_id = 3


# ── Schemas ───────────────────────────────────────────────────
class Order(BaseModel):
    product: str
    qty: int

class OrderUpdate(BaseModel):
    product: Optional[str] = None
    qty: Optional[int] = None
    status: Optional[str] = None


# ── Health & readiness endpoints ──────────────────────────────
# Cloud platforms (Render, Railway, AWS) ping /health to decide if the
# container is alive. Return 200 = ok, anything else = restart.
@app.get("/health", tags=["Monitoring"])
def health():
    uptime_seconds = round(time.time() - START_TIME)
    return {
        "status": "ok",
        "env":    APP_ENV,
        "app":    APP_NAME,
        "version": "1.1",
        "uptime": f"{uptime_seconds}s",
    }

@app.get("/ready", tags=["Monitoring"])
def readiness():
    """Readiness check — returns 503 if app is not ready to serve traffic."""
    # In a real app, check DB connection here
    return {"ready": True}

@app.get("/metrics", tags=["Monitoring"])
def metrics():
    """Lightweight metrics — replaces Prometheus in this demo."""
    return {
        "total_orders": len(orders_db),
        "uptime_seconds": round(time.time() - START_TIME),
        "env": APP_ENV,
    }


# ── Orders CRUD ───────────────────────────────────────────────
@app.get("/orders", tags=["Orders"])
def list_orders():
    return {"orders": list(orders_db.values()), "total": len(orders_db)}

@app.get("/orders/{order_id}", tags=["Orders"])
def get_order(order_id: int):
    if order_id not in orders_db:
        raise HTTPException(404, "Order not found")
    return orders_db[order_id]

@app.post("/orders", status_code=201, tags=["Orders"])
def create_order(body: Order):
    global next_id
    order = {"id": next_id, **body.model_dump(), "status": "pending"}
    orders_db[next_id] = order
    logger.info(f"Order created: id={next_id} product={body.product}")
    next_id += 1
    return order

@app.put("/orders/{order_id}", tags=["Orders"])
def update_order(order_id: int, body: OrderUpdate):
    if order_id not in orders_db:
        raise HTTPException(404, "Order not found")
    for field, value in body.model_dump(exclude_none=True).items():
        orders_db[order_id][field] = value
    return orders_db[order_id]

@app.delete("/orders/{order_id}", status_code=204, tags=["Orders"])
def delete_order(order_id: int):
    if order_id not in orders_db:
        raise HTTPException(404, "Order not found")
    del orders_db[order_id]
