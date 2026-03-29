# Deployment Guide

Complete setup instructions for local development and Docker deployment.

## Prerequisites

### Local Development
- Python 3.11+
- pip (Python package manager)
- Git

### Docker Deployment
- Docker 20.10+
- Docker Compose 2.0+
- 4GB RAM (minimum)
- 10GB disk space

### Optional (for Stripe/Email)
- Stripe API keys (test or live)
- SMTP server credentials (Gmail, SendGrid, etc.)

## Quick Start (Docker)

**Fastest way to run the entire stack:**

```bash
# Clone and navigate
git clone <repo>
cd E-CommercePlatform

# Copy environment template
cp .env.example .env

# Start all services
docker-compose up -d

# Verify health
curl http://localhost:8000/health
# Expected: {"status": "healthy"}
```

**Services available:**
- Web API: http://localhost:8000
- PostgreSQL: localhost:5432 (postgres:postgres)
- Redis: localhost:6379
- Celery Worker: Background processing
- Celery Beat: Scheduled tasks

## Local Development Setup

**For development with live code changes:**

### 1. Clone Repository
```bash
git clone <repo>
cd E-CommercePlatform
```

### 2. Create Virtual Environment
```bash
python -m venv .venv

# Activate (Linux/macOS)
source .venv/bin/activate

# Activate (Windows)
.venv\Scripts\activate
```

### 3. Install Dependencies
```bash
pip install -r requirements.txt
```

### 4. Configure Environment
```bash
cp .env.example .env

# Edit .env with your settings
nano .env
```

### 5. Start Local Services (Docker)
```bash
# Start only database, redis, workers (no web server)
docker-compose up -d db redis celery-worker celery-beat

# Wait for services to be healthy (30 seconds)
docker-compose ps
```

### 6. Run Migrations
```bash
# Apply database migrations
alembic upgrade head

# Verify tables created
docker exec e-commerceplatform-db-1 psql -U postgres -d ecommerce -c "\dt"
```

### 7. Start Dev Server
```bash
# Terminal 1: Run FastAPI dev server (auto-reload)
uvicorn src.main:app --reload --host 0.0.0.0 --port 8000
```

### 8. Run Tests (Terminal 2)
```bash
# Install test dependencies if needed
pip install pytest pytest-asyncio httpx

# Run all tests
pytest

# With coverage report
pytest --cov=src --cov-report=html
```

**Browser:** http://localhost:8000/docs (Swagger UI)

## Docker Deployment

### 1. Environment Configuration

Create `.env` file in project root:

```bash
# Database
DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/ecommerce

# Redis
REDIS_URL=redis://redis:6379/0

# JWT
JWT_SECRET_KEY=your-secret-key-change-in-production
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=60
JWT_REFRESH_EXPIRE_DAYS=7

# Stripe (get from https://dashboard.stripe.com/apikeys)
STRIPE_SECRET_KEY=sk_test_your_key
STRIPE_PUBLISHABLE_KEY=pk_test_your_key
STRIPE_WEBHOOK_SECRET=whsec_test_your_key

# Email (SMTP)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-app-password
SMTP_FROM_EMAIL=noreply@example.com
SMTP_FROM_NAME=E-Commerce Platform

# CORS
CORS_ORIGINS=http://localhost:3000,http://localhost:8000,https://example.com

# App
APP_ENV=production
LOG_LEVEL=info
```

### 2. Build Custom Image (Optional)

```bash
# Build image with your tag
docker build -t my-ecommerce:1.0.0 .

# Update docker-compose.yml to use custom image
# image: my-ecommerce:1.0.0
```

### 3. Start Services

```bash
# Start all services in background
docker-compose up -d

# Check service status
docker-compose ps

# View logs
docker-compose logs -f web          # FastAPI logs
docker-compose logs -f db           # PostgreSQL logs
docker-compose logs -f celery-worker # Celery worker logs
```

### 4. Run Migrations

```bash
# Migrations run automatically in 'migrate' service
# Verify via logs:
docker-compose logs migrate

# If manual run needed:
docker-compose exec web alembic upgrade head
```

### 5. Verify Installation

```bash
# Health check
curl http://localhost:8000/health
# Expected: {"status": "healthy"}

# Create test user
curl -X POST http://localhost:8000/auth/register \
  -H "Content-Type: application/json" \
  -d '{
    "email": "test@example.com",
    "password": "TestPassword123"
  }'

# Expected: 201 Created with user data
```

## Environment Variables Reference

| Variable | Description | Default | Example |
|----------|-------------|---------|---------|
| **DATABASE_URL** | PostgreSQL async connection | — | `postgresql+asyncpg://user:pass@host:5432/db` |
| **REDIS_URL** | Redis cache & broker | — | `redis://localhost:6379/0` |
| **JWT_SECRET_KEY** | Token signing key | — | `your-secret-key-min-32-chars` |
| **JWT_ALGORITHM** | JWT algorithm | HS256 | HS256 |
| **JWT_EXPIRE_MINUTES** | Access token lifetime | 60 | 60 |
| **JWT_REFRESH_EXPIRE_DAYS** | Refresh token lifetime | 7 | 7 |
| **STRIPE_SECRET_KEY** | Stripe secret key | — | `sk_test_...` |
| **STRIPE_PUBLISHABLE_KEY** | Stripe public key | — | `pk_test_...` |
| **STRIPE_WEBHOOK_SECRET** | Webhook verification | — | `whsec_...` |
| **SMTP_HOST** | Email server hostname | — | `smtp.gmail.com` |
| **SMTP_PORT** | Email server port | 587 | 587 |
| **SMTP_USER** | Email account username | — | `user@gmail.com` |
| **SMTP_PASSWORD** | Email account password | — | `app-specific-password` |
| **SMTP_FROM_EMAIL** | Sender email address | — | `noreply@example.com` |
| **SMTP_FROM_NAME** | Sender display name | — | `E-Commerce Platform` |
| **CORS_ORIGINS** | Allowed origins (comma-separated) | `["*"]` | `http://localhost:3000,https://example.com` |
| **APP_ENV** | Environment (dev/staging/prod) | production | production |
| **LOG_LEVEL** | Logging level | info | debug, info, warning, error |

