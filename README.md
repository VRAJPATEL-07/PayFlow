# PayFlow

PayFlow is a small simulated digital wallet built to demonstrate application
engineering. It supports INR-only demo wallets, simulated top-ups, transfers,
rule-based fraud decisions, transaction history, and audit records.

**Dummy-money disclaimer:** PayFlow does not connect to banks, UPI, payment
gateways, or real financial accounts. All balances and transactions are
fictional.

## Application architecture

```text
React + TypeScript browser app
        |                     |
        v                     v
Auth & Wallet API        Transaction API -----> Fraud API
        |                     |
        +----------+----------+
                   v
              PostgreSQL
```

- **Auth & Wallet** (`services/auth-wallet/`, port 8000): registration, scrypt
  password hashes, JWT login, user profile, wallet creation and simulated
  idempotent top-ups.
- **Transaction** (`services/transaction/`, port 8001): authenticated
  wallet-to-wallet transfers, idempotency, row-locked wallet updates,
  transaction history, audit records, and double-entry ledger writes.
- **Fraud** (`services/fraud/`, port 8002): stateless configurable rules that
  allow, review, or block transfer requests. The transaction API fails closed
  if this service is unavailable.
- **Frontend** (`frontend/`): responsive React + TypeScript wallet dashboard.
- **Database** (`database/`): PostgreSQL schemas `auth_wallet` and
  `transactions`, managed by Alembic. Services do not create tables at startup.
- **Shared package** (`services/shared/`): SQLAlchemy mappings, token/password
  utilities, and correlation-ID middleware used by the backend services.

Most service tests use isolated in-memory SQLite databases. The Transaction
service also has PostgreSQL-backed integration and concurrency tests, enabled
by `PAYFLOW_TEST_DATABASE_URL`. Those tests create isolated schemas and remove
them afterward; configure this variable only with a dedicated disposable test
database, never an application or development database.

## Terraform infrastructure

The repository has two separate Terraform roots and remote state keys:

- `infra/terraform/` defines the runtime foundation: a VPC with public and
  private subnets, internet and shared NAT gateways, an HTTP Application Load
  Balancer, private EC2 Auto Scaling instances, private encrypted PostgreSQL
  RDS, IAM instance permissions, Secrets Manager integration, and CloudWatch
  logging and alarms.
- `infra/terraform/ecr/` defines the persistent ECR repositories for the
  frontend, Auth & Wallet, Transaction, Fraud, and database migrations.

The configured S3 backend keys are `payflow/dev/terraform.tfstate` for the
runtime root and `payflow/dev/ecr.tfstate` for the ECR root. These describe the
Terraform configuration; they do not establish whether any AWS resources or
state currently exist.

The runtime design is EC2/ALB-based. The ALB currently uses HTTP for this
learning/demo environment. HTTPS is required before carrying real sensitive
traffic. EKS/Kubernetes is the planned next infrastructure milestone and is
not implemented in Terraform yet.

## Technology stack

- Python 3.13.7, FastAPI, Pydantic Settings, SQLAlchemy 2.x, Alembic
- PostgreSQL with Psycopg 3
- pytest, pytest-cov, Ruff
- React, TypeScript, Vite

## Local prerequisites

- Python **3.13.7**
- Node.js 20 or newer with npm
- A running PostgreSQL server and a database/user configured in `DATABASE_URL`

Create a local database using your PostgreSQL administration tools. For
example, a database named `payflow` should be owned by the account in the
connection URL. No Docker or external payment credentials are needed.

The included Docker Compose PostgreSQL service is also available for local
development. It publishes PostgreSQL on `127.0.0.1:25432` (rather than the
default `5432`). When using that service with commands run from the host, set
`DATABASE_URL` in `.env` to
`postgresql+psycopg://payflow:payflow-local-dev-only@127.0.0.1:25432/payflow`.
The Compose services use their internal PostgreSQL address and do not depend on
this host-side URL.

## Environment setup and migrations

From the repository root in PowerShell:

