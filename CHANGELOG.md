# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

Services covered in this changelog:
- **Data Ingestion Service** — PGN download & parsing pipeline
- **Training Service** — policy-value network training
- **Model Registry** — model versioning & storage
- **Bot Engine** — MCTS inference & WebSocket moves
- **API Gateway** — authentication, routing, rate limiting
- **Frontend** — interactive chessboard & user dashboard
- **Infrastructure** — Docker, Compose, shared datastores (PostgreSQL, Redis)

---

## [1.1.0] - 2026-05-17

### Infrastructure — Added
- Full Kubernetes deployment (replaces the Docker Swarm target): manifests under `k8s/` for a 1-manager-+-2-workers cluster, with `kind` quick-start config
- Kong ingress controller as the public API gateway (`k8s/ingress/kong.yaml`)
- Adminer deployment as the DB management UI
- Kubernetes Dashboard deployment with cluster-admin `ServiceAccount` for cluster management (Portainer-equivalent)
- Prometheus + Grafana namespace with auto-discovery scrape config and a pre-provisioned ML-chess overview dashboard
- MLflow server backed by Postgres + MinIO for experiment tracking and model artifacts
- MinIO object store with one-shot bootstrap Job that creates `models` and `mlflow` buckets
- NetworkPolicies enforcing tier isolation (`edge`, `business`, `ml`, `data`, `cache`, `storage`): default-deny per namespace, whitelist by pod selector
- Deployment tags via `node-role` labels and pod affinity/anti-affinity hints in every Deployment
- `.github/workflows/ci.yml`: lint (`ruff`) → pytest per service (matrix) → buildx & push to GHCR → `kubectl apply -k k8s/` deploy

### Bot Engine — Added
- PUCT-style MCTS implementation with policy-prior masking to legal moves and value backup with sign flipping
- `/api/v1/move` synchronous endpoint and `/ws/game/{game_id}` streaming WebSocket
- Hot-reload of model checkpoints from `/models/latest.pt` (polled every 5 minutes)
- Redis-backed move cache keyed on `(simulations, fen)` with a 7-day TTL
- Prometheus metrics: `bot_moves_total{source}`, `bot_move_latency_seconds`

### Training Service — Added
- Residual policy-value network (configurable depth/width), 14-plane board encoding, 20480-class flat move space
- `/api/v1/train` job control plane (FastAPI + BackgroundTasks)
- MLflow run logging with PyTorch checkpoint upload to MinIO
- Prometheus metrics: `training_jobs_*`, `training_positions_total`, `training_last_policy_accuracy`

### API Gateway — Added
- JWT auth (`/auth/register`, `/auth/login`, `/auth/me`) with bcrypt password hashing
- Game lifecycle endpoints: create, list, finish, request-move (proxied to Bot Engine)
- Per-user stats endpoint backed by Postgres aggregation
- `slowapi` rate-limiter
- WebSocket proxy authenticated via `?token=<jwt>` that bridges to `bot-engine` upstream

### Frontend — Added
- Vite + React 18 SPA
- `react-chessboard` board with drag-and-drop and `chess.js` move validation
- Login/register flows with token persistence in `localStorage`
- Game page with difficulty + colour selectors and post-move analysis panel
- History page with stats summary and past-games table

---

## [Unreleased]

### Data Ingestion Service
- Incremental re-ingestion: skip positions already present in the dataset to avoid duplicates across overlapping monthly downloads
- Prometheus metrics endpoint (`/metrics`) exposing games/positions processed per job and download throughput

### Training Service
- Distributed training support across multiple GPUs via PyTorch `DistributedDataParallel`
- Mixed-precision training (FP16) to reduce VRAM usage and speed up iteration

### Bot Engine
- Opening book integration: bypass MCTS for the first N moves using a precomputed ECO table
- Configurable time-management: allocate MCTS simulation budget based on remaining clock time

### Frontend
- Keyboard shortcuts for moving pieces and navigating post-game analysis
- Mobile-responsive layout for the chessboard and move list

---

## [1.0.0] - 2026-04-26

