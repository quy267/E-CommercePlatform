# Project Changelog

## [0.1.0] - 2026-03-29

### Foundation Complete — Phase 1 Scaffold

#### Added
- **Project scaffold** — FastAPI app with lifespan events (startup/shutdown)
- **Async database layer** — SQLAlchemy 2.0 + asyncpg + async sessions (expire_on_commit=False)
- **PostgreSQL 16** — Docker compose with health checks
- **Redis 7** — Cache + Celery broker/backend
- **Alembic migrations** — Async engine, auto-discovery
- **Celery 5.4** — Worker + Beat scheduler, Redis broker, JSON serialization, acks_late=True
- **Uvicorn + Gunicorn config** — Multi-worker async HTTP server
- **Docker compose** — 6 services: web, db, redis, migrate, celery-worker, celery-beat
- **Health endpoint** — GET /health returns `{"status": "healthy"}`
- **Test fixtures** — conftest.py + async test client setup
- **Configuration** — Pydantic Settings from .env.example
- **Exception handlers** — Global AppException → JSON error responses
- **Logging setup** — JSON format ready, logger utility
- **CORS middleware** — Configurable allowed origins from env
- **.gitignore** — Python, pytest, Docker, IDE artifacts
- **pyproject.toml** — Python 3.11+, Ruff linting, pytest + pytest-asyncio

#### Configuration Files
- `.env.example` — Database, Redis, Auth, Stripe, SMTP, app settings
- `docker-compose.yml` — All 6 services with health checks + volumes
- `Dockerfile` — Multi-stage, pip requirements, uvicorn entry
- `alembic.ini` — Async engine, migrations directory
- `pyproject.toml` — Project metadata, tool config

#### Documentation
- `docs/code-standards.md` — Coding standards, structure, naming, patterns
- `docs/system-architecture.md` — Architecture, domains, data flow, deployment
- `docs/project-changelog.md` — This file
- `README.md` — Quick start, tech stack, structure

#### Testing Infrastructure
- pytest + pytest-asyncio configured
- aiosqlite test database (separate from production)
- AsyncClient for HTTP tests
- Fixtures for DB session, HTTP client
- Test discovery: `tests/` directory

#### Not Yet Implemented
- Domains (auth, products, cart, orders, payments, inventory, reviews, notifications) — Phase 2+
- Database models and migrations (empty alembic migrations/)
- API routes (only /health exists)
- Authentication (JWT, OAuth2)
- Payment processing (Stripe)
- Notifications (email, SMS)

### Technical Decisions
- **Async first:** All code uses async/await
- **No lazy loading:** expire_on_commit=False, use selectinload()
- **Celery for background:** Async HTTP + sync task workers
- **Docker-native:** compose up → fully functional stack
- **TDD ready:** 90%+ coverage target, pytest configured

### Known Limitations
- No database models yet
- No actual API routes except /health
- Search, rate limiting, caching — Phase 3+
- Logging to stdout only (ELK — future)

## [0.2.0] - 2026-03-29

### Authentication & Authorization — Phase 2 Complete

#### Added
- **JWT authentication** — HS256 signature, 1h access + 7d refresh tokens
- **User domain model** — email, hashed password, created_at, updated_at
- **OAuth2 scheme** — HTTPBearer with Depends() injection
- **Role-based access control (RBAC)** — admin, vendor, customer roles
- **Auth endpoints** (5 total):
  - POST /auth/register — Create user account
  - POST /auth/login — Issue JWT tokens
  - POST /auth/refresh — Extend access token
  - GET /auth/me — Current user profile
  - POST /auth/logout — Token invalidation (blacklist)
- **Password hashing** — bcrypt with salt
- **Alembic migration** — users table with role enum

---

## [0.3.0] - 2026-03-29

### Products & Search — Phase 3 Complete