```powershell
Copy-Item .env.example .env
python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Put the generated value in `JWT_SECRET_KEY` in `.env`, and set
`DATABASE_URL` to your local PostgreSQL connection. The checked-in example
contains placeholders only. The same JWT secret must be used by Auth & Wallet
and Transaction.

Create one Python environment and install each service's dependencies. Run
each install from that service's directory because its requirements file
references the local shared package:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
Set-Location services\auth-wallet
python -m pip install -r requirements.txt
Set-Location ..\fraud
python -m pip install -r requirements.txt
Set-Location ..\transaction
python -m pip install -r requirements.txt
Set-Location ..\..
```

Apply the initial database migration from the repository root:

```powershell
python -m alembic -c database\alembic.ini upgrade head
```

## Run the backend services

Start each command in its own terminal after activating `.venv` from the
repository root. Each service loads the root `.env` file.

```powershell
Set-Location services\auth-wallet
uvicorn app.main:app --reload --port 8000
```

```powershell
Set-Location services\transaction
uvicorn app.main:app --reload --port 8001
```

```powershell
Set-Location services\fraud
uvicorn app.main:app --reload --port 8002
```

FastAPI's interactive API documentation is available at
`http://localhost:8000/docs`, `http://localhost:8001/docs`, and
`http://localhost:8002/docs`.

## Run the frontend

In another terminal:

```powershell
Set-Location frontend
Copy-Item .env.example .env
npm install
npm run dev
```

Open the Vite URL (normally `http://localhost:5173`). The frontend API
addresses can be changed with `VITE_AUTH_API_URL` and
`VITE_TRANSACTION_API_URL` in `frontend/.env`. Run the frontend tests with
`npm test` and create a production build with `npm run build`.

## API summary

All JSON APIs use `/api/v1` except health checks and the internal Fraud
endpoint.

| Service | Method | Endpoint | Purpose |
| --- | --- | --- | --- |
| Auth & Wallet | `POST` | `/api/v1/auth/register` | Register a user and create an INR wallet |
| Auth & Wallet | `POST` | `/api/v1/auth/login` | Receive a short-lived JWT access token |
| Auth & Wallet | `GET` | `/api/v1/users/me` | Get the authenticated user's profile |
| Auth & Wallet | `GET` | `/api/v1/wallet` | Get the authenticated user's wallet |
| Auth & Wallet | `POST` | `/api/v1/wallet/topups` | Add simulated funds; requires `Idempotency-Key` |
| Transaction | `POST` | `/api/v1/transfers` | Transfer funds; requires JWT and `Idempotency-Key` |
| Transaction | `GET` | `/api/v1/transactions` | List the user's paginated wallet activity |
| Transaction | `GET` | `/api/v1/transactions/{transaction_id}` | Get an involved transaction |
| Fraud | `POST` | `/internal/v1/fraud/evaluate` | Evaluate a transfer using configured rules |
| All services | `GET` | `/healthz` | Liveness check |
| Auth & Wallet / Transaction | `GET` | `/readyz` | Check PostgreSQL connectivity |
| Fraud | `GET` | `/readyz` | Check service readiness |

Transfers use database wallet locks and commit the sender debit, receiver
credit, ledger entries, and audit record together. Fraud `review` records a
pending transaction without moving money; `block` records and rejects it.
Transaction history can be filtered with `status`, `start_date`, and
`end_date`; pagination uses `page` and `page_size`.

## Tests, coverage, and lint

Run each service's test suite from that service directory:

```powershell
Set-Location services\auth-wallet
python -m pytest -q -p no:cacheprovider --cov=app --cov-report=term-missing --cov-fail-under=80
Set-Location ..\fraud
python -m pytest -q -p no:cacheprovider --cov=app --cov-report=term-missing --cov-fail-under=80
Set-Location ..\transaction
python -m pytest -q -p no:cacheprovider --cov=app --cov-report=term-missing --cov-fail-under=80
```

Run Ruff from the repository root:

```powershell
python -m ruff check services database
```

Run `npm test` and `npm run build` from `frontend/` for the frontend test suite
and production build. The regular service tests do not require an AWS account
or PostgreSQL. The PostgreSQL-backed Transaction integration tests require a
dedicated PostgreSQL test database configured through
`PAYFLOW_TEST_DATABASE_URL`.