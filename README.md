# SafeLanka AI 🇱🇰

### An AI-Powered Disaster Preparedness & Emergency Knowledge Assistant for Sri Lanka

SafeLanka AI is an AI-powered disaster preparedness and emergency knowledge assistant designed to help people in Sri Lanka access reliable, relevant, and easy-to-understand disaster safety information.

The project aims to make official disaster preparedness knowledge more accessible by using **Retrieval-Augmented Generation (RAG)**, multilingual text embeddings, and semantic search to retrieve relevant information from trusted disaster-related documents.

Instead of searching through lengthy PDF documents manually, users can ask questions in natural language and retrieve relevant information from the knowledge base.

---

## 🎯 Project Objectives

- Make official disaster preparedness information easier to access.
- Help people find relevant safety instructions during emergencies.
- Build a searchable knowledge base using trusted disaster-related documents.
- Use semantic search to understand the meaning behind user queries.
- Provide an extensible foundation for an AI-powered emergency assistant.

## 🚨 Problem Statement

Sri Lanka is vulnerable to several natural disasters and public health emergencies, including:

- Floods and heavy rainfall
- Landslides
- Cyclones and strong winds
- Tsunamis
- Lightning and extreme weather
- Dengue outbreaks and other public health emergencies

Important safety information is distributed across different government organizations and documents. Finding the correct information quickly can be difficult, especially during an emergency.

**SafeLanka AI aims to address this problem by bringing relevant disaster preparedness knowledge into one searchable platform.**

## 💡 Proposed Solution

SafeLanka AI uses a Retrieval-Augmented Generation (RAG) approach to process disaster-related PDF documents and retrieve relevant information based on user questions.

The system follows this workflow:

1. **Document Upload** – Upload PDF documents from trusted disaster-preparedness sources.
2. **Text Extraction** – Extract text and page information from PDF documents.
3. **Text Cleaning** – Clean and normalize extracted text.
4. **Text Chunking** – Divide documents into smaller sections while preserving page references.
5. **Embedding Generation** – Convert text chunks into numerical vectors using a multilingual embedding model.
6. **Vector Storage** – Store the embeddings and document metadata in Qdrant.
7. **Semantic Search** – Convert user questions into embeddings and retrieve relevant document chunks.
8. **AI Response Generation** – Send the retrieved evidence to Google Gemini, which answers using only that evidence and cites it as [1], [2] …
9. **Citation Check** – Check every [n] citation in the answer against the sources that were actually sent, and show those sources with the answer.

## 🏗️ System Architecture

```text
                 USER
                   |
                   v
          React Frontend
                   |
                   v
            FastAPI Backend
                   |
          -------------------
          |                 |
          v                 v
    PDF Processing     User Query
          |                 |
          v                 v
    Text Extraction   Query Embedding
          |                 |
          v                 v
     Text Cleaning     Semantic Search
          |                 |
          v                 v
      Chunking         Qdrant Search
          |                 |
          v                 v
    Text Embeddings    Relevant Chunks
          |                 |
          v                 v
        Qdrant <------ Retrieved Evidence
                            |
                            v
               Gemini Answer Generation
                            |
                            v
                    Citation Validation
                            |
                            v
             AI Answer with Cited Sources
```

The React frontend calls the backend for questions (`/api/ask`), passage search (`/api/search`) and, when enabled for local development, PDF uploads (`/api/documents/upload`).

## 🛠️ Technology Stack

| Category         | Technology                       |
| ---------------- | -------------------------------- |
| Frontend         | React, TypeScript, Vite, Tailwind CSS, React Router, Axios |
| Backend          | Python 3.12, FastAPI             |
| AI Generation    | Google Gemini (`google-genai`)   |
| Vector Database  | Qdrant                           |
| Embedding Model  | `intfloat/multilingual-e5-small` (runs on PyTorch; the CPU-only build in production) |
| PDF Processing   | PyMuPDF                          |
| Data Validation  | Pydantic                         |
| Testing          | Pytest (backend), Vitest and React Testing Library (frontend) |
| Containerization | Docker, Docker Compose           |
| Version Control  | Git, GitHub                      |

