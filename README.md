# E-Commerce Platform API

Production-ready REST API for a scalable e-commerce platform. Built with Python, FastAPI, and PostgreSQL.

## Tech Stack

| Component | Technology |
|-----------|------------|
| **Language** | Python 3.11+ |
| **Framework** | FastAPI + Uvicorn |
| **Database** | PostgreSQL 16 + SQLAlchemy 2.0 async |
| **Async Driver** | asyncpg |
| **Cache** | Redis 7 |
| **Task Queue** | Celery 5.4 + Beat |
| **Migrations** | Alembic |
| **Auth** | JWT + OAuth2 |
| **Payments** | Stripe Checkout |
| **Testing** | pytest + pytest-asyncio |
| **Container** | Docker + Docker Compose |

## Quick Start

### Prerequisites
- Docker & Docker Compose
- Python 3.11+ (for local dev)

### Run with Docker
```bash
# Clone and setup
git clone <repo>
cd E-CommercePlatform
cp .env.example .env

# Start all services
docker-compose up -d

# Verify
curl http://localhost:8000/health
# {"status": "healthy"}
```

Services run on:
- **Web API:** http://localhost:8000
- **PostgreSQL:** localhost:5432 (postgres:postgres)
- **Redis:** localhost:6379
- **Celery Worker:** runs in background

### Local Development

```bash
# Setup virtual environment
python -m venv .venv
source .venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Copy environment
cp .env.example .env

# Run tests
pytest --cov=src --cov-report=html

# Start local services (Docker)
docker-compose up -d db redis celery-worker celery-beat

# Run dev server
uvicorn src.main:app --reload
```

## Project Structure

```
E-CommercePlatform/
├── src/
│   ├── core/                # Shared: config, exceptions, logging, security
│   ├── infra/               # Shared: database, cache, celery, migrations
│   ├── domains/             # Business domains (auth, products, orders, etc.)
│   └── main.py              # FastAPI app entry point
├── tests/                   # pytest + fixtures
├── alembic/                 # Database migrations
├── docker-compose.yml       # 6 services: web, db, redis, migrate, workers
├── Dockerfile               # Multi-stage build
├── docs/                    # Project documentation
├── requirements.txt         # Python dependencies
└── pyproject.toml          # Project config, tool settings
```

## Documentation

- **[Code Standards](./docs/code-standards.md)** — Naming, structure, patterns
- **[System Architecture](./docs/system-architecture.md)** — Design, domains, data flow
- **[Project Changelog](./docs/project-changelog.md)** — Release notes

## Domains (Development Phases)

| Phase | Domain | Status |
|-------|--------|--------|
| 2 | Auth (JWT, OAuth2) | Planned |
| 3 | Products (Catalog, Search) | Planned |
| 4 | Cart | Planned |
| 5 | Orders | Planned |
| 6 | Payments (Stripe) | Planned |
| 7 | Inventory | Planned |
| 8 | Reviews | Planned |
| 9 | Notifications (Email, SMS) | Planned |

## Key Features

- ✅ **Async-first:** FastAPI + SQLAlchemy asyncio
- ✅ **No N+1 queries:** selectinload() enforced
- ✅ **Docker-native:** Compose up → full stack ready
- ✅ **Automatic migrations:** Alembic on startup
- ✅ **Background tasks:** Celery + Redis queue
- ✅ **Test-driven:** 90%+ coverage target
- ✅ **Type-safe:** Pydantic v2 + type hints

## Testing

```bash
# Run all tests
pytest

# With coverage
pytest --cov=src --cov-report=html

# Specific test
pytest tests/test_health.py -v

# Watch mode (requires pytest-watch)
ptw
```

## API Endpoints

Currently available:
- `GET /health` — Health check status

More endpoints added in Phases 2+.

## Environment Variables

See [.env.example](./.env.example) for all settings:
- Database URL (PostgreSQL)
- Redis URL
- JWT secret key
- Stripe API keys
- SMTP configuration
- CORS origins

## Contributing

1. Read [Code Standards](./docs/code-standards.md)
2. Follow TDD: write test → implement → refactor
3. Run `pytest --cov=src` before commit
4. Use conventional commits: `feat:`, `fix:`, `test:`, `docs:`

## Status

**Phase 1: Foundation** ✓ Complete (2026-03-29)

---

**Version:** 0.1.0 | **Python:** 3.11+ | **License:** MIT
