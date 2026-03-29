# System Architecture

## Overview

**Pragmatic Domain-Driven Clean Architecture** with async-first design. 8 business domains + 2 shared layers. 3,848 LOC, 36 endpoints, 234 tests (88% coverage).

```
HTTP Request Flow:
┌─────────────┐
│HTTP Client  │
└──────┬──────┘
       │ HTTPS
       ▼
┌──────────────────┐
│Uvicorn (async)   │ 4 worker processes
└──────┬───────────┘
       │
       ▼
┌──────────────────────────────┐
│FastAPI Router + Middleware   │ CORS, QueryCounter
├──────────────────────────────┤
│  Depends(get_session)        │ Dependency Injection
│  Depends(get_current_user)   │
│  Depends(check_role)         │
└──────┬───────────────────────┘
       │
       ▼
┌──────────────────────────────┐
│AsyncSession (expire_on_commit=False)
│  selectinload() eager fetch  │ No implicit I/O
└──────┬───────────────────────┘
       │
       ▼
    asyncpg (async driver)
       │
       ▼
┌──────────────────┐
│PostgreSQL 16     │ Connection pool: 20
│ACID + FTS        │ Pre-ping, recycle 3600s
└──────────────────┘

Background Tasks:
┌──────────┐
│Route:    │
│delay()   │ Enqueue task to Redis
└────┬─────┘
     │
     ▼
┌──────────────┐
│ Redis Queue  │
└────┬─────────┘
     │
     ▼
┌──────────────────────┐
│Celery Worker         │ Sync SQLAlchemy
│(Task Execution)      │ Max retries: 3
└──────┬───────────────┘
       │
       ▼
     PostgreSQL
```

## Domains (8 + Foundation + Testing)

| Phase | Domain | Files | LOC | Endpoints | Key Features |
|-------|--------|-------|-----|-----------|--------------|
| 1 | Foundation | 6 | ~200 | 1 | Config, database, celery, Docker |
| 2 | **auth** | 7 | 311 | 5 | JWT, RBAC, password hashing, refresh |
| 3 | **products** | 7 | 710 | 8 | CRUD, FTS search, categories, related |
| 4 | **cart** | 7 | 370 | 5 | Add/remove items, price snapshot, clear |
| 5 | **orders** | 7 | 516 | 5 | Status machine, fulfillment, audit trail |
| 6 | **payments** | 8 | 515 | 4 | Stripe checkout, webhooks, refunds |
| 7 | **inventory** | 7 | 311 | 3 | Stock tracking, reservations, constraints |
| 8 | **reviews** | 7 | 413 | 6 | Ratings, aggregates, moderation, verification |
| 9 | **notifications** | 4 | 253 | 4 tasks | Email via Celery, SMTP, templates |
| 10 | Testing | 30+ | — | — | 234 tests, 88% coverage, query counter |

**Total:** 68 files, ~3,848 LOC, 36 HTTP endpoints + 4 Celery tasks

## Shared Layers

### core/ (~194 LOC)
```
src/core/
├── config.py       # Pydantic Settings: DB, Redis, Stripe, SMTP, JWT, CORS
├── exceptions.py   # AppException hierarchy + global handlers
├── logging.py      # JSON logger setup + get_logger()
└── security.py     # hash_password(), verify_password(), create_access_token(), decode_token()
```

**Exception hierarchy:**
- `NotFoundException` (404) — User not found, product missing
- `UnauthorizedException` (401) — Invalid token, expired token
- `ForbiddenException` (403) — Insufficient permissions, banned user
- `BadRequestException` (400) — Validation error, invalid input
- `ConflictException` (409) — Duplicate email, unique constraint violation

**Security functions:**
- `hash_password(password: str) -> str` — Bcrypt with salt
- `verify_password(plain: str, hashed: str) -> bool` — Bcrypt comparison
- `create_access_token(user_id: int, role: str, exp_minutes: int) -> str` — JWT HS256
- `decode_token(token: str) -> dict` — JWT validation + claim extraction

### infra/ (~183 LOC)
```
src/infra/
├── database.py            # AsyncSession factory, Base ORM model, get_session()
├── cache.py               # Redis client, connection pooling, get_redis()
├── celery_app.py          # Celery config, task auto-discovery
├── middleware/
│   └── query_counter.py   # Request middleware: counts SQL queries, adds X-Query-Count header
└── migrations/            # Alembic: 7 async migrations (users, products, cart, orders, payments, inventory, reviews)
```

**Database setup:**
- SQLAlchemy 2.0 async with asyncpg driver
- `expire_on_commit=False` → prevents implicit I/O
- Pool: 20 connections, max_overflow=0, pre_ping=True, recycle=3600s
- Migrations auto-run on Docker startup

**Cache (Redis):**
- Session token blacklist
- Product data TTL (5 min cache, 1 hour max staleness)
- Task queue backend
- Rate limiting counters (future)