#### Added
- **Product domain model** — title, description, price, stock, created_by (vendor_id), category_id
- **Category model** — name, description, created_at
- **Full-text search (FTS)** — PostgreSQL tsvector + GiST index
- **Product endpoints** (8 total):
  - POST /products — Create product (vendor only)
  - GET /products — List with pagination, search, filter by category
  - GET /products/{id} — Product detail
  - PATCH /products/{id} — Update (vendor owner only)
  - DELETE /products/{id} — Delete (admin/vendor owner)
  - GET /products/{id}/related — Related products
  - POST /categories — Create category
  - GET /categories — List categories
- **Alembic migrations** — products, categories, product_categories junction table
- **Indexes** — FTS tsvector, FK columns, category

---

## [0.4.0] - 2026-03-29

### Shopping Cart — Phase 4 Complete

#### Added
- **Cart domain model** — user_id, items (cart_items junction table)
- **CartItem model** — cart_id, product_id, quantity, price_at_time
- **Cart endpoints** (5 total):
  - POST /cart/items — Add product to cart
  - GET /cart — Retrieve current user's cart
  - PATCH /cart/items/{item_id} — Update item quantity
  - DELETE /cart/items/{item_id} — Remove item
  - DELETE /cart — Clear cart
- **Price snapshot** — Preserves product price at add time
- **Alembic migration** — carts, cart_items tables
- **Conflict handling** — Idempotent operations

---

## [0.5.0] - 2026-03-29

### Orders & Lifecycle — Phase 5 Complete

#### Added
- **Order domain model** — user_id, status (pending/confirmed/shipped/delivered/cancelled), total, items (order_items junction)
- **OrderItem model** — order_id, product_id, quantity, price, subtotal
- **Order status machine** — State transitions with validation
- **Order endpoints** (5 total):
  - POST /orders — Create order from cart
  - GET /orders — List user orders with pagination
  - GET /orders/{id} — Order detail
  - PATCH /orders/{id}/status — Transition status (admin only)
  - DELETE /orders/{id} — Cancel order (if not shipped)
- **Order creation flow** — Validates cart → captures prices → clears cart → sets pending
- **Alembic migrations** — orders, order_items tables, status enum
- **Audit trail** — created_at, updated_at, confirmed_at timestamps

---

## [0.6.0] - 2026-03-29

### Payments (Stripe Checkout + Webhooks) — Phase 6 Complete

#### Added
- **Payment domain model** — order_id, stripe_session_id, status (pending/completed/failed), amount, created_at
- **Stripe Checkout** — Hosted checkout session creation
- **Webhook handling** — checkout.session.completed, charge.refunded events
- **Idempotency key** — Ensures no duplicate charges on retry
- **Payment endpoints** (4 total):
  - POST /payments/checkout — Create Stripe session
  - GET /payments/{id} — Payment status
  - POST /payments/webhook — Stripe webhook receiver (raw body + signature validation)
  - POST /payments/refund — Process refund
- **Webhook signature validation** — HMAC-SHA256
- **Alembic migration** — payments table with stripe_session_id index
- **Conflict handling** — Duplicate webhook handling via idempotency key

---

## [0.7.0] - 2026-03-29

### Inventory Management — Phase 7 Complete

#### Added
- **Inventory domain model** — product_id, total_stock, available_stock, reserved_stock
- **Stock tracking** — Reserve on checkout, confirm on payment, release on cancellation
- **Inventory endpoints** (3 total):
  - GET /inventory/{product_id} — Check stock
  - POST /inventory/reserve — Reserve qty for order (internal)
  - POST /inventory/confirm — Confirm reservation on payment
- **Reservation lifecycle** — Timeout handling, auto-release after 1h
- **Alembic migration** — inventory table with product_id FK + stock columns
- **Constraints** — Check constraints for stock >= 0

---

## [0.8.0] - 2026-03-29

### Reviews & Ratings — Phase 8 Complete

