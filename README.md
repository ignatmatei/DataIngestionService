# ML-chess

A microservice platform that lets users play chess in a browser against a bot
trained on the Lichess public database. Inspired by AlphaZero: a residual
policy-value network drives Monte Carlo Tree Search at inference.

> Team: Ignat Matei-Marius, 344 C4 · Asistent: Alexandru Tudor

## Architecture

```
              ┌─────────────────────────────┐
              │     Browser (React SPA)     │
              └────────────┬────────────────┘
                           │  HTTP / WebSocket
                           ▼
                  ┌────────────────┐
                  │   Kong (k8s    │  ← public ingress
                  │   ingress)     │
                  └────────┬───────┘
                ┌──────────┴──────────┐
                ▼                     ▼
        ┌───────────────┐     ┌────────────────┐
        │   Frontend    │     │  API Gateway   │── JWT, REST, WS proxy
        │ (Nginx + SPA) │     │  (FastAPI)     │
        └───────────────┘     └────┬───────┬───┘
                                   │       │
                                   │       │ SQLAlchemy
                                   │       ▼
                                   │   ┌─────────┐
                                   │   │Postgres │
                                   │   └────┬────┘
                                   │        │
                                   │        ▼ (DB UI)
                                   │   ┌─────────┐
                                   │   │ Adminer │
                                   │   └─────────┘
                                   │
                                   ▼
                         ┌──────────────────┐
                         │   Bot Engine     │── MCTS + PyTorch
                         │   (FastAPI + WS) │
                         └──┬───────────┬───┘
                            │           │
                            ▼           ▼
                       ┌───────┐   ┌──────────┐
                       │ Redis │   │  MinIO   │── model artifacts
                       └───────┘   └────┬─────┘
                                        │
                                        ▼
                                   ┌─────────┐
                                   │ MLflow  │── experiment tracking
                                   └─────────┘
                                        ▲
                                        │
              ┌─────────────────────┐   │
              │ Training Service    │───┘
              │ (PyTorch)           │
              └──────────┬──────────┘
                         │
                         │ JSONL datasets
                         ▼
              ┌─────────────────────┐
              │ Data Ingestion      │── downloads & parses Lichess PGN
              │ (FastAPI + chess)   │
              └─────────────────────┘
                         ▲
                         │  HTTPS
                Lichess Public DB
```

Observability stack (Prometheus + Grafana) and Kubernetes Dashboard run
alongside in their own namespaces.

## Components and ports

| Component         | Tech                       | Cluster service             | Port |
| ----------------- | -------------------------- | --------------------------- | ---- |
| Frontend          | React 18, chess.js, Nginx  | `frontend.mlchess`          | 80   |
| API Gateway       | FastAPI, JWT, SQLAlchemy   | `api-gateway.mlchess`       | 8000 |
| Bot Engine        | FastAPI, PyTorch, MCTS     | `bot-engine.mlchess`        | 8000 |
| Data Ingestion    | FastAPI, python-chess      | `data-ingestion.mlchess`    | 8000 |
| Training Service  | FastAPI, PyTorch           | `training-service.mlchess`  | 8000 |
| Postgres          | postgres:16-alpine         | `postgres.mlchess-infra`    | 5432 |
| Redis             | redis:7-alpine             | `redis.mlchess-infra`       | 6379 |
| MinIO             | minio/minio                | `minio.mlchess-infra`       | 9000/9001 |
| MLflow            | mlflow:v2.13               | `mlflow.mlchess-infra`      | 5000 |
| Adminer (DB UI)   | adminer:4.8                | `adminer.mlchess-infra`     | 8080 |
| Prometheus        | prom/prometheus            | `prometheus.mlchess-monitoring` | 9090 |
| Grafana           | grafana/grafana-oss        | `grafana.mlchess-monitoring`    | 3000 |
| Kong              | kong/kubernetes-ingress    | `kong-proxy.kong`           | 80   |
| K8s Dashboard     | kubernetes/dashboard       | `kubernetes-dashboard.k.-d.`| 443  |

Logical separation:
- Each tier (`edge`, `business`, `ml`, `data`, `cache`, `storage`,
  `observability`, `tooling`) lives in a namespace and is enforced by
  NetworkPolicies in `k8s/apps/network-policies.yaml`. The default policy
  in each namespace is **deny-all**; only whitelisted flows are accepted.

## Repository layout

```
.
├── data_ingestion/       FastAPI service: downloads Lichess PGN, parses to JSONL
├── training_service/     PyTorch policy-value network trainer
├── bot_engine/           MCTS + WebSocket inference service
├── api_gateway/          JWT auth, game state, REST + WS proxy
├── frontend/             React/Vite SPA with chessboard
├── k8s/                  Kubernetes manifests (kustomize)
├── docs/                 Architecture notes
├── .github/workflows/    GitHub Actions CI/CD pipeline
└── CHANGELOG.md
```

## Local development

You can run individual services directly or use docker-compose for a
quickstart that wires Postgres/Redis/MinIO/MLflow.

```bash
# Build and run everything locally
docker compose -f docker-compose.yml up --build

# Open:
#  http://localhost:3000  - frontend
#  http://localhost:8000  - api gateway
#  http://localhost:5000  - mlflow
#  http://localhost:9001  - minio console (minioadmin/minioadmin)
#  http://localhost:8080  - adminer (server=postgres user=mlchess pass=mlchess db=mlchess)
```