**Celery config:**
- Broker: Redis (same URL as cache)
- Backend: Redis
- Serializer: JSON (no pickle)
- Acks late: true (acknowledge after task completion)
- Max retries: 3 with exponential backoff

## Data Flow Detailed

### Synchronous Request → Response Flow (HTTP)
```python
# 1. Client sends request
POST /auth/login

# 2. FastAPI router matches request
@router.post("/login")
async def login(credentials: LoginSchema) -> TokenSchema:

# 3. Dependencies resolved (injected)
session: AsyncSession = Depends(get_session)  # Created
# (Actual: passed as function parameter)

# 4. Service called with dependencies
service = AuthService(AuthRepository(session))
tokens = await service.authenticate(credentials.email, credentials.password)

# 5. Service/Repo execute async queries
stmt = select(User).filter(User.email == credentials.email)
result = await session.execute(stmt)
user = result.scalar_one_or_none()

# 6. asyncpg sends query to PostgreSQL
# Awaits result asynchronously (non-blocking)

# 7. PostgreSQL processes query
SELECT * FROM users WHERE email = 'user@test.com'

# 8. Result unpacked and mapped to ORM model
User(id=123, email='user@test.com', password_hash='...')

# 9. Service returns response schema (not ORM model)
return TokenSchema(access_token='...', refresh_token='...')

# 10. FastAPI serializes to JSON
{"access_token": "...", "refresh_token": "..."}

# 11. Session cleanup
# Auto-commit on success, auto-rollback on exception
# (No lazy loading because of expire_on_commit=False)

# 12. Response sent to client
200 OK
```

### Asynchronous Background Task Flow (Celery)
```python
# 1. Route handler triggers task
send_welcome_email.delay(user_id=123)

# 2. Task published to Redis queue
PUBLISH "celery" {"task_id": "abc123", "user_id": 123, ...}

# 3. Celery worker picks up task
# (Worker running in separate container)

# 4. Task executes (sync code boundary)
@celery_app.task(max_retries=3)
def send_welcome_email(user_id: int):
    try:
        # Sync SQLAlchemy at worker
        user = db.session.query(User).get(user_id)

        # SMTP blocking call
        send_email(user.email, "Welcome to our platform!")

    except SMTPException as exc:
        # Retry with exponential backoff
        send_welcome_email.retry(exc=exc, countdown=60)

# 5. On success: Task marked complete in Redis
# On failure: Retried up to 3 times
```

## Docker Compose Architecture

```yaml
services:
  web:                    # Uvicorn + FastAPI
    - depends_on: [db, redis, migrate]
    - Health check: GET /health
    - Port: 8000

  db:                     # PostgreSQL 16
    - Port: 5432
    - Volume: postgres_data (persistent)
    - Health check: pg_isready

  redis:                  # Redis 7
    - Port: 6379
    - Health check: redis-cli ping

  migrate:                # Alembic migrations
    - depends_on: db (healthy)
    - One-shot: runs then exits
    - Pre-condition: web waits for this

  celery-worker:          # Celery worker
    - depends_on: [db, redis]
    - Long-running: processes tasks

  celery-beat:            # Celery scheduler
    - depends_on: [redis]
    - Scheduled tasks (future)
```

**Startup order:**
1. db, redis start (no dependencies)
2. migrate waits for db healthy, then runs migrations
3. web, celery-worker wait for migrate complete
4. celery-beat starts with redis
5. All services report health checks

## Authentication & Authorization

**JWT Flow:**
```
User submits email + password
        ↓
POST /auth/register OR POST /auth/login
        ↓
Service hashes password (bcrypt), stores in DB
        ↓
Service generates tokens:
  - access_token (HS256, 1 hour expiry)
  - refresh_token (HS256, 7 day expiry)
        ↓
Client stores tokens (localStorage, secure storage)
        ↓
Client sends access_token in Authorization header:
  Authorization: Bearer <access_token>
        ↓
Protected route:
  @router.get("/me")
  async def get_profile(current_user: User = Depends(get_current_user)):
        ↓
get_current_user dependency:
  1. Extract token from header
  2. Verify signature (HS256)
  3. Check expiry
  4. Decode claims (user_id, role)
  5. Query User from DB
  6. Return User object to route
        ↓
Route uses current_user to check permissions
```

**Roles:** admin, vendor, customer (enforced in route dependencies)

## Payment Flow (Stripe Checkout + Webhooks)

