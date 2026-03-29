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

---

**Versions:**
| Version | Date | Status |
|---------|------|--------|
| 0.1.0 | 2026-03-29 | Foundation complete, Phase 1 |
| 0.2.0 | (TBD) | Auth domain, Phase 2 |
| 0.3.0 | (TBD) | Products domain, Phase 3 |
