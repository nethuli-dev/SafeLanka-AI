# Deployment notes (not deployed)

> **SafeLanka AI is not hosted anywhere. It runs only on a developer's own computer.** This page records the settings the code supports and a deployment plan. None of it has been tested on Render, Vercel or Qdrant Cloud.

Before any public deployment, confirm that you may show the source documents' text to the public (permission for the NBRO article is not confirmed), and review [PyMuPDF's licence](technical-details.md#third-party-licenses).

## Public deployment settings (backend)

Set these in the backend host's environment (for example Render's environment variables), never in `VITE_` variables. Invalid values stop the server at startup; they are never silently replaced by defaults. With `PUBLIC_DEPLOYMENT=true`, the server also refuses to start if `CORS_ORIGINS` or `QDRANT_URL` is unset, because their defaults only reach the local computer.

| Variable | Default | Meaning |
| --- | --- | --- |
| `PUBLIC_DEPLOYMENT` | `false` | `true` on a public server. `POST /api/documents/upload` and the Gemini diagnostic `POST /api/ai/test` are then not registered (404, and absent from `/docs`), and rate limiting is required. Accepts true/false, 1/0, yes/no, on/off. |
| `CORS_ORIGINS` | local Vite addresses | Comma-separated exact origins, e.g. `https://your-app.vercel.app`. `*`, paths and credentials are refused. Cookies and HTTP authentication are not allowed cross-origin (`allow_credentials=False`). Vercel preview deployments have their own addresses and are refused unless listed. |
| `QDRANT_URL` | `http://localhost:6333` | Qdrant address. |
| `QDRANT_API_KEY` | unset | Optional. Sent by qdrant-client in an `api-key` header; use an `https://` `QDRANT_URL` whenever the connection leaves a private network. Never logged. |
| `RATE_LIMIT_ENABLED` | same as `PUBLIC_DEPLOYMENT` | Limits `POST /api/ask` and `POST /api/search` per client. Cannot be `false` when `PUBLIC_DEPLOYMENT=true`. |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Length of the sliding window. |
| `RATE_LIMIT_ASK_REQUESTS` | `10` | Questions per client per window. |
| `RATE_LIMIT_SEARCH_REQUESTS` | `30` | Searches per client per window. |
| `TRUSTED_PROXY_HOPS` | `0` | Reverse proxies you control in front of the app. `0` uses the connection's address; `N` uses the Nth address from the right of `X-Forwarded-For`. Set it to the real number of proxies (check your host's documentation and a test request): too high lets clients choose their own address, too low makes all clients share one. |

Over the limit, the API answers **HTTP 429** with a `Retry-After` header (seconds); the frontend shows "Too many requests right now. Please wait a moment and try again." Questions and client addresses are never logged.

**The rate limiter keeps its counters in memory, per process.** Each worker process and each server instance counts separately (N processes allow up to N times the rate), and a restart resets the counts. Run one instance with one worker, or use a shared limiter in front of the app (for example at a gateway) before scaling out.

`GET /health` is a **liveness** check only: it means the process is running and checks neither Qdrant, the embedding model nor Gemini. A separate readiness check is planned for later deployment work; do not treat `/health` as proof that answers will work.

## Running the backend on Render (planned)

SafeLanka AI has **not been deployed to Render yet**. The build and start commands below were tested in a local Linux container, not on Render itself.

Create a Render **Web Service** from this repository with these settings:

| Setting | Value |
| --- | --- |
| Language | Python 3 |
| Root Directory | `backend` |
| Build Command | `pip install -r requirements-render.txt && python -m scripts.prepare_production` |
| Start Command | `uvicorn app.main:app --host 0.0.0.0 --port $PORT --workers 1 --no-proxy-headers` |
| Health Check Path | `/health` |
| Instance memory | 2 GB (see Memory below) |

**What the build does**

1. **Python 3.12.** The version is pinned to 3.12.16 in `.python-version` at the top of the repository, which Render reads. Also set the `PYTHON_VERSION` variable below: it takes priority, so the version is right even if the file is not picked up. Without a pin, Render uses a newer Python that this project has not been tested with.
2. **CPU-only PyTorch.** `requirements-render.txt` installs the official `torch==2.15.0+cpu` build. The normal Linux build also downloads several gigabytes of graphics-card (CUDA) software that this app never uses. All other packages have the same versions as in local development.
3. **The embedding model.** `scripts/prepare_production.py` downloads one fixed version of `intfloat/multilingual-e5-small` into `backend/.model/`, inside the project folder that Render deploys. The running app loads that copy without contacting Hugging Face, so the first visitor does not wait for a download.
4. **Checks.** The same script stops the build if Python is not 3.12, if PyTorch is not CPU-only, or if the model does not load and return 384 numbers per text. A failed build leaves the previous version running.