### Data Ingestion Service — Added
- FastAPI application with OpenAPI docs at `/docs`
- `POST /api/v1/ingest` — triggers an async ingestion job for a Lichess monthly database; accepts `year`, `month`, ELO range (`min_elo`/`max_elo`), `max_games`, and optional `time_controls` filter (`bullet`, `blitz`, `rapid`, `classical`)
- `GET /api/v1/ingest/{job_id}` — polls job status (`pending` → `running` → `completed` / `failed`)
- `GET /api/v1/jobs` — lists all ingestion jobs sorted newest-first
- `GET /api/v1/datasets` — lists processed JSONL datasets with filename, size, and position count
- `GET /api/v1/health` — health check endpoint
- Async streaming download of monthly `.pgn.bz2` files from `database.lichess.org`; resumes if raw file is cached; cleans up incomplete `.tmp` files on error
- PGN parser using `python-chess`: filters by ELO range and time control; converts each half-move to `{fen, move, result}`; `result` is from the mover's perspective (1.0 win / 0.0 loss / 0.5 draw); outputs JSONL for the Training Service
- File-based job state persistence under `data/jobs/`; processed datasets under `data/processed/`
- Pydantic v2 settings with `.env` support; all paths configurable via environment variables
- Unit tests: time-control parsing, ELO filtering, position extraction, result perspective flip, bz2 round-trip, API validation and error responses

### Training Service — Added
- Policy-value network architecture inspired by AlphaZero: shared residual tower (20 blocks, 256 filters) feeding a policy head (move probability distribution over all 4672 legal UCI moves) and a value head (scalar win probability)
- Board encoding to 119 binary planes: 12 planes per piece type × colour for the last 8 half-moves + 7 auxiliary planes (castling rights, en passant, fifty-move counter, side to move)
- Data loader consuming JSONL files produced by the Data Ingestion Service; shuffles positions on-the-fly with a fixed-size replay buffer
- Training loop with separate cross-entropy loss (policy) and MSE loss (value), combined with configurable weighting factor `λ`
- Stockfish integration as a secondary evaluation oracle: positions where the network confidence is low are re-evaluated by Stockfish and added back to the training set
- Checkpoint saving every N steps; automatic upload to Model Registry on improvement
- CLI entry point: `python -m training.train --dataset <path> --epochs <n>`

### Model Registry — Added
- MLflow tracking server for experiment metadata: hyperparameters, loss curves, policy accuracy, value MAE
- MinIO object storage (S3-compatible) for model artefacts (`.pt` checkpoints, ONNX exports)
- REST API for the Bot Engine to fetch the latest production model by tag (`production`, `staging`, `candidate`)
- Model comparison view: side-by-side policy accuracy and value calibration across versions
- Rollback endpoint: `POST /models/{run_id}/promote` to re-tag any previous checkpoint as `production`
- Automatic model versioning on every Training Service checkpoint upload

### Bot Engine — Added
- MCTS implementation with PUCT exploration (c_puct configurable); uses the policy-value network for both leaf evaluation and move prior probabilities
- Adjustable difficulty: difficulty levels map to MCTS simulation counts (Easy = 100, Medium = 400, Hard = 1600, Expert = 6400)
- WebSocket server (`/ws/game/{game_id}`) — receives board state as FEN, returns chosen move in UCI notation with optional analysis metadata (top-3 moves and visit counts)
- Model hot-reload: polls the Model Registry every 5 minutes and swaps the PyTorch model in-place without restarting the process
- Move cache backed by Redis: caches (FEN, simulations) → move for positions seen in previous games, avoiding redundant MCTS runs
- python-chess integration for legal-move validation before returning a move to the client

