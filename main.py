from fastapi import FastAPI, Header, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from collections import defaultdict, deque
import time
import uuid
import base64

app = FastAPI()

# ---------------- CORS ----------------

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------- CONFIG ----------------

TOTAL_ORDERS = 58
RATE_LIMIT = 16
WINDOW = 10

# ---------------- STORAGE ----------------

idempotency_store = {}

rate_buckets = defaultdict(deque)

catalog = [
    {
        "id": i,
        "name": f"Order {i}"
    }
    for i in range(1, TOTAL_ORDERS + 1)
]


class OrderRequest(BaseModel):
    item: str = "sample"
    quantity: int = 1


# ---------------- RATE LIMIT ----------------

@app.middleware("http")
async def rate_limit(request, call_next):

    client = request.headers.get(
        "X-Client-Id",
        "anonymous"
    )

    now = time.time()

    bucket = rate_buckets[client]

    while bucket and now - bucket[0] > WINDOW:
        bucket.popleft()

    if len(bucket) >= RATE_LIMIT:

        retry = int(WINDOW - (now - bucket[0])) + 1

        return Response(
            status_code=429,
            headers={
                "Retry-After": str(retry)
            }
        )

    bucket.append(now)

    return await call_next(request)


# ---------------- POST /orders ----------------

@app.post("/orders", status_code=201)
def create_order(
    order: OrderRequest,
    response: Response,
    idempotency_key: str = Header(None, alias="Idempotency-Key")
):

    if not idempotency_key:
        raise HTTPException(400, "Missing Idempotency-Key")

    if idempotency_key in idempotency_store:
        response.status_code = 200
        return idempotency_store[idempotency_key]

    new_order = {
        "id": str(uuid.uuid4()),
        "item": order.item,
        "quantity": order.quantity
    }

    idempotency_store[idempotency_key] = new_order

    return new_order


# ---------------- GET /orders ----------------

@app.get("/orders")
def list_orders(
    limit: int = 10,
    cursor: str | None = None
):

    start = 0

    if cursor:
        try:
            start = int(
                base64.b64decode(cursor).decode()
            )
        except:
            start = 0

    end = min(start + limit, TOTAL_ORDERS)

    items = catalog[start:end]

    next_cursor = None

    if end < TOTAL_ORDERS:
        next_cursor = base64.b64encode(
            str(end).encode()
        ).decode()

    return {
        "items": items,
        "next_cursor": next_cursor
    }
