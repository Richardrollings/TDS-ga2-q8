import time
import uuid
import base64
from collections import defaultdict, deque

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

app = FastAPI(title="Orders API")

# -------------------------
# CORS
# -------------------------
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# -------------------------
# CONFIG
# -------------------------
TOTAL_ORDERS = 58
RATE_LIMIT = 16
WINDOW = 10

# -------------------------
# In-memory storage
# -------------------------
idempotency_store = {}

rate_limits = defaultdict(deque)

catalog = [
    {
        "id": i,
        "item": f"Item {i}",
        "status": "created"
    }
    for i in range(1, TOTAL_ORDERS + 1)
]


class OrderRequest(BaseModel):
    item: str = "sample"
    quantity: int = 1


# -------------------------
# Rate Limiter Middleware
# -------------------------
@app.middleware("http")
async def rate_limit(request: Request, call_next):

    client = request.headers.get("X-Client-Id", "anonymous")

    now = time.time()

    bucket = rate_limits[client]

    while bucket and now - bucket[0] > WINDOW:
        bucket.popleft()

    if len(bucket) >= RATE_LIMIT:
        retry_after = max(1, int(WINDOW - (now - bucket[0])))

        return JSONResponse(
            status_code=429,
            headers={
                "Retry-After": str(retry_after)
            },
            content={
                "detail": "Rate limit exceeded"
            }
        )

    bucket.append(now)

    return await call_next(request)


# -------------------------
# Health endpoint
# -------------------------
@app.get("/")
def home():
    return {
        "status": "running"
    }


# -------------------------
# Create Order
# -------------------------
@app.post("/orders", status_code=201)
def create_order(
    order: OrderRequest,
    idempotency_key: str = Header(
        None,
        alias="Idempotency-Key"
    ),
):

    if not idempotency_key:
        raise HTTPException(
            status_code=400,
            detail="Missing Idempotency-Key"
        )

    if idempotency_key in idempotency_store:
        return idempotency_store[idempotency_key]

    created = {
        "id": str(uuid.uuid4()),
        "item": order.item,
        "quantity": order.quantity,
    }

    idempotency_store[idempotency_key] = created

    return created


# -------------------------
# Pagination
# -------------------------
@app.get("/orders")
def list_orders(
    limit: int = 10,
    cursor: str | None = None,
):

    start = 0

    if cursor:
        try:
            start = int(
                base64.urlsafe_b64decode(cursor.encode()).decode()
            )
        except Exception:
            start = 0

    end = min(start + limit, TOTAL_ORDERS)

    items = catalog[start:end]

    next_cursor = None

    if end < TOTAL_ORDERS:
        next_cursor = base64.urlsafe_b64encode(
            str(end).encode()
        ).decode()

    return {
        "items": items,
        "next_cursor": next_cursor,
    }