## Kubernetes deployment

The spec requires a cluster with 1 manager + 2 workers; for local
demonstration we use `kind`.

```bash
# 1. Create the cluster
kind create cluster --name mlchess --config k8s/kind-cluster.yaml

# Label nodes (mimics Swarm deployment tags used by manifest affinities)
kubectl label node mlchess-control-plane node-role=manager --overwrite
kubectl label node mlchess-worker        node-role=worker  --overwrite
kubectl label node mlchess-worker2       node-role=worker  --overwrite

# 2. Install Kong ingress controller (one-time, via Helm — the all-in-one
#    YAML manifest was deprecated upstream)
helm repo add kong https://charts.konghq.com && helm repo update
helm install kong kong/ingress --namespace kong --create-namespace
kubectl label namespace kong kubernetes.io/metadata.name=mlchess-ingress --overwrite

# 3. Install the K8s Dashboard (Portainer-equivalent for k8s)
kubectl apply -f https://raw.githubusercontent.com/kubernetes/dashboard/v2.7.0/aio/deploy/recommended.yaml
kubectl apply -f k8s/management/kubernetes-dashboard.yaml

# 4. Deploy the project
kubectl apply -k k8s/

# 5. Watch it come up
kubectl get pods -A -w
```

### Accessing services

```bash
# Frontend + gateway (via Kong)
kubectl -n kong port-forward svc/kong-proxy 8080:80
# → http://localhost:8080

# Grafana dashboard
kubectl -n mlchess-monitoring port-forward svc/grafana 3000:3000
# → http://localhost:3000  (anonymous Viewer)

# K8s Dashboard (cluster management UI)
kubectl -n kubernetes-dashboard port-forward svc/kubernetes-dashboard 8443:443
# → https://localhost:8443  — log in with:
kubectl -n kubernetes-dashboard create token mlchess-admin

# MLflow
kubectl -n mlchess-infra port-forward svc/mlflow 5000:5000

# Adminer (DB management UI required by spec)
kubectl -n mlchess-infra port-forward svc/adminer 8080:8080
```

## CI/CD

`.github/workflows/ci.yml` defines four jobs:

1. **lint** - `ruff` over all Python services
2. **test** - pytest per service (matrix)
3. **build** - Docker images pushed to GHCR (`ghcr.io/<owner>/ml-chess/<service>`)
4. **deploy** - `kubectl apply -k k8s/` and image rollouts (runs on push to `main`/`master`, or via `workflow_dispatch`)

Required repository secrets:
- `KUBE_CONFIG` (base64-encoded kubeconfig for the target cluster).
- `GITHUB_TOKEN` is provided automatically by Actions and is used to push to GHCR.

## Scoring criteria mapping (Etapa 3)

y| Cerință                                              | Where it lives                                                       | Pts |
| ---------------------------------------------------- | -------------------------------------------------------------------- | --- |
| ≥ 3 microservicii proprii                            | `data_ingestion/`, `training_service/`, `bot_engine/`, `api_gateway/`, `frontend/` | 0.9 |
| Serviciu de baze de date                             | `k8s/infra/postgres.yaml` (Postgres StatefulSet)                     | 0.3 |
| Utilitar DB                                          | `k8s/infra/adminer.yaml`                                             | 0.3 |
| Portainer (sau echivalent) - cluster management UI   | `k8s/management/kubernetes-dashboard.yaml`                           | 0.5 |
| Docker + cluster (Swarm)                             | Înlocuit cu Kubernetes - vezi bonus                                  | 0.6 |
| Kong (sau echivalent) ca API gateway                 | `k8s/ingress/kong.yaml`                                              | 0.6 |
| Logging/monitoring cu dashboard                      | `k8s/monitoring/{prometheus,grafana}.yaml`                           | 0.5 |
| Gitlab CI/CD                                         | `.gitlab-ci.yml`                                                     | 0.3 |
| **Bonus: Kubernetes în loc de Docker Swarm**         | `k8s/` (manifeste complete pentru 1 manager + 2 workers)             | 0.3 |
| Deployment tags                                      | `node-role` labels + affinity rules în deployments                   |     |
| Separare logică prin rețele                          | NetworkPolicies în `k8s/apps/network-policies.yaml`                  |     |
| Comunicare inter-services                            | HTTP + WebSocket + Redis cache                                       |     |

## Project flow

1. `Data Ingestion` downloads `lichess_db_standard_rated_YYYY-MM.pgn.bz2`,
   filters by ELO / time control, writes JSONL position files.
2. `Training Service` consumes those JSONL files, trains the policy-value
   net, logs runs to MLflow with artifacts in MinIO.
3. `Bot Engine` periodically reloads `/models/latest.pt` (synced from MinIO),
   runs MCTS for every move request, caches results in Redis.
4. `API Gateway` exposes `/api/v1/...` REST and `/ws/game/...` WebSocket;
   handles JWT auth, persists games in Postgres, proxies moves to the bot.
5. `Frontend` shows the chessboard and dashboard; talks to Kong, which
   routes `/` to frontend and `/api/`+`/ws/` to the gateway.

## Tests

```bash
cd data_ingestion   && python -m pytest -q
cd ../training_service && python -m pytest -q
cd ../bot_engine    && python -m pytest -q
cd ../api_gateway   && python -m pytest -q
```