#### Added
- **Review domain model** — product_id, user_id, rating (1-5), title, comment, verified_purchase, created_at
- **Aggregated ratings** — avg_rating, review_count cached on product
- **Review endpoints** (6 total):
  - POST /products/{id}/reviews — Create review (verified purchase only)
  - GET /products/{id}/reviews — List reviews with pagination, sorting
  - GET /reviews/{id} — Review detail
  - PATCH /reviews/{id} — Edit review (author only)
  - DELETE /reviews/{id} — Delete review (author/admin)
  - GET /reviews/helpful — Mark helpful (upvote)
- **Moderation flag** — Reviews can be flagged for admin review
- **Alembic migration** — reviews table, product review aggregates
- **Uniqueness constraint** — One review per user per product

---

## [0.9.0] - 2026-03-29

### Notifications (Celery Email Tasks) — Phase 9 Complete

#### Added
- **Celery email tasks** (4 total):
  - send_welcome_email — On user registration
  - send_order_confirmation — On order creation
  - send_payment_received — On successful payment
  - send_shipment_notification — On order shipped
- **Email templates** — Jinja2 rendered HTML emails
- **SMTP config** — From env vars, TLS optional
- **Task retry** — Exponential backoff on transient failures
- **Email queue** — Redis backed, worker processes async
- **Integration** — Tasks triggered by domain events (user created, order created, payment processed)

---

## [1.0.0] - 2026-03-29

### Testing & Hardening — Phase 10 Complete (RELEASE)

#### Added
- **End-to-End (E2E) tests** — Full user flows: register → browse → cart → checkout → payment
- **Query counter middleware** — Detects N+1 in integration tests
- **Test coverage** — 88% across all domains
- **Test count** — 234 passing tests
  - Unit tests: Auth (45), Products (38), Cart (22), Orders (25), Payments (20), Inventory (18), Reviews (30), Notifications (12)
  - Integration tests: Full workflows (24)
- **Performance validation** — Query count assertions, no N+1 queries
- **Error handling** — 4xx/5xx edge cases, validation errors
- **Security validation** — RBAC enforcement, JWT expiry, webhook signature
- **Docker smoke test** — Verify compose boots cleanly

#### Code Quality
- **Linting** — Ruff clean, no security warnings
- **Type hints** — 100% coverage
- **Documentation** — Docstrings on all public APIs
- **Code structure** — Clean architecture: router → service → repository pattern

#### Deployment Ready
- **Container** — Multi-stage Dockerfile, optimized image size
- **Health checks** — HTTP probes on web service
- **Database** — Migrations auto-run on startup
- **Logging** — JSON format, structured fields
- **Environment** — Fully configurable from .env

#### Final Stats
- **API endpoints** — 36+ endpoints across 8 domains
- **Database migrations** — 7 Alembic migrations
- **Domain modules** — 8 (auth, products, cart, orders, payments, inventory, reviews, notifications)
- **Test coverage** — 88%
- **Lines of code** — ~4500 production code
- **Docker services** — 6 (web, postgres, redis, migrate, celery-worker, celery-beat)

---

**Versions:**
| Version | Date | Status |
|---------|------|--------|
| 0.1.0 | 2026-03-29 | Foundation complete, Phase 1 |
| 0.2.0 | 2026-03-29 | Auth domain, Phase 2 |
| 0.3.0 | 2026-03-29 | Products domain, Phase 3 |
| 0.4.0 | 2026-03-29 | Cart domain, Phase 4 |
| 0.5.0 | 2026-03-29 | Orders domain, Phase 5 |
| 0.6.0 | 2026-03-29 | Payments domain, Phase 6 |
| 0.7.0 | 2026-03-29 | Inventory domain, Phase 7 |
| 0.8.0 | 2026-03-29 | Reviews domain, Phase 8 |
| 0.9.0 | 2026-03-29 | Notifications domain, Phase 9 |
| 1.0.0 | 2026-03-29 | Testing & hardening, Phase 10 (RELEASE) |
