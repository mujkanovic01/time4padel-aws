# Time4Padel backend

Four independent **FastAPI** services intended for **AWS Lambda** + **API Gateway** via **Mangum**, sharing a small in-repo library `time4padel-shared` ([shared/time4padel_shared](shared/time4padel_shared)).

| Service          | Port (local) | OpenAPI  | Data (mock)        |
| ---------------- | ------------ | -------- | ------------------ |
| `users-service`  | 8001         | `/docs`  | `users/mock_data/`  |
| `venues-service` | 8002         | `/docs`  | `venues/mock_data/` |
| `bookings-service` | 8003       | `/docs`  | `bookings/mock_data/` |
| `admin-service` | 8004         | `/docs`  | DynamoDB only (needs `DYNAMODB_*_TABLE`) |
| `time4padel-gateway` | 9000       | —        | serves the frontend build + `/api` proxy |

## Frontend from the backend (local)

1. Clone the [frontend](https://github.com/mujkanovic01/time4padel) next to this repository, in a folder called `time-for-padel`, and build it:

   ```bash
   git clone https://github.com/mujkanovic01/time4padel.git ../../time-for-padel
   cd ../../time-for-padel && npm install && npm run build
   ```

2. Start the API services (separate terminals from `backend/`):

   ```bash
   make dev-users
   make dev-venues
   make dev-bookings
   make dev-admin      # optional
   ```

3. Start the **gateway** (serves the built site and routes `/api` to 8001–8004):

   ```bash
   make dev-gateway
   ```

4. Open **http://127.0.0.1:9000** — the React app is served from the gateway; API calls from the app use the same origin under `/api/...` (e.g. `/api/ranks`).

Optional env: `TIME4PADEL_GATEWAY_USERS_URL`, `TIME4PADEL_GATEWAY_VENUES_URL`, `TIME4PADEL_GATEWAY_BOOKINGS_URL`, or `TIME4PADEL_GATEWAY_FE_DIST` if the `dist` folder is somewhere else.

## Requirements

- Python 3.12+
- [uv](https://docs.astral.sh/uv/) for lockfile, sync, and runs

## Install

From the `backend/` directory:

```bash
uv sync --all-packages
```

## Local development

In three terminals (or use a process manager):

```bash
make dev-users    # http://127.0.0.1:8001
make dev-venues   # http://127.0.0.1:8002
make dev-bookings # http://127.0.0.1:8003
```

### Auth in development

Set (or rely on the default) `TIME4PADEL_AUTH_MODE=dev`. The API does **not** verify JWTs; identity comes from the optional header:

- `X-Dev-User-Id: me` (default when omitted) — use any id that exists in [services/users/mock_data/users.json](services/users/mock_data/users.json) (`me`, `p1`, …).

Production uses `TIME4PADEL_AUTH_MODE=production` and validates Cognito access tokens; also set `TIME4PADEL_COGNITO_CLIENT_ID` and either `TIME4PADEL_COGNITO_ISSUER` or `TIME4PADEL_AWS_REGION` + `TIME4PADEL_COGNITO_USER_POOL_ID`.

`POST /auth/signup`, `/auth/signin` and `/auth/refresh` return stub tokens in **dev** and use Cognito in **production**.

### Profile photos (S3)

Set `T4P_MEDIA_BUCKET` to a private bucket name so `POST /me/avatar/presign` and direct browser `PUT` uploads work. The users Lambda role (or your local AWS credentials) needs `s3:PutObject` and `s3:GetObject` on that bucket. Without it, presign returns **501**; other profile APIs still work. In deployed stacks the CDK [data stack](../infra/cdk/time4padel_cdk/data_stack.py) creates the media bucket and CORS for browser uploads.

### JSON persistence (optional)

By default, mock data is in-memory (loaded at startup) with changes lost on restart. Set `TIME4PADEL_JSON_PERSIST=true` to write JSON files back under each service’s `mock_data/` when the repository mutates data.

## Storage

Locally the services read the JSON files in `mock_data/`. With `T4P_PERSISTENCE=dynamodb`, as on AWS, they use DynamoDB. Both sit behind the same interface in each service's `repositories/`.

## Sample data

`scripts/seed_dynamodb.py` loads the sample players, venues and matches into DynamoDB. On AWS a scheduled Lambda (`services/admin/refresh_samples.py`) runs every night so there are always upcoming sample matches. It leaves real bookings alone.

## Lint & typecheck

```bash
make ruff
make mypy
```

## Infrastructure (CDK)

The CDK app is in [`../infra/cdk`](../infra/cdk). It needs Docker, the CDK CLI and AWS credentials, and deploys to `us-east-1` unless `TIME4PADEL_REGION` is set.

```bash
cd ../infra/cdk
pip install -r requirements.txt
cdk diff Time4padelComputeDev
cdk deploy Time4padelComputeDev
```

## Layout

Each service: `app/routes` → `app/services` → `repositories/`, Pydantic `schemas` + domain `models`, `mock_data/*.json` for the JSON-backed repositories.
