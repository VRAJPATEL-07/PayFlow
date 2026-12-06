@'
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

The test suites use isolated in-memory SQLite databases to avoid requiring a
local PostgreSQL server during tests. PostgreSQL remains the application
database, and wallet row locks and migrations must be exercised against
PostgreSQL for production deployment.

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
`VITE_TRANSACTION_API_URL` in `frontend/.env`.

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

Build the frontend with `npm run build` from `frontend/`. Tests do not require
an AWS account or a real PostgreSQL server.

## Infrastructure as Code — Terraform & AWS

### Terraform Setup

PayFlow infrastructure is managed using Terraform.

- **Terraform version:** 1.15.8
- **AWS provider:** 6.74.0
- **AWS Region:** `ap-south-1` (Mumbai)
- **Environment:** `dev`
- **State backend:** Amazon S3
- **State locking:** Native S3 lockfile (`use_lockfile = true`)

#### Remote State Configuration

Terraform state is stored remotely in:

- **S3 bucket:** `payflow-terraform-state-156676312659`
- **State key:** `payflow/dev/terraform.tfstate`
- **Encryption:** AES-256 (SSE-S3)
- **Versioning:** Enabled
- **Public access:** Blocked

The remote backend allows Terraform state to be maintained outside the local development machine.

### AWS Network Architecture

The PayFlow development environment uses a custom VPC distributed across two Availability Zones.

| Component | Configuration |
|---|---|
| VPC CIDR | `10.0.0.0/16` |
| Availability Zones | `ap-south-1a`, `ap-south-1b` |
| Public subnets | 2 |
| Private subnets | 2 |
| Internet Gateway | 1 |
| Public route table | 1 |
| Private route tables | 2 |

#### VPC Resource Details

- **VPC ID:** `vpc-03c0967bfe32ba5b4`
- **Internet Gateway ID:** `igw-0803cb799cd14257e`

#### Subnet Allocation

| Subnet | Availability Zone | CIDR | Type |
|---|---|---|---|
| Public 1 | ap-south-1a | `10.0.1.0/24` | Public |
| Public 2 | ap-south-1b | `10.0.2.0/24` | Public |
| Private 1 | ap-south-1a | `10.0.11.0/24` | Private |
| Private 2 | ap-south-1b | `10.0.12.0/24` | Private |

#### Routing Configuration

- Both public subnets are associated with the public route table.
- The public route table has a default route (`0.0.0.0/0`) pointing to the Internet Gateway.
- Each private subnet has its own route table.
- Both private route tables have a default route (`0.0.0.0/0`) to the shared NAT Gateway.

#### Private Subnet Egress

One shared NAT Gateway is deployed in public subnet 1 (`ap-south-1a`), with an
Elastic IP. Both private route tables send internet-bound traffic
(`0.0.0.0/0`) through it. This provides outbound internet access for private
resources without allowing internet-initiated connections to them.

This lower-cost design is not highly available: both private subnets depend on
the NAT Gateway in `ap-south-1a`, and traffic from `ap-south-1b` crosses AZs.