**For Stripe test keys:** https://dashboard.stripe.com/test/apikeys

**For Gmail app password:**
1. Enable 2-factor authentication
2. Create app-specific password
3. Use in SMTP_PASSWORD

## Health Checks

Verify all services are running:

```bash
# Web service (FastAPI)
curl http://localhost:8000/health
# Expected: {"status": "healthy"}

# PostgreSQL
docker-compose exec db pg_isready -U postgres
# Expected: accepting connections

# Redis
docker-compose exec redis redis-cli ping
# Expected: PONG

# Celery worker (check logs)
docker-compose logs celery-worker
# Expected: ...ready to accept tasks
```

## Logs

View service logs:

```bash
# All services
docker-compose logs -f

# Specific service
docker-compose logs -f web

# Last 100 lines
docker-compose logs --tail=100 web

# Follow mode (realtime)
docker-compose logs -f web
```

## Database Access

### Via Docker
```bash
# Connect to PostgreSQL
docker-compose exec db psql -U postgres -d ecommerce

# Common queries
\dt                    # List tables
\d users              # Show users table structure
SELECT COUNT(*) FROM users;  # Row count

# Exit
\q
```

### Via psql (local install)
```bash
psql -h localhost -U postgres -d ecommerce
# Password: postgres (default)
```

### Via pgAdmin (optional)
```bash
# Add to docker-compose.yml
pgadmin:
  image: dpage/pgadmin4
  environment:
    PGADMIN_DEFAULT_EMAIL: admin@example.com
    PGADMIN_DEFAULT_PASSWORD: admin
  ports:
    - "5050:80"
  depends_on:
    - db

# Access at http://localhost:5050
```

## Running Tests

### All Tests
```bash
pytest
```

### With Coverage
```bash
pytest --cov=src --cov-report=html
# Open htmlcov/index.html in browser
```

### Specific Domain
```bash
pytest tests/test_auth_*.py -v
pytest tests/test_products_*.py -v
```

### Watch Mode
```bash
pip install pytest-watch
ptw
```

## Stopping Services

```bash
# Stop all services (keep data)
docker-compose stop

# Stop and remove containers (keep volumes)
docker-compose down

# Stop and remove everything (data lost!)
docker-compose down -v
```

## Troubleshooting

### Services won't start
```bash
# Check Docker daemon
docker ps

# Check logs
docker-compose logs

# Restart from clean state
docker-compose down -v
docker-compose up -d
```

### Database connection error
```bash
# Wait for DB to be healthy
docker-compose exec db pg_isready

# Check connection string in .env
DATABASE_URL=postgresql+asyncpg://postgres:postgres@db:5432/ecommerce
```

### Migrations failed
```bash
# Check migrate service logs
docker-compose logs migrate

# Run manually
docker-compose exec web alembic upgrade head
```

### Redis connection error
```bash
# Verify Redis is running
docker-compose ps redis

# Check connection
docker-compose exec redis redis-cli ping
```

### Celery tasks not processing
```bash
# Check worker logs
docker-compose logs celery-worker

# Restart worker
docker-compose restart celery-worker

# Check Redis queue
docker-compose exec redis redis-cli LLEN celery
```

## Production Deployment Checklist

- [ ] Set `APP_ENV=production` in `.env`
- [ ] Set strong `JWT_SECRET_KEY` (min 32 characters)
- [ ] Configure `CORS_ORIGINS` (no wildcard `*`)
- [ ] Set up `STRIPE_SECRET_KEY` (live or test)
- [ ] Configure SMTP for email notifications
- [ ] Set `LOG_LEVEL=warning` (reduce noise)
- [ ] Enable HTTPS (reverse proxy: nginx, traefik)
- [ ] Set up PostgreSQL backup strategy
- [ ] Set up Redis persistence
- [ ] Configure Docker resource limits (CPU, memory)
- [ ] Set up health check monitoring
- [ ] Enable structured logging (JSON to ELK or CloudWatch)
- [ ] Run security scan (OWASP)
- [ ] Load test (k6, Artillery)

## Performance Tuning

### PostgreSQL
```sql
-- Increase shared buffers (restart required)
ALTER SYSTEM SET shared_buffers = '2GB';

-- Increase work_mem for complex queries
ALTER SYSTEM SET work_mem = '256MB';

-- Enable query optimization
ALTER SYSTEM SET random_page_cost = 1.1;
```

### Redis
```bash
# Increase maxmemory and set eviction policy
redis-cli CONFIG SET maxmemory 2gb
redis-cli CONFIG SET maxmemory-policy allkeys-lru
```

### Application
```python
# Increase connection pool (src/infra/database.py)
create_async_engine(
    DATABASE_URL,
    pool_size=50,        # Increase from 20
    max_overflow=10,     # Allow overflow
    ...
)
```

---

**Last Updated:** 2026-03-29 | **Version:** 1.0.0
