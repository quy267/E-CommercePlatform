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

### core/ (~220 LOC)
```
src/core/
├── config.py         # Pydantic Settings: DB, Redis, Stripe, SMTP, JWT, CORS
│                     # (with fail-fast validators on STRIPE_SECRET_KEY, STRIPE_WEBHOOK_SECRET)
├── exceptions.py     # AppException hierarchy + global handlers
├── logging.py        # JSON logger setup + get_logger() with proper formatter
├── security.py       # Async bcrypt, PyJWT token management
└── rate_limit.py     # slowapi Limiter instance (configurable via RATE_LIMIT_ENABLED env)
```

**Exception hierarchy:**
- `NotFoundException` (404) — User not found, product missing
- `UnauthorizedException` (401) — Invalid token, expired token
- `ForbiddenException` (403) — Insufficient permissions, banned user
- `BadRequestException` (400) — Validation error, invalid input
- `ConflictException` (409) — Duplicate email, unique constraint violation

**Security functions:**
- `hash_password(password: str) -> str` — Async bcrypt (offloaded to thread via `asyncio.to_thread()`)
- `verify_password(plain: str, hashed: str) -> bool` — Async bcrypt verification
- `create_access_token(data: dict, expires_delta: timedelta) -> str` — PyJWT HS256 (1h default)
- `create_refresh_token(data: dict) -> str` — PyJWT HS256 (7d default)
- `decode_token(token: str) -> dict` — PyJWT validation + claim extraction + PyJWTError handling

### infra/ (~220 LOC)
```
src/infra/
├── database.py            # AsyncSession factory, Base ORM model, get_session()
│                          # expire_on_commit=False, selectinload() on relationships
├── cache.py               # Redis client, connection pooling, get_redis()
├── celery_app.py          # Celery config, task auto-discovery, JSON serializer
├── model_events.py        # SQLAlchemy before_flush hooks for auto-updated_at timestamp
├── middleware/
│   └── query_counter.py   # Pure ASGI middleware: counts SQL queries, logs count, adds X-Query-Count header
└── migrations/            # Alembic: 7 async migrations (users, products, cart, orders, payments, inventory, reviews)
```

**Database setup:**
- SQLAlchemy 2.0 async with asyncpg driver
- `expire_on_commit=False` → prevents implicit I/O after session close
- All relationships use `selectinload()` → no lazy loading
- Pool: 20 connections, max_overflow=0, pre_ping=True, recycle=3600s
- Migrations auto-run on Docker startup
- Before-flush event hooks auto-update `updated_at` on model mutations

**Cache (Redis):**
- Session token blacklist
- Product data TTL (5 min cache, 1 hour max staleness)
- Task queue broker/backend for Celery
- Rate limiting counters (slowapi backend)

**Celery config:**
- Broker: Redis (same URL as cache)
- Backend: Redis
- Serializer: JSON (no pickle for security)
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

**JWT Flow (PyJWT + Async Bcrypt):**
```
User submits email + password
        ↓
POST /auth/register OR POST /auth/login (rate-limited: 3/min for register, 5/min for login)
        ↓
Service hashes password (bcrypt via asyncio.to_thread() — non-blocking), stores in DB
        ↓
Service generates tokens (PyJWT library):
  - access_token (HS256, 1 hour expiry, type: "access")
  - refresh_token (HS256, 7 day expiry, type: "refresh")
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
  2. Verify signature (PyJWT HS256, raises PyJWTError on failure)
  3. Check expiry (exp claim validated by PyJWT)
  4. Decode claims (user_id, role, type)
  5. Query User from DB
  6. Return User object to route
        ↓
Route uses current_user to check permissions
```

**Rate Limiting (slowapi):**
- POST /auth/register: 3 requests per minute per IP
- POST /auth/login: 5 requests per minute per IP
- POST /auth/refresh: 10 requests per minute per IP
- Disabled in tests via `RATE_LIMIT_ENABLED=false`

