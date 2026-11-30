@'
# PayFlow

PayFlow is a simulated digital wallet and peer-to-peer payment platform built to demonstrate end-to-end application development, DevOps, cloud infrastructure, security, CI/CD and observability.

All financial transactions use dummy INR. No real banking, UPI or payment integration is involved.

## Architecture

- Frontend: lightweight web application
- Backend: Python, FastAPI and SQLAlchemy
- Database: PostgreSQL
- Containers: Docker and Docker Compose
- CI: GitHub Actions
- Cloud: AWS
- Infrastructure as Code: Terraform
- Orchestration: Kubernetes on Amazon EKS
- Deployment: Helm and ArgoCD
- Observability: Prometheus, Grafana and Loki

## Application Features

- User registration and JWT authentication
- Wallet creation and balance
- Simulated wallet top-up
- Peer-to-peer wallet transfers
- Double-entry transaction ledger
- Idempotent transfer requests
- Rule-based fraud detection
- Transaction history and audit logging

## Project Structure

- `frontend/` - frontend application
- `services/` - backend microservices
- `database/` - database migrations
- `tests/` - automated tests
- `docker/` - container-related configuration
- `infra/terraform/` - AWS infrastructure
- `k8s/` - Kubernetes manifests
- `helm/` - Helm charts
- `gitops/` - ArgoCD configuration
- `scripts/` - development and automation scripts

## Development

The application will run locally using Docker Compose.

```bash
docker compose up --build