## ✨ Implemented Features

### 1. PDF Document Processing

- Upload PDF documents through the backend API.
- Validate file type and PDF signature.
- Enforce file size and page-count limits.
- Reject encrypted, corrupted, or text-empty PDFs.
- Extract text while preserving page numbers.
- Clean and normalize extracted text.
- Split extracted content into manageable chunks.

### 2. Multilingual Embeddings

- Generate document embeddings using `multilingual-e5-small`.
- Generate embeddings for user search queries.
- Use normalized embeddings for vector similarity search.
- Reuse the loaded embedding model to avoid unnecessary model loading.

### 3. Qdrant Vector Database Integration

- Create the knowledge collection automatically when required.
- Store document chunks as vector points.
- Preserve document metadata, including filename, document ID, chunk ID, and page number.
- Retrieve stored information using semantic similarity.

### 4. Semantic Search

- Search the knowledge base using natural-language questions.
- Retrieve the most relevant document chunks.
- Return source information and similarity scores.
- Support configurable result limits.

### 5. Duplicate Document Detection

- Generate a SHA-256 hash for uploaded PDF files.
- Check whether a document has already been uploaded.
- Reject duplicate uploads to reduce unnecessary processing and storage.

### 6. Question Answering (RAG)

- Answer questions through `POST /api/ask` using retrieved evidence and Google Gemini.
- Answer only from the retrieved evidence; when it is insufficient, say so instead of guessing.
- Return one of five statuses: `answered`, `no_documents`, `no_relevant_evidence`, `evidence_too_large` or `insufficient_evidence`.
- Validate every `[n]` citation against the sources that were sent, and report the citation status (`valid`, `partially_valid`, `invalid` or `missing`).
- Return the sources used, with filename, page number and whether each one is cited.

### 7. Web Frontend

