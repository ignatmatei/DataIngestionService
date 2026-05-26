# Architecture

## Microservice boundaries

Each microservice owns a single responsibility and a single source of truth:

| Service           | Owns                              | State                  | Inbound                                  | Outbound                          |
| ----------------- | --------------------------------- | ---------------------- | ---------------------------------------- | --------------------------------- |
| Data Ingestion    | PGN download + parsing            | JSONL files on PVC     | REST from operator / Training Service    | Lichess HTTPS                     |
| Training Service  | Model fitting                     | None (logs to MLflow)  | REST `/train`                            | MLflow + MinIO; reads JSONL via PVC |
| Bot Engine        | Move computation                  | None (model + Redis)   | REST `/move`, WS `/ws/game/{id}`         | Redis cache, MinIO (model sync)   |
| API Gateway       | Identity, sessions, routing       | Postgres (users/games) | REST `/api/v1/*`, WS `/ws/game/{id}`     | Bot Engine, Postgres, Redis       |
| Frontend          | UX                                | None                   | HTTP from browser via Kong               | Kong → API Gateway                |

## Sync vs async paths

- **Sync (HTTP/REST):** all CRUD calls, single-shot move requests, training
  job control plane. Latencies dominated by MCTS in the Bot Engine; the
  API Gateway is a thin wrapper.
- **Sync streaming (WebSocket):** the in-game move exchange. The browser
  opens `/ws/game/{id}?token=<jwt>` against Kong; Kong routes to the
  API Gateway; the gateway proxies (verbatim) to the Bot Engine WS upstream.
  Two TCP hops, one logical channel.
- **Async (file / object store):** Data Ingestion → Training Service is
  file-mediated (JSONL on a PVC). Training Service → Bot Engine is
  object-store mediated (MinIO + MLflow), so neither side has to be up at
  the same time.

## Why these technology choices

- **FastAPI** everywhere on the backend: uniform schema/validation via
  Pydantic, free OpenAPI docs at `/docs`, native async for WS.
- **PyTorch CPU** in the Bot Engine and Training Service so the project
  runs on a vanilla `kind` cluster without GPU passthrough; the model is
  small enough (configurable, default 6 res blocks × 64 filters) that
  hundreds of MCTS simulations stay sub-second on a laptop.
- **Redis** keeps the bot stateless: each pod can serve any user's WS
  session, because the cache is shared and the game state lives client-side
  + Postgres-side.
- **Postgres + SQLAlchemy** for users/games — typed schema, easy migrations,
  the natural fit for the user-facing relational data.
- **MLflow + MinIO** decouple model production from model consumption.
  Training pushes versioned artifacts; Bot Engine reloads from a sync'd
  volume without needing to talk to MLflow directly at runtime.
- **Kong** rather than Nginx-only because the project spec calls for an
  API gateway (with the option of rate limiting / auth plugins) in front
  of the cluster, and Kong's Ingress Controller integrates cleanly with k8s.
- **Prometheus + Grafana** because every service already exports a
  `/metrics` endpoint with `prometheus_client`; scraping is auto-discovered
  via pod annotations.

## Failure modes & resilience

- All Deployments have `RollingUpdate` with `maxUnavailable: 0` for the
  user-facing tier (Frontend, API Gateway, Bot Engine).
- Pod anti-affinity on Bot Engine + API Gateway spreads replicas across
  worker nodes, so losing a worker still leaves a healthy pod.
- Postgres is a single-replica StatefulSet (acceptable for the project
  scope); in production you would front it with a backup operator and
  consider Patroni / CloudNativePG.
- The Bot Engine model reload is non-fatal: if MinIO or the sidecar is
  down, the pod keeps serving the previously loaded weights.

## Configuration

- Cluster-wide knobs live in `k8s/base/02-configmaps.yaml` (`mlchess-config`)
  and `k8s/base/01-secrets.yaml` (`mlchess-secrets`, `postgres-secrets`,
  `minio-secrets`).
- Service-specific environment in each Deployment YAML; everything
  ultimately maps to a `pydantic-settings` `Settings` object inside the
  service so the same defaults work for `docker-compose` and `pytest`.