The model is still loaded into memory at the first question or search after each start, so that one request takes some seconds longer.

**After the first deploy**, ask a question and look at the Render logs. The message "The embedding model was not prepared during the build" means the prepared copy did not reach the running service.

`requirements-render.txt` is for Linux only. On your own computer, keep using `requirements.txt`. After changing a package there, regenerate the production file (the command is at the top of it); a test fails if the two disagree.

**About the start command**

- **`--workers 1`** is required. The rate limiter counts requests in the memory of one process, so each extra worker would allow the full rate again. Without the flag, uvicorn takes its worker count from the `WEB_CONCURRENCY` environment variable if the host sets one, so the count must be stated explicitly. Keep the service at one instance as well.
- **`--no-proxy-headers`** stops uvicorn from replacing the connection address with a value from `X-Forwarded-For`. Clients can write that header themselves, so the app reads it only through `TRUSTED_PROXY_HOPS` (counted from the right, where entries are added by proxies, not by the client). Do not set `FORWARDED_ALLOW_IPS`.

**`TRUSTED_PROXY_HOPS` behind Render.** With `0`, every visitor appears as Render's proxy and all of them share one rate-limit allowance. Render is reported to append the address it received each request from to `X-Forwarded-For`, which would make `TRUSTED_PROXY_HOPS=1` correct. **`1` is provisional:** it has not been confirmed. After deploying, send test requests (including one with a made-up `X-Forwarded-For` header) from two different networks, and check that each network gets its own allowance and that the made-up value is ignored, before relying on the limits.

**Production environment variables** (set in Render; never commit them):

| Variable | Production value |
| --- | --- |
| `PYTHON_VERSION` | `3.12.16` (the same as `.python-version`) |
| `PUBLIC_DEPLOYMENT` | `true` |
| `CORS_ORIGINS` | The Vercel production address, e.g. `https://your-app.vercel.app` |
| `QDRANT_URL` | The hosted Qdrant (e.g. Qdrant Cloud) `https://` address |
| `QDRANT_API_KEY` | The hosted Qdrant API key (secret) |
| `GEMINI_API_KEY` | Your Gemini API key (secret) |
| `GEMINI_MODEL` | `gemini-3.8-flash`, or another Gemini model enabled for that key |
| `TRUSTED_PROXY_HOPS` | `1` (provisional, see above) |
| `RATE_LIMIT_*` | Optional; leave unset for the defaults above |

**Memory.** Loading the embedding model (`intfloat/multilingual-e5-small`, about 450 MB of weights) with PyTorch on the CPU was measured locally at about **720 MiB** after loading and **860 MiB at peak** while embedding a batch of 32 passages (macOS, Python 3.12, PyTorch 2.15; Linux figures may differ somewhat). That is the model alone. The whole server, installed from `requirements-render.txt` in a Linux x86-64 container (emulated on a Mac, so the figure may differ on Render), used about **1.1 GB** after its first search. A 512 MB or 1 GB instance is not enough; plan for **2 GB** of memory.

## Container image

[`backend/Dockerfile`](../backend/Dockerfile) builds a production image: Python 3.12, CPU-only PyTorch, the embedding model included, a non-root user and one worker. It was built and tested on a Mac (Linux x86-64 emulation) with a memory limit of 2 GB. Short searches ran within that limit; five simultaneous searches of about 990 characters reached it, without failures. It has not been published or run on a hosting service.

## Knowledge base on Qdrant Cloud (planned)

1. Create a cluster on [Qdrant Cloud](https://cloud.qdrant.io/) and an API key for it.
2. Set `QDRANT_URL` (the `https://` cluster address) and `QDRANT_API_KEY` in Render. The app uses the collection `safelanka_knowledge` (384 dimensions, cosine similarity) and creates it when the first document is uploaded. It also creates the index on `file_hash` that Qdrant Cloud requires for the duplicate check, and adds it to an existing collection at the next upload.
3. **Load the documents from your own computer.** Uploads are switched off on the public server, so a new cluster stays empty and every question gets "No documents are available" until you do this. Run the backend locally with `QDRANT_URL` and `QDRANT_API_KEY` set to the cloud cluster, upload the PDFs, then change the settings back. Everything uploaded this way becomes visible to the public site.

## Running the frontend on Vercel (planned)

Set the project's root directory to `frontend`, and set this variable for both Production and Preview:

| Variable | Value |
| --- | --- |
| `VITE_API_BASE_URL` | The Render backend's `https://` address. The build stops if it is missing or not `https://`. |
| `VITE_ENABLE_DOCUMENT_UPLOAD` | Leave unset. |

Then add the Vercel address to the backend's `CORS_ORIGINS`. Details are in the [frontend README](../frontend/README.md#vercel).