AWS charges for each NAT Gateway hour and each GB processed, with possible
additional data-transfer and public IPv4 charges. AWS's pricing example for
this region shows $0.045 per hour per gateway and $0.045 per GB processed.
That is about $32.85 per 730-hour month before usage charges. One NAT Gateway
was selected to control learning costs; one per AZ would approximately double
the fixed hourly gateway charge while improving AZ-level egress availability. See
[AWS VPC pricing](https://aws.amazon.com/vpc/pricing/) and
[NAT Gateway pricing](https://docs.aws.amazon.com/vpc/latest/userguide/nat-gateway-pricing.html).

### Terraform Validation and Deployment

The initial VPC deployment was completed successfully.

- Terraform formatting: Passed
- Terraform validation: Passed
- Terraform plan: 13 resources to add
- Terraform apply: 13 resources added, 0 changed, 0 destroyed
- AWS CLI verification: VPC, subnets, route tables and associations verified
- Remote Terraform state: Verified in S3
- NAT milestone plan: 4 resources to add, 0 changed, 0 destroyed
- NAT milestone apply: 4 resources added, 0 changed, 0 destroyed
- NAT Gateway and both private default routes: Verified with AWS CLI

### Current Infrastructure Status

| Component | Status |
|---|---|
| Terraform S3 backend | Configured |
| VPC | Deployed |
| Internet Gateway | Deployed |
| Public subnets | Deployed |
| Private subnets | Deployed |
| Route tables and associations | Deployed |
| NAT Gateway and Elastic IP | Deployed |
| Private subnet internet egress | Deployed; both private routes active |
| Application load balancer, compute, database, and monitoring | Terraform configured; not deployed |

### Phase 5 Application Infrastructure

The Phase 5 Terraform configuration adds the application stack while preserving
the deployed VPC, subnets, and shared NAT Gateway:

- An internet-facing HTTP Application Load Balancer routes frontend requests
  to the frontend container and `/api/v1/auth*`, `/api/v1/users*`, and
  `/api/v1/wallet*` to Auth & Wallet. `/api/v1/transfers*` and
  `/api/v1/transactions*` go to Transaction.
- A private EC2 Auto Scaling group runs two `t3.small` instances by default
  across both private subnets and can scale to four. Instances use encrypted
  EBS, IMDSv2, Systems Manager access, and no public IP or SSH ingress.
- PostgreSQL 16.16 runs in a private, single-AZ `db.t4g.micro` RDS instance
  with encrypted 20 GiB gp3 storage, a one-day backup window, deletion
  protection, and an RDS-managed master password.
- The bootstrap creates a separate `payflow_app` database role with
  application table permissions. Application containers receive only that
  role's credentials; the RDS master credential is reserved for migrations.
- ECR tags are resolved to image digests in the launch template. A newly
  published image therefore requires a refreshed Terraform plan and apply to
  roll out; instances do not silently follow a mutable tag.
- CloudWatch retains application and bootstrap logs for seven days and has
  unhealthy-target alarms for all three ALB target groups.

The latest Terraform plan for this configuration reported **39 resources to
add, 0 to change, and 0 to destroy**. The VPC/NAT resources were preserved.
This plan has not been applied; the Phase 5 resources are **not deployed**.
The existing ECR frontend image must also be rebuilt and published by CI with
the same-origin API configuration before deployment. Do not deploy the older
frontend image, which contains localhost API URLs.

#### Application secret setup

After an approved apply, Terraform outputs the secret ARN as
`application_secret_arn`. Populate that Secrets Manager secret outside
Terraform with a JSON object containing:

```json
{
  "JWT_SECRET_KEY": "<generated value of at least 32 characters>",
  "DB_PASSWORD": "<generated value of at least 32 characters>"
}
```

Generate separate URL-safe values locally (for example,
`python -c "import secrets; print(secrets.token_urlsafe(48))"`), then set the
secret value through AWS Secrets Manager. Do not paste credentials into chat,
commit them, put them in Terraform variables/state, or place them in user data.
EC2 retrieves them at startup and keeps the resulting environment files
readable only by root. The containers receive the application database role,
not the RDS master credential.

#### Security and cost notes

The ALB currently accepts **HTTP only** because no domain or certificate was
provided. Do not use this deployment for real accounts or sensitive traffic:
credentials and session data are not encrypted between browsers and the ALB.
Configure a domain, ACM certificate, and HTTPS listener before any broader use.
PayFlow remains a simulated-money learning project and does not process real
payments.

The rough full-time estimate for the NAT Gateway, ALB, two `t3.small` instances,
single-AZ RDS, and baseline storage is **about $100–$120/month**. This is not a
quote and excludes or varies with NAT/data transfer, ALB capacity units,
public IPv4, log ingestion, backups, scaling, and taxes. The shared NAT's
availability and cross-AZ cost tradeoffs are described above.

#### Review and deployment

From `infra/terraform`, run `terraform fmt -check -recursive`,
`terraform validate`, then `terraform plan`. Review every action and confirm
the existing network resources are unchanged. Apply only the exact reviewed
plan after explicit approval; do not apply a stale plan after the ECR image
changes. After deployment, populate the application secret and verify target
health, application logs, database connectivity, and a no-drift Terraform
plan.
