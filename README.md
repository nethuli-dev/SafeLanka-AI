# SafeLanka AI 🇱🇰

### An AI-Powered Disaster Preparedness & Emergency Knowledge Assistant for Sri Lanka

SafeLanka AI is an AI-powered disaster preparedness and emergency knowledge assistant designed to help people in Sri Lanka find relevant, easy-to-understand disaster safety information. It is a portfolio project, not an official service.

The project shows how **Retrieval-Augmented Generation (RAG)**, multilingual text embeddings, and semantic search can make disaster preparedness documents easier to use.

**The current knowledge base is a small demonstration set of four English documents:** one Sri Lankan landslide article from the National Building Research Organisation (NBRO), and three US Ready.gov (FEMA) sheets on floods, thunderstorms and tsunamis. It is not comprehensive or official Sri Lankan disaster guidance, and the US sheets describe services that do not exist in Sri Lanka. See [the documents and their limits](#6-load-the-demonstration-documents).

Instead of searching through lengthy PDF documents manually, users can ask questions in natural language and retrieve relevant information from the knowledge base.

---

## 🎯 Project Objectives

- Make disaster preparedness information easier to access.
- Help people find relevant safety information before an emergency happens.
- Build a searchable knowledge base from disaster-related documents.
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

**SafeLanka AI explores one way to address this: bringing disaster preparedness documents into one searchable place.** The demonstration documents cover only some of the hazards above; cyclones and dengue, for example, have none yet.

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
- Split extracted content into chunks of up to 625 characters, repeating up to 120 characters between neighbours, without cutting words. The size was chosen by an [offline evaluation](docs/retrieval-evaluation-m4.md).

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

- **Home page** – introduces the assistant and opens example questions in the question box.
- **Ask page** – asks questions, shows the AI-generated answer with clear safety disclaimers, a citation check and source cards; citations link to their sources.
- **Knowledge Library** – finds matching passages and shows them in ranked order, without similarity scores, and lists the demonstration documents with their publishers.
- **Preparedness Guide** – shows, for each hazard, what the documents cover, on which page and who published them.
- **About page** – explains how answers are made and the limits of the project.
- Light, dark and system themes.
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
│   │   ├── core/         # config.py (settings), rate_limit.py
│   │   ├── database/     # qdrant_client.py
│   │   ├── eval/         # Offline retrieval evaluation tools
│   │   ├── services/     # PDF, cleaning, chunking, embeddings, vectors, retrieval,
│   │   │                 # RAG prompt, Gemini, citation checking and question answering
│   │   └── main.py
│   │
│   ├── eval/             # Retrieval evaluation scripts; public/ holds the question sets (no PDFs)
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
├── sample_documents/     # You create this for the demonstration PDFs (ignored by Git)
├── docs/
│   ├── evidence/                   # Records of the live Gemini tests
│   ├── image-credits.md            # Photo sources and licences
│   ├── retrieval-evaluation-m4.md  # Retrieval evaluation report
│   └── translation-review.md       # Translation review list
├── .python-version       # Python version used in production
├── docker-compose.yml
├── .gitignore
└── README.md
```

_Note: This structure describes the main project files; additional configuration and frontend files may also be present._

## ⚙️ Getting Started

This guide takes you from an empty folder to a working local demonstration. Everything runs on your own computer; no cloud account is needed. **Asking questions** also needs a configured AI provider, but uploading and searching documents do not.

The commands are for macOS and Linux and were tested on macOS. On Windows, use WSL (not tested).

You will use three terminals. Each step says which one:

| Terminal | Folder | Used for |
| --- | --- | --- |
| **A** | `SafeLanka-AI` (project root) | Setup, Qdrant, loading documents and checks |
| **B** | `SafeLanka-AI/backend` | The backend server (stays running) |
| **C** | `SafeLanka-AI/frontend` | The frontend server (stays running) |

### Prerequisites

- **Python 3.12** (the version in `.python-version`). Other versions have not been tested.
- **Node.js** 22.22 or later 22.x, or Node.js 24, with npm (`engines` in `frontend/package.json`)
- **Docker Desktop**, running
- **Git**
- **Internet access and about 3 GB of free disk space** for packages, the Qdrant image and the embedding model

```bash
python3.12 --version
node --version
docker info --format '{{.ServerVersion}}'
```

Each command should print a version. An error from the last one means Docker is not running.

### 1. Clone the Repository

Terminal A:

```bash
git clone https://github.com/nethuli-dev/SafeLanka-AI.git
cd SafeLanka-AI
```

### 2. Configure Environment Variables

The backend and the frontend each have their own settings file. There is no settings file in the project root. Run these in terminal A. If you already have either file, keep it: `cp` would replace it.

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
GEMINI_MODEL=gemini-3.8-flash
```

`GEMINI_API_KEY` is needed only for AI answers (`/api/ask`); search and upload work without it. `GEMINI_MODEL` can be any Gemini text model your key can use; the template currently suggests `gemini-3.8-flash`. **That model has not yet been verified in this project.** Every recorded attempt to use it failed without an answer (see the [test records](docs/evidence/)). First attempt, 26 December 2026: The connection failed. The available evidence does not establish whether the request reached Google's servers. Second attempt, the same day: Google answered with HTTP 503. On 27 December 2026, seven more requests, six of them to this model, also gave no answer: five stopped at the app's time limits and two got HTTP 503. One of them was confirmed to use low thinking, and it stopped at the 30-second limit. The cause is not confirmed (see the [27 December record](docs/evidence/2026-12-27-live-gemini-timeouts/README.md)). The one recorded live answer used a different model setting (see the [test record](docs/evidence/2026-12-26-live-gemini-english-landslide/README.md#which-model-answered)). If you already have a `backend/.env`, change the value there yourself: the template does not update it. `CORS_ORIGINS` must list the exact address the frontend runs on (see the [frontend README](frontend/README.md#ports-and-cors)).

**Frontend** – copy the template to `frontend/.env.local`:

```bash
cp frontend/.env.example frontend/.env.local
```

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_ENABLE_DOCUMENT_UPLOAD=false
```

To load the demonstration documents from the browser (step 6), change the second value to `true` in `frontend/.env.local`. Only do this on your own computer; see [Document uploads](#-document-uploads-and-security).

`VITE_` values are built into the public JavaScript, so never put secrets in them. Keep API keys only in `backend/.env`, and never commit `backend/.env` or `frontend/.env.local` to GitHub (both are ignored by Git).

### 3. Start Qdrant

Terminal A, with Docker Desktop running:

```bash
docker compose up -d qdrant
docker compose ps
curl http://localhost:6333/readyz
```

`STATUS` should say "Up", and the last command should print `all shards are ready`. If it cannot connect, wait a few seconds and run it again.

The dashboard is at http://localhost:6333/dashboard.

- **Your data is kept.** Documents live in the Docker volume `qdrant_storage`, so they survive `docker compose stop`, `docker compose down` and a restart. **`docker compose down -v` deletes them.**
- **You do not create anything by hand.** The first upload creates the collection `safelanka_knowledge` (384 dimensions, cosine similarity) and its `file_hash` index. An existing collection is reused, never recreated.
- Local Qdrant has no password. Use it only on a network you trust.

### 4. Start the Backend

Terminal B, starting from the project root:

```bash
cd backend
python3.12 -m venv venv312
source venv312/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

Leave it running. Check it from terminal A:

```bash
curl http://127.0.0.1:8000/health
```

It should print `{"status":"healthy","application":"SafeLanka AI"}`.

The API documentation is at http://127.0.0.1:8000/docs. Next time, run only the `cd`, `source` and `uvicorn` lines.

**The embedding model** (`intfloat/multilingual-e5-small`, about 490 MB) is downloaded from Hugging Face the first time you upload, search or ask, so that first request can take several minutes. It needs no account and is then kept in `~/.cache/huggingface`. After that, the model is loaded from your computer without contacting Hugging Face. The first request after each backend restart takes longer (about 10 seconds on the test computer) while it loads.

**The page may give up before the first download ends.** The web page waits 60 seconds for a search or an answer, then says "The server took too long to respond. Please try again." (An upload gets 5 minutes and has its own message.) The backend does not stop: it keeps downloading, for up to 10 minutes. Until the download ends, other requests can fail with "The knowledge base is temporarily unavailable." Wait a few minutes, then try again.

Make your first request a search in the Knowledge Library, not a question. The backend also finishes a question that the page has given up on, and that can still send a request to Gemini.

### 5. Start the Frontend

Terminal C, starting from the project root:

```bash
cd frontend
npm ci
npm run dev
```

Open **http://localhost:5173**. The bar at the top of the page should say **Server online** (on a phone it shows only an icon). This means that the backend is running; it does not check Qdrant, the documents or Gemini. Next time, run only `cd frontend` and `npm run dev`.

The browser calls the backend directly at `VITE_API_BASE_URL`; there is no development proxy. The backend accepts only the addresses in `CORS_ORIGINS`, so the frontend must stay on port 5173 unless you add another.

**Which build do I need?**

| Purpose | Command (in `frontend/`) | `VITE_API_BASE_URL` |
| --- | --- | --- |
| Local development and demonstrations | `npm run dev` | `http://127.0.0.1:8000` (the default) |
| Trying an optimised build locally | `npx vite build --mode local-preview`, then `npm run preview` | `http://127.0.0.1:8000`. Opens on port 4173, which you must add to `CORS_ORIGINS`. |
| Public deployment | `npm run build` | Must be a public `https://` address. The build stops otherwise, on purpose. |

You do not need `npm run build` to run the project locally. See the [frontend README](frontend/README.md) for more on ports, CORS and deployment.

### 6. Load the Demonstration Documents

A new knowledge base is empty: until you load documents, every search and question says that there are none. The PDFs are not in this repository because permission to redistribute them has not been confirmed. Download them from their publishers.

| Save as | Publisher and country | Topic | Result after upload |
| --- | --- | --- | --- |
| `nbro-monsoon-landslide-preparedness-en-2021.pdf` | [National Building Research Organisation, **Sri Lanka**](https://www.nbro.gov.lk/images/webnews/ArticleMonsoonPreparednessEnglish.pdf) | Landslides | 7 pages, 24 sections |
| `readygov-flood-info-sheet-en-2024.pdf` | [FEMA / Ready.gov, **United States**](https://www.ready.gov/sites/default/files/2024-11/fema_flood-hazard-info-sheet.pdf) | Floods, emergency supplies | 2 pages, 11 sections |
| `readygov-thunderstorm-lightning-hail-info-sheet-en-2024.pdf` | [FEMA / Ready.gov, **United States**](https://www.ready.gov/sites/default/files/2024-08/ready-gov_thunderstorm_info-sheet.pdf) | Lightning and thunderstorms | 2 pages, 6 sections |
| `readygov-tsunami-info-sheet-en-2024.pdf` | [FEMA / Ready.gov, **United States**](https://www.ready.gov/sites/default/files/2024-08/ready-gov_tsunami_info-sheet.pdf) | Tsunamis | 2 pages, 10 sections |

**Know the limits of these documents:**

- They are for **demonstration only**. Nobody has reviewed or approved them for emergency use through this project.
- **The three FEMA sheets are US guidance, not Sri Lankan official guidance.** They mention services that do not exist in Sri Lanka (such as the Emergency Alert System, NOAA Weather Radio and the FEMA app) and US measurements. Keep `readygov` in the file name: it is what users see as the source.
- The Sri Lankan document is from 2021 and names districts for that year's monsoon.
- They do **not** cover every hazard in Sri Lanka. Cyclones, dengue, drought and extreme heat have no document. FEMA's extreme-heat sheet is left out deliberately: it tells readers to call 9-1-1 and gives Fahrenheit temperatures without saying so.
- All four are in English. Sinhala and Tamil questions search the same English text.

**Prepare the files.** Terminal A, from the project root. `sample_documents/` is ignored by Git, so the PDFs cannot be committed by accident:

```bash
mkdir -p sample_documents
cd sample_documents
curl -fL -C - -o readygov-flood-info-sheet-en-2024.pdf https://www.ready.gov/sites/default/files/2024-11/fema_flood-hazard-info-sheet.pdf
curl -fL -C - -o readygov-thunderstorm-lightning-hail-info-sheet-en-2024.pdf https://www.ready.gov/sites/default/files/2024-08/ready-gov_thunderstorm_info-sheet.pdf
curl -fL -C - -o readygov-tsunami-info-sheet-en-2024.pdf https://www.ready.gov/sites/default/files/2024-08/ready-gov_tsunami_info-sheet.pdf
cd ..
```

If a download stops part-way, run the same line again to continue it. The NBRO website refuses `curl`: open its link in your browser and save the PDF in `sample_documents/` under the name in the table.

**Upload them** in one of two ways:

- **In the browser:** with `VITE_ENABLE_DOCUMENT_UPLOAD=true` in `frontend/.env.local` (restart `npm run dev` after changing it), open http://localhost:5173/documents and upload the files one at a time.
- **In terminal A**, from the project root:

  ```bash
  for pdf in sample_documents/*.pdf; do
    curl -F "file=@${pdf};type=application/pdf" http://127.0.0.1:8000/api/documents/upload
    echo
  done
  ```

Each success says "PDF processed and stored successfully." Uploads must be text-based PDFs (not scans), without a password, up to 15 MB and 300 pages.

**Check what is stored.** Terminal A. With only the four documents loaded, the count is 51:

```bash
curl -X POST http://localhost:6333/collections/safelanka_knowledge/points/count \
  -H 'Content-Type: application/json' -d '{"exact": true}'
```

To list stored documents by file name (reads up to 1,000 sections):

```bash
curl -s -X POST http://localhost:6333/collections/safelanka_knowledge/points/scroll \
  -H 'Content-Type: application/json' -d '{"limit": 1000, "with_payload": ["filename"], "with_vector": false}' \
  | python3.12 -c 'import collections, json, sys; print(*collections.Counter(p["payload"]["filename"] for p in json.load(sys.stdin)["result"]["points"]).items(), sep="\n")'
```

**Duplicates.** Uploading the same file again is refused with "Duplicate document: this PDF has already been uploaded.", even under another name. The check compares exact file contents, so a new edition from the publisher counts as a new document: remove the old one first. Documents stored by an early version of this project, before the check existed, are not recognised either.

**Removing and reloading a document.** The app has no delete button, so this uses Qdrant directly. **It cannot be undone**, so keep the original PDFs. List the stored documents first, then put the exact file name in this command. It removes every stored document with that name:

```bash
curl -X POST 'http://localhost:6333/collections/safelanka_knowledge/points/delete?wait=true' \
  -H 'Content-Type: application/json' \
  -d '{"filter": {"must": [{"key": "filename", "match": {"value": "readygov-flood-info-sheet-en-2024.pdf"}}]}}'
```

List the documents again to confirm, then upload the file as before.

Documents keep the sections made when they were uploaded. The app now makes smaller sections, split at sentences and words. A document stored before that change keeps its old sections, which can start inside a word, until you remove and reload it. If the count above is 38 with only the four documents loaded, they are all from before the change.

### 7. Verification Checklist

- [ ] **Qdrant is running:** `curl http://localhost:6333/readyz` says all shards are ready.
- [ ] **The backend is healthy:** `curl http://127.0.0.1:8000/health` says `healthy`. This does not check Qdrant or the AI provider.
- [ ] **The documents are loaded:** the count above is 51, or more if you added others.
- [ ] **The frontend reaches the backend:** the bar at the top of http://localhost:5173 says "Server online".
- [ ] **English search works:** in the Knowledge Library, `What are the warning signs of a landslide?` lists the NBRO document first.
- [ ] **Sinhala search responds:** `නායයෑමක අනතුරු ඇඟවීමේ සලකුණු මොනවාද?` lists the US flood sheet first and the NBRO document second. This is a known weakness, explained below, not a setup problem.
- [ ] **Tamil search works:** `நிலச்சரிவின் எச்சரிக்கை அறிகுறிகள் என்ன?` lists the NBRO document first.
- [ ] **No secrets are exposed:** `git status` does not list `backend/.env` or `frontend/.env.local`, and no `VITE_` value holds a key.
- [ ] **You know what needs an AI provider:** uploading and searching work without one. The Ask page needs `GEMINI_API_KEY` and `GEMINI_MODEL`; without them it says that the AI service is temporarily unavailable, once documents are loaded.

Search always returns the closest passages, even for a question the documents do not cover, so a result is not proof that the documents answer it.

**Sinhala and Tamil search limits.** Sinhala and Tamil searches are less reliable than English ones. We searched directly with the Ask page's flood, landslide, lightning and tsunami example questions, without translating them. In English, all four listed the correct document first. In Sinhala and Tamil, three did not:

- Sinhala, landslides: the NBRO document came second, after the US flood sheet. The passage that lists the warning signs was not among the five results.
- Sinhala, lightning: the thunderstorm sheet was not among the five results.
- Tamil, lightning: the thunderstorm sheet came third.

These results are for the four documents above and the current section size. The Ask page can use the AI provider to translate a question before searching. That may help, but it does not fix every search. For a demonstration, English is the most reliable. The flood and tsunami examples listed the correct document first in all three languages.

### 8. Troubleshooting

| Problem | What to do |
| --- | --- |
| `Cannot connect to the Docker daemon` | Start Docker Desktop, wait until it is running, and try again. |
| Port 6333 or 8000 is already in use | Find the program with `lsof -nP -iTCP:8000 -sTCP:LISTEN` (or `6333`) and stop it. |
| "The knowledge base is temporarily unavailable." | Qdrant is not running, `QDRANT_URL` in `backend/.env` is wrong, or the embedding model could not be downloaded or is still downloading (see step 4). Terminal B shows whether it failed at `embedding` or `vector_search`. |
| "The server took too long to respond" | The page stopped waiting after 60 seconds, but the backend may still be working. If this is the first use, the embedding model is probably still downloading: wait a few minutes and try again (see step 4). |
| "The knowledge base has no documents yet" | Do step 6. |
| The top bar does not say "Server online", or the browser console shows a CORS error | Check that terminal B is running and that the page is on port 5173. If Vite chose another port, stop the program using 5173 and run `npm run dev -- --port 5173 --strictPort`. |
| "The AI service is temporarily unavailable" on the Ask page | There are two possible causes, and terminal B shows which. If it shows `Gemini API error: code=503`, Google's model is overloaded or down: your settings are not the cause, so try again later. Otherwise, check that `GEMINI_API_KEY` and `GEMINI_MODEL` are set in `backend/.env` and that the model exists (`code=404` means it was not found), then restart the backend. Search keeps working either way. |
| "The AI service took too long to respond" on the Ask page | Gemini did not finish in time. Terminal B shows `code=504` if Google stopped the request, or `Gemini request timed out` if the app's own limit ended it. Try again later. |
| `/documents` shows "Page not found" | Set `VITE_ENABLE_DOCUMENT_UPLOAD=true` in `frontend/.env.local` and restart `npm run dev`. |
| Uploading returns `{"detail":"Not Found"}` | `PUBLIC_DEPLOYMENT` is `true`, which switches uploads off. Set it to `false` for local use. |
| `npm run build` says `VITE_API_BASE_URL` must use `https://` | Expected for a local address. Use `npm run dev`, or the local build command in step 5. |
| Package installation fails, or Python errors mention missing modules | Check that `python --version` says 3.12 in terminal B with `venv312` active. |

To stop: press Ctrl+C in terminals B and C, then run `docker compose stop` in terminal A. Your documents are kept.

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

Each source also has an `origin`: `sri_lanka`, `international`, or `null` when it is not recorded. It says who published the document, not that anyone approved it. Origins are recorded by file name in `backend/app/services/source_origin.py`, so keep the file names from the demo guide.

**Answer safety check.** An answer is withheld (status `insufficient_evidence`) if it contains the US emergency number, a phone number, e-mail address or website that the sources do not support, a high temperature without a unit, or an unsupported claim of official approval. This is a check for recognisable patterns: it cannot tell whether advice is correct or complete.

**When Gemini fails.** The app sends a fixed, safe message and never shows Google's own error text:

| What happened | `/api/ask` returns | The Ask page says |
| --- | --- | --- |
| Google answers 503 (`UNAVAILABLE`): the model is overloaded or down | 503 | "The AI service is temporarily unavailable. Please try again later." |
| Google answers 504 (`DEADLINE_EXCEEDED`): Google ran out of time | 504 | "The AI service took too long to respond. Please try again." |
| The app's own limit is reached: 30 seconds for an answer | 504 | The same as above |
| The key or model is not set, or the model is not found | 503 | "The AI service is temporarily unavailable. Please try again later." |
| The rate limit or quota is reached | 429 | "Too many requests right now. Please wait a moment and try again." |
| Any other Google error, including a rejected key, or no connection to Google | 502 | "The AI service could not complete the request. Please try again." |

The app does not retry automatically. Each time you ask, it sends a new request to Gemini. A Sinhala or Tamil question can use two: a translation for searching (limit 15 seconds), then the answer. If only the translation fails, the app searches with the original question and still tries to answer.

The Ask page itself stops waiting after 60 seconds and says "The server took too long to respond. Please try again."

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

Activate the virtual environment, and install the test tools the first time:

```bash
source venv312/bin/activate
pip install -r requirements-dev.txt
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
npm test
npx tsc -b
npx vite build --mode local-preview
npm run lint
```

In order, these run the tests (Vitest and React Testing Library, with every API call mocked), the type-check, a build for a local backend, and Oxlint. The public build, `npm run build`, needs an `https://` address.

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
| `GEMINI_MODEL` | `gemini-3.8-flash`, or another Gemini model enabled for that key |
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
- The demonstration documents cover only landslides, floods, thunderstorms and tsunamis, and three of the four are US guidance. Other hazards named in this README, such as cyclones and dengue, have no document yet.
- **Only one real AI answer has been verified.** One English question was answered live by Gemini on 26 December 2026. The citation check passed; 9 of its 10 claims were fully supported by the retrieved text and one only partly. See the [test record](docs/evidence/2026-12-26-live-gemini-english-landslide/README.md). That answer did not come from the model the template suggests, `gemini-3.8-flash`: every recorded attempt to use that model failed without an answer. The latest tests, on 27 December 2026, sent seven requests in English, Sinhala and Tamil and got no answer; the cause is [not confirmed](docs/evidence/2026-12-27-live-gemini-timeouts/README.md). Real Sinhala and Tamil answers remain unverified, and all other answer tests use simulated Gemini replies.
- The Sinhala and Tamil interface texts are machine-assisted and have not been reviewed by native speakers. AI answers in Sinhala and Tamil are not reviewed, and may be based on English documents.
- Not deployed yet; the Render, Vercel and Qdrant Cloud settings have not been tested on those services.
- No live weather or disaster warnings (Phase 5D); SafeLanka AI does not issue alerts.
- Answers are returned in full, not streamed (Phase 5G).

## 🔐 Data Sources and Reliability

**What it uses now:** the four demonstration documents described [above](#6-load-the-demonstration-documents). Only one is Sri Lankan.

**What it should use in future:** official Sri Lankan sources, such as those below. The knowledge base holds nothing from these yet:

- [Disaster Management Centre (DMC)](https://www.dmc.gov.lk/)
- [DMC: Mitigation, Research and Development Division](https://www.dmc.gov.lk/index.php?option=com_content&view=article&id=81&Itemid=244&lang=en) (disaster risk reduction)
- [Ministry of Health – Sri Lanka](https://www.health.gov.lk/)
- [Department of Meteorology – Sri Lanka](https://meteo.gov.lk/)
- [National Dengue Control Unit](https://www.dengue.health.gov.lk/)

A real service would need documents chosen and checked together with these organisations.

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

**PyMuPDF has its own license.** The backend uses [PyMuPDF](https://pymupdf.io/licensing) to read PDFs. It is available under the GNU AGPL v3.0 or a separate commercial license from Artifex.

- This project's own license and PyMuPDF's license are separate matters. Choosing a license for this project, such as MIT, does not change or remove PyMuPDF's terms.
- Review the PyMuPDF license that applies to you before you distribute this application or host it publicly. The AGPL includes conditions about source code, also for software that people use over a network.
- This is a student portfolio project. This note is general information, not legal advice.

Other dependencies have their own licenses. The photographs do too: see [image credits](docs/image-credits.md).

---

**SafeLanka AI – Making disaster preparedness knowledge more accessible, one question at a time.** 🇱🇰