- **Ask page** – asks questions, shows the AI-generated answer with clear safety disclaimers, a citation check and source cards; citations link to their sources.
- **Search page** – finds matching passages and shows them in ranked order, without similarity scores.
- **Documents page** – uploads PDFs with progress and clear results. Hidden by default; see [Document uploads](#-document-uploads-and-security).
- Loading, cancellation, empty and error states for every request; backend error details are never shown.
- Keyboard and screen-reader support: skip link, visible focus, focus moved to the page heading on navigation, and short live announcements.
- Responsive layout for mobile, tablet and desktop.

### 8. English, Sinhala and Tamil

- A language selector switches the whole interface between English, Sinhala and Tamil.
- Answers are requested in the selected language. Sinhala and Tamil questions are translated to English only for searching the (mostly English) documents; the answer is generated from the original question.
- **The Sinhala and Tamil interface texts are machine-assisted translations. Native speakers have not reviewed them yet**, and the pages say so. AI answers in these languages are not reviewed either. See [the translation review list](docs/translation-review.md).

## 📂 Project Structure

```text
SafeLanka-AI/
│
├── backend/
│   ├── app/
│   │   ├── api/          # ask.py, search.py, documents.py, ai.py (diagnostic), knowledge_base.py
│   │   ├── core/         # config.py (CORS settings)
│   │   ├── database/     # qdrant_client.py
│   │   ├── services/     # PDF, cleaning, chunking, embeddings, vectors, retrieval,
│   │   │                 # RAG prompt, Gemini, citation checking and question answering
│   │   └── main.py
│   │
│   ├── scripts/          # prepare_production.py: production build checks and model download
│   ├── tests/            # Pytest suite (Gemini, Qdrant and model downloads are mocked or blocked)
│   ├── .env.example      # Backend settings template (copy to backend/.env)
│   ├── requirements.txt         # Packages for local development
│   ├── requirements-render.txt  # Exact production packages (Linux, CPU-only PyTorch)
│   ├── requirements-dev.txt     # requirements.txt plus the test tools
│   └── pytest.ini
│
├── frontend/
│   ├── src/              # React app: pages, components, hooks, API client, helpers and tests
│   ├── public/
│   ├── .env.example      # Frontend settings template (copy to frontend/.env.local)
│   ├── README.md         # Frontend guide
│   ├── index.html
│   └── package.json
│
├── sample_documents/
├── docs/                 # Translation review list
├── .python-version       # Python version used in production
├── docker-compose.yml
├── .gitignore
└── README.md
```

_Note: This structure describes the main project files; additional configuration and frontend files may also be present._

## ⚙️ Getting Started

Follow these instructions to run the project locally.

### Prerequisites

Make sure you have installed:

- Python 3.12
- Node.js 22.22 or later 22.x, or Node.js 24, with npm (`engines` in `frontend/package.json`)
- Docker Desktop
- Git

### 1. Clone the Repository

```bash
git clone https://github.com/nethuli-dev/SafeLanka-AI.git

cd SafeLanka-AI
```

### 2. Configure Environment Variables

The backend and the frontend each have their own settings file. There is no settings file in the project root.

**Backend** – copy the template to `backend/.env`:

```bash
cp backend/.env.example backend/.env
```

```env
APP_NAME="SafeLanka AI"
ENVIRONMENT="development"
CORS_ORIGINS="http://localhost:5173,http://127.0.0.1:5173"
QDRANT_URL="http://localhost:6333"
GEMINI_API_KEY=
GEMINI_MODEL=<a Gemini model name>
```

`GEMINI_API_KEY` is needed only for AI answers (`/api/ask`); search and upload work without it. `CORS_ORIGINS` must list the exact address the frontend runs on (see the [frontend README](frontend/README.md#ports-and-cors)).

**Frontend** (optional) – copy the template to `frontend/.env.local`:

```bash
cp frontend/.env.example frontend/.env.local
```

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_ENABLE_DOCUMENT_UPLOAD=false
```

`VITE_` values are built into the public JavaScript, so never put secrets in them. Keep API keys only in `backend/.env`, and never commit `backend/.env` or `frontend/.env.local` to GitHub (both are ignored by Git).

### 3. Start Qdrant

Make sure Docker Desktop is running.

From the project root:

```bash
docker compose up -d qdrant
```

Verify that the container is running:

```bash
docker compose ps
```

Qdrant dashboard:

http://localhost:6333/dashboard

Qdrant API:

http://localhost:6333

### 4. Set Up the Backend

Open a terminal and navigate to the backend directory:

```bash
cd backend
```

Create a Python virtual environment:

```bash
python3.12 -m venv venv312
```

Activate the environment:

```bash
source venv312/bin/activate
```

Install dependencies:

```bash
pip install -r requirements.txt
```

Start the FastAPI server:

```bash
python -m uvicorn app.main:app --reload
```

Backend API:

http://127.0.0.1:8000

Interactive API documentation:

http://127.0.0.1:8000/docs

### 5. Set Up the Frontend

Open a separate terminal:

```bash
cd frontend
```

Install dependencies:

```bash
npm install
```

Start the development server:

```bash
npm run dev
```

Frontend application:

http://localhost:5173

See [`frontend/README.md`](frontend/README.md) for frontend configuration, the CORS and port requirements, deployment (history fallback), the document-upload flag and safe local integration testing.

## 🔌 API Endpoints

The backend currently provides the following main endpoints:

| Method | Endpoint                | Description                                                        |
| ------ | ----------------------- | ------------------------------------------------------------------ |
| GET    | `/`                     | Backend welcome endpoint                                           |
| GET    | `/health`               | Health check (the server is running; does not check Qdrant or Gemini) |
| POST   | `/api/ask`              | Answer a question from the knowledge base with Gemini, with cited sources |
| POST   | `/api/search`           | Search the knowledge base using semantic similarity                |
| POST   | `/api/documents/upload` | Upload and process a PDF document (no authentication yet)          |
| POST   | `/api/ai/test`          | Diagnostic: send a prompt straight to Gemini (not used by the frontend) |

### Example: Ask a Question

```http
POST /api/ask
```

Request body:

```json
{
  "question": "What should I do when a flood warning is issued?",
  "top_k": 5
}
```

The response contains the answer, its status, the sources sent to Gemini (filename, page number and whether each is cited), and the citation check result. When the knowledge base has no relevant evidence, the answer says so instead of guessing.

### Example: Upload a PDF

```http
POST /api/documents/upload
```

Upload a PDF document using the `multipart/form-data` request format.

The backend extracts and processes the document, generates embeddings, and stores the resulting vectors in Qdrant.

### Example: Semantic Search

```http
POST /api/search
```

Request body:

```json
{
  "query": "What should I do during heavy rain and flooding?",
  "top_k": 5
}
```

The endpoint returns relevant document chunks together with their source filenames, page numbers, document IDs, and similarity scores.

## 🧪 Testing

### Backend

The backend uses Pytest for automated testing. The tests never call Gemini, never connect to a real Qdrant instance and never download the embedding model; tests that use the locally cached model are opt-in (`python -m pytest -m embedding_model`).

Navigate to the backend directory:

```bash
cd backend
```

Activate the virtual environment:

```bash
source venv312/bin/activate
```

Run the test suite:

```bash
python -m pytest tests/ -v
```

The tests cover areas including:

- PDF text chunking and page-number preservation.
- Document and query embedding generation.
- Semantic search behavior.
- Search request validation.
- PDF upload validation.
- Duplicate document detection.
- Question answering, prompt building and citation validation.
- API configuration, CORS and error responses.

### Frontend

From the `frontend` directory:

```bash
npm test         # Vitest and React Testing Library; every API call is mocked
npm run build    # type-check and production build
npm run lint     # Oxlint
```

The frontend tests never contact the backend, Qdrant or Gemini. The [frontend README](frontend/README.md#safe-local-integration-testing-manual) describes how to try the frontend against an isolated local backend safely.

## 🔒 Document Uploads and Security

The backend upload endpoint has **no authentication yet**: anyone who can reach the backend can add documents to the knowledge base.

- The frontend's Documents page is hidden unless `VITE_ENABLE_DOCUMENT_UPLOAD=true` is set in `frontend/.env.local`. Enable it only for local development.
- **This flag only hides the page. It is not a security mechanism** and does not protect the upload endpoint.
- Public, unauthenticated uploads must not be enabled, and the upload endpoint must not be exposed publicly, until authentication and access control are implemented (roadmap Phase 5H).
- On a public server, set `PUBLIC_DEPLOYMENT=true` (below): the upload endpoint is then not registered at all.

## 🌐 Public Deployment Settings (backend)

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

### Running the backend on Render (planned)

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
| `GEMINI_MODEL` | The Gemini model enabled for that key |
| `TRUSTED_PROXY_HOPS` | `1` (provisional, see above) |
| `RATE_LIMIT_*` | Optional; leave unset for the defaults above |

**Memory.** Loading the embedding model (`intfloat/multilingual-e5-small`, about 450 MB of weights) with PyTorch on the CPU was measured locally at about **720 MiB** after loading and **860 MiB at peak** while embedding a batch of 32 passages (macOS, Python 3.12, PyTorch 2.15; Linux figures may differ somewhat). That is the model alone. The whole server, installed from `requirements-render.txt` in a Linux x86-64 container (emulated on a Mac, so the figure may differ on Render), used about **1.1 GB** after its first search. A 512 MB or 1 GB instance is not enough; plan for **2 GB** of memory.

### Knowledge base on Qdrant Cloud (planned)

1. Create a cluster on [Qdrant Cloud](https://cloud.qdrant.io/) and an API key for it.
2. Set `QDRANT_URL` (the `https://` cluster address) and `QDRANT_API_KEY` in Render. The app uses the collection `safelanka_knowledge` (384 dimensions, cosine similarity) and creates it when the first document is uploaded. It also creates the index on `file_hash` that Qdrant Cloud requires for the duplicate check, and adds it to an existing collection at the next upload.
3. **Load the documents from your own computer.** Uploads are switched off on the public server, so a new cluster stays empty and every question gets "No documents are available" until you do this. Run the backend locally with `QDRANT_URL` and `QDRANT_API_KEY` set to the cloud cluster, upload the PDFs, then change the settings back. Everything uploaded this way becomes visible to the public site.

### Running the frontend on Vercel (planned)

Set the project's root directory to `frontend`, and set this variable for both Production and Preview:

| Variable | Value |
| --- | --- |
| `VITE_API_BASE_URL` | The Render backend's `https://` address. The build stops if it is missing or not `https://`. |
| `VITE_ENABLE_DOCUMENT_UPLOAD` | Leave unset. |

Then add the Vercel address to the backend's `CORS_ORIGINS`. Details are in the [frontend README](frontend/README.md#vercel).

## 🚧 Current Limitations

- No authentication or access control yet (Phase 5H).
- No way to list, delete or download uploaded documents.
- Scanned (image-only) PDFs are not supported yet (Phase 5F).
- The Sinhala and Tamil interface texts are machine-assisted and have not been reviewed by native speakers. AI answers in Sinhala and Tamil are not reviewed, and may be based on English documents.
- Not deployed yet; the Render, Vercel and Qdrant Cloud settings have not been tested on those services.
- No live weather or disaster warnings (Phase 5D); SafeLanka AI does not issue alerts.
- Answers are returned in full, not streamed (Phase 5G).

## 🔐 Data Sources and Reliability

The project is intended to use trusted and official Sri Lankan information sources, such as:

- [Disaster Management Centre (DMC)](https://www.dmc.gov.lk/)
- [Disaster Risk Reduction in Sri Lanka](https://drr.dmc.gov.lk/)
- [Ministry of Health – Sri Lanka](https://www.health.gov.lk/)
- [Department of Meteorology – Sri Lanka](https://meteo.gov.lk/)
- [National Dengue Control Unit](https://www.dengue.health.gov.lk/)

The knowledge base should prioritize verified official publications and guidance.

**Important:** SafeLanka AI is an educational and preparedness-support project. It is not a replacement for official emergency alerts, emergency services, or professional medical advice. In an actual emergency, users should follow instructions from the relevant authorities.

## 🚀 Future Vision

The long-term goal is to develop SafeLanka AI into a reliable, accessible disaster preparedness assistant for Sri Lanka.

Potential future improvements include:

- Real-time disaster and weather alert integration.
- Native-speaker review of the Sinhala and Tamil translations.
- Location-aware disaster preparedness guidance.
- Improved evidence retrieval and source verification.
- Mobile-friendly and accessible user experiences.
- Voice-based emergency knowledge assistance.

### Planned Roadmap (Phase 5)

Not implemented yet, except where noted:

- **5A** – Retrieval quality: hybrid search and reranking.
- **5B** – Evidence sufficiency and confidence.
- **5C** – Sinhala, Tamil and English support. _Implemented; the translations still need native-speaker review._
- **5D** – Live weather and disaster warnings.
- **5E** – Disaster-specific preparedness and location filtering.
- **5F** – OCR and scanned PDF support.
- **5G** – Streaming AI responses.
- **5H** – Authentication and authorization.
- **5I** – Advanced evaluation and monitoring.

## 👩‍💻 Author

**Nethuli Dhanapala**

AI Undergraduate | Aspiring AI Engineer

- GitHub: [@nethuli-dev](https://github.com/nethuli-dev)

## 📄 License

This project is currently under development. A license will be added when the project licensing is finalized.

---

**SafeLanka AI – Making disaster preparedness knowledge more accessible, one question at a time.** 🇱🇰