```
User clicks "Checkout"
        ↓
POST /payments/checkout {order_id: 123}
        ↓
Service queries order from DB
        ↓
Service creates Stripe Checkout session:
  stripe.checkout.Session.create(
    payment_method_types=['card'],
    line_items=[...],
    success_url='https://example.com/success',
    cancel_url='https://example.com/cancel',
  )
        ↓
Stripe returns session_id
        ↓
Service saves Payment record:
  Payment(order_id=123, stripe_session_id='...')
        ↓
Response: {checkout_url: 'https://checkout.stripe.com/...'}
        ↓
Client redirects to checkout_url
        ↓
User enters card → Stripe processes payment
        ↓
Stripe sends webhook:
  POST /payments/webhook
  {event_type: 'checkout.session.completed', ...}
        ↓
Webhook handler:
  1. Verify signature (HMAC-SHA256)
  2. Check idempotency key (prevent duplicates)
  3. Update Payment.status = 'completed'
  4. Trigger Celery task: send_payment_received_email
  5. Update Order.status = 'confirmed'
        ↓
Async task sends email (non-blocking)
```

## Search Implementation (PostgreSQL FTS)

**Setup:**
- Product model has `search_vector` column (tsvector type)
- Trigger updates search_vector when title/description change
- GIN index on search_vector (fast query)

**Query:**
```sql
SELECT * FROM products
WHERE search_vector @@ plainto_tsquery('laptop')
ORDER BY ts_rank(search_vector, plainto_tsquery('laptop')) DESC
LIMIT 20;
```

**No Elasticsearch in Phase 1** (PostgreSQL FTS sufficient for 1000+ products)

## Inventory & Stock Management

**Stock columns on Inventory model:**
- `total_stock` — Physical count in warehouse
- `available_stock` — Can be purchased
- `reserved_stock` — Reserved for in-progress checkouts

**Flow:**
```
1. User clicks "Buy" → Checkout → Reserve inventory
   Inventory.available_stock -= qty
   Inventory.reserved_stock += qty

2. Payment succeeds → Confirm reservation
   Inventory.reserved_stock -= qty
   (available_stock already decremented)

3. Order cancelled → Release reservation
   Inventory.available_stock += qty
   Inventory.reserved_stock -= qty
```

**Constraints:**
- available_stock >= 0 (check constraint)
- reserved_stock + available_stock <= total_stock
- No overselling

## Database Schema Highlights

**11 tables:**
- `users` — email (unique), password_hash, role, timestamps
- `categories` — name, description
- `products` — title, description, price, stock, vendor_id, search_vector (tsvector), category_id
- `carts` — user_id, timestamps
- `cart_items` — cart_id, product_id, quantity, price_at_time
- `orders` — user_id, status (enum), total, timestamps (created, confirmed)
- `order_items` — order_id, product_id, quantity, price, subtotal
- `payments` — order_id, stripe_session_id (unique), status, amount
- `processed_events` — event_key (unique, idempotency), processed_at
- `inventory` — product_id (unique FK), total_stock, available_stock, reserved_stock
- `reviews` — product_id, user_id (unique constraint together), rating (1-5), title, comment, verified_purchase

**Indexes:**
- `users(email)` — unique, login
- `products(search_vector)` — GIN, FTS
- `orders(user_id, created_at)` — range queries
- `cart_items(user_id)` — user's cart lookup
- `reviews(product_id)` — product reviews
- `payments(stripe_session_id)` — webhook idempotency

## Query Optimization

**No N+1 queries:**
```python
# WRONG: N+1 on lazy load
orders = await session.execute(select(Order))
for order in orders:
    print(order.user.email)  # Implicit query per order!

# CORRECT: Eager load with selectinload
orders = await session.execute(
    select(Order).options(selectinload(Order.user))
)
```

**Query counter middleware:**
- Logs SQL count per request
- Adds `X-Query-Count` header
- Tests assert query count <= threshold
- Detects N+1 patterns

## Error Handling

**HTTP error responses:**
```json
{
  "detail": "User not found"
}
```

**Async exception flow:**
```python
@router.get("/users/{user_id}")
async def get_user(user_id: int, session: AsyncSession = Depends(get_session)):
    try:
        repo = UserRepository(session)
        user = await repo.get_by_id(user_id)

        if not user:
            raise NotFoundException(detail="User not found")  # 404

        return UserSchema.model_validate(user)

    except SQLAlchemyError:
        # Auto-rollback on exception
        raise InternalServerError()
```

**Global exception handlers** in main.py convert AppException subclasses to JSON responses with correct status codes.

## Logging

**JSON format to stdout** (Docker-friendly):
```json
{
  "timestamp": "2026-03-29T22:30:15.123Z",
  "level": "INFO",
  "logger": "src.auth.service",
  "message": "User authenticated successfully",
  "user_id": 123,
  "email": "user@example.com"
}
```

## Testing Architecture

**234 tests, 88% coverage:**
- Unit tests: Service logic with mocked repositories
- Integration tests: Route → DB → Response with real AsyncClient
- E2E tests: Full user workflows (register → search → cart → checkout → payment)

**Per-test isolation:**
- Fresh AsyncSession for each test
- Test database (SQLite with aiosqlite, separate from production)
- Fixture factories for test data

**Query counter:** Integration tests assert query count to prevent N+1 regressions

---

**Last Updated:** 2026-03-29 | **Version:** 1.0.0 | **Status:** All 10 phases complete
