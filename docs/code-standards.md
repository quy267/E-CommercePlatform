# Code Standards

## Language & Framework
- **Python 3.11+** with type hints required
- **FastAPI** for HTTP routing
- **async/await** everywhere — no blocking calls
- **Pydantic v2** for request/response schemas

## Project Structure

Domain-driven architecture. Each domain contains:
```
src/domains/{domain}/
├── router.py       # FastAPI router with endpoints
├── schemas.py      # Pydantic request/response models
├── models.py       # SQLAlchemy ORM models
├── service.py      # Business logic
├── repository.py   # Data access layer
├── dependencies.py # FastAPI dependency injection
└── tasks.py        # (Optional) Celery tasks
```

Shared infrastructure:
```
src/
├── core/           # config, exceptions, logging, security
├── infra/          # database, cache, celery, migrations
└── main.py         # FastAPI app entry point
```

## Naming Conventions
- **Files/modules:** `snake_case` (e.g., `user_service.py`, `order_router.py`)
- **Classes:** `PascalCase` (e.g., `UserService`, `CreateOrderSchema`)
- **Functions:** `snake_case` (e.g., `get_user_by_id()`, `process_payment()`)
- **Constants:** `UPPER_SNAKE_CASE` (e.g., `MAX_RETRY_COUNT = 3`)
- **Database tables:** `snake_case` (e.g., `users`, `order_items`)

## Database

### SQLAlchemy 2.0 Async
- Use `AsyncSession` for all DB operations
- `expire_on_commit=False` in session factory (prevents implicit I/O)
- Pool size = 20, max_overflow = 0, pre_ping = True, recycle = 3600s
- Driver: **asyncpg** (PostgreSQL only)

### No Lazy Loading
Always use `selectinload()` for relationships:
```python
from sqlalchemy.orm import selectinload
from sqlalchemy import select

stmt = select(User).options(selectinload(User.orders))
result = await session.execute(stmt)
users = result.scalars().all()
```

### Migrations (Alembic)
- Async engine: `sqlalchemy.ext.asyncio.AsyncEngine`
- Auto-generate migrations: `alembic revision --autogenerate -m "message"`
- Migrations run in Docker `migrate` service before web starts

## FastAPI & Dependency Injection

### Route Design
- Async route handlers only
- Use `Depends()` for all dependencies:
  ```python
  @router.get("/users/{user_id}")
  async def get_user(user_id: int, session: AsyncSession = Depends(get_session)):
      # get_session from src.infra.database
  ```
- Return Pydantic schemas, not ORM models
- Validate input with schemas

### Exception Handling
- Raise `AppException` subclasses (in `src.core.exceptions`)
- Global handlers convert to JSON responses
- Status codes: 404 (not found), 401 (unauthorized), 403 (forbidden), 400 (bad request), 409 (conflict)

### Error Responses
```python
{"detail": "User not found"}
```

## Schemas (Pydantic v2)

### Structure
```python
from pydantic import BaseModel, Field

class CreateUserSchema(BaseModel):
    email: str = Field(..., min_length=1)
    password: str = Field(..., min_length=8)

class UserSchema(BaseModel):
    id: int
    email: str

    model_config = ConfigDict(from_attributes=True)
```

- Request schemas: `Create{Entity}Schema`, `Update{Entity}Schema`
- Response schemas: `{Entity}Schema` (read-only)
- Always set `from_attributes=True` for ORM mapping

## Testing

### Framework
- **pytest + pytest-asyncio + httpx.AsyncClient**
- Test database: SQLite with aiosqlite
- Test fixtures in `tests/fixtures/`
- Coverage target: **90%+**

### Structure
```
tests/
├── conftest.py           # Fixtures (session, client, db)
├── fixtures/
│   ├── __init__.py
│   ├── auth_fixtures.py
│   └── user_fixtures.py
├── test_health.py
├── test_{domain}_integration.py
└── test_{domain}_unit.py
```

### TDD Approach
1. Write failing test
2. Implement feature
3. Test passes
4. Refactor if needed
5. No disabled tests

### Async Testing
```python
@pytest.mark.asyncio
async def test_create_user(client: AsyncClient, db_session: AsyncSession):
    response = await client.post("/users", json={"email": "user@test.com"})
    assert response.status_code == 201
```

## Task Queue (Celery)

### Configuration
- Broker & backend: Redis (same URL)
- Serializer: JSON (no pickle)
- Acks late: true (acknowledge after completion)
- Worker prefetch: 1 (serial processing)
- Max retries: 3, retry delay: 60s

### Task Definition
```python
# src/domains/{domain}/tasks.py
from src.infra.celery_app import celery_app

@celery_app.task(bind=True, max_retries=3)
def send_notification(self, user_id: int):
    try:
        # Sync SQLAlchemy at async boundary
        pass
    except Exception as exc:
        self.retry(exc=exc, countdown=60)
```

## Code Quality

### Linting & Formatting
- Ruff: `select = ["E", "F", "I", "N", "W"]`, ignore E501
- No print statements — use logging
- Target: Python 3.11+

### Logging
```python
from src.core.logging import get_logger
logger = get_logger(__name__)
logger.info("User created: %s", user_id)
```

### Error Handling
- Use try/catch for external calls (HTTP, DB, payments)
- Never swallow exceptions silently
- Log before re-raising

## Commit & Git

### Format
- Conventional commits: `feat:`, `fix:`, `refactor:`, `test:`, `docs:`
- Keep commits focused on one logical change
- No AI references in messages

### Pre-Commit
- Run ruff linting
- Run pytest (must pass)
- No confidential data (.env, keys, credentials)

---

**Last Updated:** 2026-03-29 | **Status:** Phase 1 Foundation