### API Gateway — Added
- Single entry point for all client traffic: routes REST calls to the appropriate back-end service and upgrades WebSocket connections to the Bot Engine
- JWT authentication: `POST /auth/register` and `POST /auth/login` issue signed tokens (HS256, 24 h expiry); all game endpoints require a valid `Authorization: Bearer` header
- `POST /games` — creates a new game session, stores initial state in Redis, returns `game_id`
- `GET /games/{game_id}` and `GET /games` (paginated) — served from PostgreSQL via SQLAlchemy
- `GET /users/{user_id}/stats` — aggregated W/L/D counts and estimated Elo progression fetched from PostgreSQL
- Rate limiting: 60 requests/minute per authenticated user, 10 requests/minute for unauthenticated endpoints
- Nginx reverse proxy in front of Uvicorn: TLS termination, gzip compression, static asset serving for the Frontend build
- Request/response logging with correlation IDs for distributed tracing

### Frontend — Added
- Interactive chessboard built with `chessboard.jsx` and move validation via `chess.js`; drag-and-drop and click-to-move support
- Real-time move exchange over WebSocket: user's move is sent as UCI string; bot reply is animated on receipt
- Difficulty selector: dropdown maps to MCTS simulation count sent in the game creation request
- Post-game analysis mode: replays the game move-by-move with the bot's top-3 alternatives and a position evaluation bar
- User authentication flow: register / login forms, JWT stored in `localStorage`, auto-refresh before expiry
- Game history page: table of past games with result, opponent ELO, date, and a link to replay
- Personal statistics dashboard: W/L/D counters, estimated Elo chart over time
- React Router for client-side navigation; Vite build toolchain

### Infrastructure — Added
- PostgreSQL schema: `users` (id, username, hashed_password, elo, created_at), `games` (id, user_id, result, pgn, white_elo, black_elo, played_at), `positions` (id, game_id, fen, move, result)
- SQLAlchemy ORM models and Alembic migration scripts for schema evolution
- Redis keyspaces: `session:{jwt_jti}` (TTL = token expiry), `game:{game_id}:state` (active board FEN, TTL = 2 h), `mcts_cache:{fen}:{sims}` (TTL = 7 days)
- `docker-compose.yml` orchestrating all seven services with named volumes for PostgreSQL and MinIO data persistence
- Inter-service communication over an isolated Docker bridge network; only API Gateway (port 8000) and Frontend (port 3000) are exposed to the host
- `.env.example` with all required environment variables documented

---

## [0.3.0] - 2026-03-15

### Bot Engine — Added
- Initial MCTS prototype with random rollouts (no neural network); used for integration testing the WebSocket protocol with the API Gateway
- Basic position serialisation: FEN string → 8×8 piece-placement arrays

### API Gateway — Added
- WebSocket proxy routing to Bot Engine
- Preliminary JWT middleware (verification only, no refresh)

### Frontend — Added
- Static chessboard with hardcoded positions for UI prototyping
- WebSocket client stub connecting to API Gateway

---

## [0.2.0] - 2026-02-20

### Training Service — Added
- Baseline CNN (3 conv layers, no residual connections) as a proof-of-concept policy network
- Manual training script consuming raw PGN files (no JSONL pipeline yet)
- Initial Stockfish oracle integration for generating value labels

### Model Registry — Added
- Flat-file model storage (local disk); MLflow and MinIO not yet integrated
- Manual version tagging via a JSON manifest file

### Infrastructure — Added
- PostgreSQL container with initial schema (`users`, `games` tables only)
- Redis container for session storage

---

## [0.1.0] - 2026-01-10

### Data Ingestion Service — Added
- Project scaffolding: FastAPI skeleton, directory layout, `requirements.txt`, `Dockerfile`
- Manual download script (`scripts/download_pgn.py`) for fetching a single Lichess monthly archive
- Proof-of-concept PGN parser: reads uncompressed PGN, prints move counts to stdout; no filtering, no storage
- Initial `docker-compose.yml` with a single `data-ingestion` service

---

[Unreleased]: https://github.com/ignatmatei/DataIngestionService/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/ignatmatei/DataIngestionService/releases/tag/v1.0.0
[0.3.0]: https://github.com/ignatmatei/DataIngestionService/releases/tag/v0.3.0
[0.2.0]: https://github.com/ignatmatei/DataIngestionService/releases/tag/v0.2.0
[0.1.0]: https://github.com/ignatmatei/DataIngestionService/releases/tag/v0.1.0