**Security Headers (on all HTTP responses):**
```
X-Content-Type-Options: nosniff          # Prevent MIME sniffing attacks
X-Frame-Options: DENY                     # Prevent clickjacking
Referrer-Policy: strict-origin-when-cross-origin  # Control referrer leak
Strict-Transport-Security: max-age=31536000; includeSubDomains  # HSTS (production only)
```

**Roles:** admin, vendor, customer (enforced in route dependencies)

## Payment Flow (Stripe Checkout + Webhooks with Atomic Safety)

```
User clicks "Checkout"
        ↓
POST /payments/checkout {order_id: 123}
  - Current user ID injected (no IDOR)
  - Verify order ownership or admin role
        ↓
Service queries order from DB
Service reserves inventory: Inventory.available_stock -= qty, reserved_stock += qty
        ↓
Service creates Stripe Checkout session:
  stripe.checkout.Session.create(
    payment_method_types=['card'],
    line_items=[...],
    success_url='https://example.com/success',
    cancel_url='https://example.com/cancel',
    metadata={'order_id': 123}  # for webhook reconciliation
  )
        ↓
Stripe returns session_id
        ↓
Service saves Payment record (DB-first, atomic):
  Payment(order_id=123, stripe_session_id='...', status='pending', amount=XXX)
        ↓
Response: {checkout_url: 'https://checkout.stripe.com/...'}
        ↓
Client redirects to checkout_url
        ↓
User enters card → Stripe processes payment
        ↓
Stripe sends webhook:
  POST /payments/webhook
  {event_type: 'checkout.session.completed', amount_total: 12345, ...}
        ↓
Webhook handler (pure function, extracted to webhook_handlers.py):
  1. Verify signature (HMAC-SHA256 with Stripe secret)
  2. Parse event JSON
  3. Look up existing Payment by stripe_session_id
  4. Check idempotency key (ProcessedEventRepository prevents duplicates)
  5. Verify amount_total matches expected (stripe_amount_cents == order.total_cents)
  6. Create/update Payment record atomically
  7. Confirm inventory reservation: reserved_stock -= qty, (available_stock already decreased)
  8. Update Order.status = 'confirmed'
  9. Trigger Celery task: send_payment_received_email
  10. Mark event as processed (prevent double-charge on retry)
        ↓
GET /payments/{order_id}
  - Current user ownership check (is_admin or current_user.id == order.user_id)
  - Return payment status
        ↓
Async task sends email (non-blocking)
```

**Payment Safety Guarantees:**
- Stripe secret validation at app startup (fail-fast)
- Order ownership enforcement (no IDOR)
- Amount verification before marking payment complete
- Idempotent webhook processing (no double-charge on network retry)
- Atomic inventory confirmation (no overselling race condition)
- Cart locking during checkout (prevents concurrent double-order)

## Search Implementation (PostgreSQL ILIKE + Wildcard Escaping)

**Current approach:**
- Product.name and Product.description searched with ILIKE (case-insensitive)
- ILIKE wildcards (`%`, `_`) properly escaped to match literals
- No SQL injection risk: parameterized queries via SQLAlchemy ORM

**Query safety:**
```python
# Escape SQL LIKE metacharacters to match literal text
escaped = q.replace("%", r"\%").replace("_", r"\_")
term = f"%{escaped}%"
filters.append(
    or_(
        Product.name.ilike(term, escape="\\"),      # Backslash as escape char
        Product.description.ilike(term, escape="\\"),
    )
)
```

**Example:**
- User searches for "50%_off" → properly matches "50%_off" literal, not wildcard pattern
- Search terms with special chars are safe from injection

**Future optimization:**
- PostgreSQL FTS (tsvector + plainto_tsquery) for Phase 2 (better ranking, prefix matching)
- No Elasticsearch needed for <10k products (PostgreSQL sufficient)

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
