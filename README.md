# SafeLanka AI

**An AI-powered Disaster Preparedness & Emergency Knowledge Assistant for Sri Lanka.**

SafeLanka AI is a full-stack Retrieval-Augmented Generation (RAG) application. It finds relevant passages in disaster-preparedness PDFs, asks Google Gemini to answer using only those passages, and shows which document and page each statement cites. The interface is available in English, Sinhala and Tamil.

> [!IMPORTANT]
> This is an undergraduate portfolio prototype that runs on your own computer. It is not hosted, not an official service and **not a live disaster-alert system**. In an emergency, follow the [Disaster Management Centre](https://www.dmc.gov.lk/) and your local authorities.

**Contents:** [Overview](#overview) · [Screenshots](#screenshots) · [Features](#key-features) · [Architecture](#system-architecture) · [Tech stack](#technology-stack) · [Structure](#repository-structure) · [Getting started](#getting-started) · [API](#api-reference) · [RAG pipeline](#how-the-rag-pipeline-works) · [Languages](#multilingual-support) · [Testing](#testing-and-verification) · [Limitations](#known-limitations) · [Author](#author)

## Overview

**The problem.** Sri Lanka faces floods, landslides, cyclones, tsunamis and lightning. Preparedness advice exists, but it is spread across organisations and long PDF documents, often in a language the reader did not choose.

**Objectives**

- Let people search preparedness documents by meaning, not only by keyword.
- Generate answers only from retrieved evidence, and make every citation checkable.
- Say so when the documents do not cover a question.
- Offer the interface and the question box in English, Sinhala and Tamil.
- Be clear about where guidance comes from and what the system cannot do.

**Who it is for.** People in Sri Lanka who want to prepare *before* an emergency, and developers or interviewers who want to see a tested RAG system from end to end.

**What the prototype does today**

| Part | Status |
| --- | --- |
| Document search | Works locally with the real embedding model and Qdrant. |
| AI answers | Implemented and tested with simulated Gemini replies. **One** real English answer has been recorded. See [Known limitations](#known-limitations). |
| Knowledge base | Four English demonstration documents: one Sri Lankan landslide article and three United States (FEMA) sheets. |

## Screenshots

Taken from the application running locally on 28 December 2026.

### Homepage

![SafeLanka AI homepage with example questions for floods, landslides, lightning and tsunamis](docs/assets/screenshots/01-homepage.png)

### Ask SafeLanka AI

![Ask page with a typed question, a privacy notice and suggested topics](docs/assets/screenshots/02-ask-ai.png)
*The question page explains how a question is used before it is sent. No answer is shown, because no live Gemini request was made for these screenshots.*

### Sinhala and Tamil interface

| Sinhala | Tamil |
| --- | --- |
| ![Homepage in Sinhala](docs/assets/screenshots/03-language-selection.png) | ![Homepage in Tamil](docs/assets/screenshots/03-language-selection-tamil.png) |

*Chosen with the language selector in the top bar. These translations are machine-assisted and have not been reviewed by native speakers.*

### Search results

![Knowledge Library showing ranked passages for a tsunami question](docs/assets/screenshots/04-search-results.png)
*Real passages retrieved from the local Qdrant database.*

### Source references

<img src="docs/assets/screenshots/05-source-references.png" alt="Two search results, each with its document name, page number and origin label" width="620">

*Every search result names its document, page and origin. This is US guidance, so it is labelled as not Sri Lankan.*

### Preparedness Guide

![Preparedness Guide listing what each document covers, by hazard and page](docs/assets/screenshots/06-preparedness-guide.png)

### Knowledge Library

![Knowledge Library with the search form and the list of demonstration documents](docs/assets/screenshots/07-knowledge-library.png)

### About the project

![About page explaining how answers are made and the limits of the project](docs/assets/screenshots/08-about.png)

<sub>Photos: Vyacheslav Argenberg (CC BY 4.0); McKay Savage, dronepicr and Shixart1985 (CC BY 2.0); ABORISADEADETONA (CC0); Kevin Skow, NOAA (public domain). All cropped and resized; see [image credits](docs/image-credits.md). Passages shown: FEMA / Ready.gov.</sub>

## Key features

**Search and answers**

- Semantic search that returns ranked passages with document name, page number and origin.
- Question answering limited to the retrieved evidence, with numbered citations.
- Every `[n]` citation is checked against the sources that were sent; mismatches are reported to the user.
- Fixed, honest responses when there are no documents, no relevant evidence or not enough evidence.
- A safety check that withholds answers with unsupported phone numbers, links or claims of official approval.

**Documents**

- PDF upload with type, size, page-count, encryption and selectable-text checks.
- Duplicate detection by SHA-256. Uploading is hidden by default and meant for local use only.

**Interface**

- Home, Ask, Knowledge Library, Preparedness Guide and About pages in three languages.
- A server-status indicator based on a real health request.
- Loading, cancelled, empty and error states that never show internal error details.
- Light, dark and system themes; responsive layout; keyboard and screen-reader support.

## System architecture

```mermaid
flowchart TD
    U([User]) <--> FE["React frontend<br/>English · Sinhala · Tamil"]

    subgraph API["FastAPI backend"]
        UP["Document processing<br/>PyMuPDF text extraction and cleaning"] --> CH["Text chunking<br/>up to 625 characters"]
        TR["Query translation<br/>Sinhala or Tamil questions only"]
        EM["Multilingual embedding model<br/>multilingual-e5-small, 384 dimensions"]
        RT["Retrieval<br/>closest passages by cosine similarity"]
        PR["Prompt with rules and evidence"]
        CK["Safety check and<br/>citation validation"]
    end

    DB[("Qdrant<br/>vector database")]
    GM["Google Gemini<br/>external service"]

    FE -- "PDF upload (local only)" --> UP
    CH --> EM
    EM -- "passage vectors" --> DB
    FE -- "search" --> EM
    FE -- "ask" --> TR
    TR --> EM
    TR <-. "translation" .-> GM
    EM -- "question vector" --> RT
    RT <--> DB
    RT -- "search results" --> FE
    RT -- "ask" --> PR
    PR --> GM
    GM --> CK
    CK -- "source-referenced answer" --> FE
```

- **Search never uses Gemini.** Only the Ask page does.
- English questions skip the translation step. If translation fails, the original question is used for the search.
- The embedding model runs inside the backend, on the CPU.

## Technology stack

| Technology | Purpose |
| --- | --- |
| Python 3.12, FastAPI, Pydantic | Backend API, request validation and generated API documentation |
| PyMuPDF | Text extraction from PDFs, page by page |
| Sentence Transformers, PyTorch | Runs the embedding model locally |
| `intfloat/multilingual-e5-small` | Turns questions and passages in many languages into comparable vectors |
| Qdrant | Stores vectors with their document details and finds the closest ones |
| Google Gemini (`google-genai`) | Writes answers from the evidence and translates Sinhala and Tamil questions for searching |
| React 19, TypeScript, Vite | Frontend application, type checking and build |
| Tailwind CSS, React Router, Axios | Styling, page navigation and API requests |
| Docker Compose | Runs Qdrant locally |
| Pytest; Vitest and React Testing Library; Oxlint | Backend tests; frontend tests; linting |

## Repository structure

```text
SafeLanka-AI/
├── backend/
│   ├── app/
│   │   ├── api/            # Endpoints, error responses
│   │   ├── core/           # Settings, rate limiting
│   │   ├── database/       # Qdrant connection
│   │   ├── eval/           # Offline retrieval evaluation
│   │   ├── services/       # PDF, chunking, embeddings, retrieval, prompt, Gemini, citations, safety
│   │   └── main.py         # Application entry point
│   ├── eval/               # Evaluation scripts and public question sets (no PDFs)
│   ├── scripts/            # Production build check
│   ├── tests/              # Pytest suite and mutation checks
│   ├── .env.example        # Backend settings template
│   ├── Dockerfile          # Production image (not published)
│   └── requirements*.txt   # Local, development and production packages
├── frontend/
│   ├── src/
│   │   ├── api/            # API client and safe error messages
│   │   ├── components/     # Layout, ask, search, documents and shared UI
│   │   ├── hooks/          # Cancellable requests, focus handling
│   │   ├── i18n/           # English, Sinhala and Tamil texts
│   │   ├── lib/            # Citations, validation, document catalogue
│   │   └── pages/          # One file per page
│   ├── .env.example        # Frontend settings template
│   └── README.md           # Frontend guide
├── docs/                   # Guides, evaluation, test records and screenshots
└── docker-compose.yml      # Local Qdrant
```

## Prerequisites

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

## Getting Started

This guide takes you from an empty folder to a working local demonstration. Everything runs on your own computer; no cloud account is needed. **Asking questions** also needs a configured AI provider, but uploading and searching documents do not.

The commands are for macOS and Linux and were tested on macOS. On Windows, use WSL (not tested).

You will use three terminals. Each step says which one:

| Terminal | Folder | Used for |
| --- | --- | --- |
| **A** | `SafeLanka-AI` (project root) | Setup, Qdrant, loading documents and checks |
| **B** | `SafeLanka-AI/backend` | The backend server (stays running) |
| **C** | `SafeLanka-AI/frontend` | The frontend server (stays running) |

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

`GEMINI_API_KEY` is needed only for AI answers (`/api/ask`); search and upload work without it. `GEMINI_MODEL` can be any Gemini text model your key can use; the template currently suggests `gemini-3.8-flash`. **No answer from that model has been recorded in this project yet**; see [Known limitations](#known-limitations). If you already have a `backend/.env`, change the value there yourself: the template does not update it. `CORS_ORIGINS` must list the exact address the frontend runs on (see the [frontend README](frontend/README.md#ports-and-cors)).

**Frontend** – copy the template to `frontend/.env.local`:

```bash
cp frontend/.env.example frontend/.env.local
```

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_ENABLE_DOCUMENT_UPLOAD=false
```

To load the demonstration documents from the browser (step 6), change the second value to `true` in `frontend/.env.local`. Only do this on your own computer; see [Document uploads](#document-uploads-and-security).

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

**Then check your setup.** The [local demonstration guide](docs/local-demo-guide.md) has a [verification checklist](docs/local-demo-guide.md#verification-checklist), commands to [list or remove documents](docs/local-demo-guide.md#managing-the-stored-documents) and [troubleshooting](docs/local-demo-guide.md#troubleshooting).

To stop, press Ctrl+C in terminals B and C, then run `docker compose stop` in terminal A. Your documents are kept.

## API reference

Interactive documentation is at http://127.0.0.1:8000/docs while the backend is running.

| Method | Endpoint | Purpose |
| --- | --- | --- |
| GET | `/` | Welcome message |
| GET | `/health` | Shows that the server is running. It does not check Qdrant or Gemini. |
| POST | `/api/search` | Returns the closest passages. Does not use Gemini. |
| POST | `/api/ask` | Answers a question with cited sources, using Gemini |
| POST | `/api/documents/upload` | Processes and stores a PDF (form field `file`). No authentication. |
| POST | `/api/ai/test` | Diagnostic: sends a prompt straight to Gemini. Not used by the frontend. |

The last two are switched off when `PUBLIC_DEPLOYMENT=true`.

**Search**

```bash
curl -X POST http://127.0.0.1:8000/api/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "What should I do if a tsunami warning is issued?", "top_k": 3}'
```

`query` allows up to 1,000 characters and `top_k` is 1 to 10 (default 5). Each result has `text`, `filename`, `page_number`, `document_id`, `chunk_id`, `score` (cosine similarity) and `origin`.

**Ask** (sends a request to Gemini)

```bash
curl -X POST http://127.0.0.1:8000/api/ask \
  -H 'Content-Type: application/json' \
  -d '{"question": "How should I prepare for a flood?", "language": "en"}'
```

`language` is optional: `en`, `si` or `ta`. The response includes `answer`, `status`, `sources` and `citation_status`. `status` is `answered`, `no_documents`, `no_relevant_evidence`, `evidence_too_large` or `insufficient_evidence`.

`origin` is `sri_lanka`, `international` or `null` when it is not recorded. It says who published a document, not that anyone approved it. It is looked up by file name, so keep the names from step 6.

<details>
<summary>What users see when Gemini fails</summary>

| What happened | `/api/ask` returns | The Ask page says |
| --- | --- | --- |
| Google answers 503 (`UNAVAILABLE`): the model is overloaded or down | 503 | "The AI service is temporarily unavailable. Please try again later." |
| Google answers 504 (`DEADLINE_EXCEEDED`): Google ran out of time | 504 | "The AI service took too long to respond. Please try again." |
| The app's own limit is reached: 30 seconds for an answer | 504 | The same as above |
| The key or model is not set, or the model is not found | 503 | "The AI service is temporarily unavailable. Please try again later." |
| The rate limit or quota is reached | 429 | "Too many requests right now. Please wait a moment and try again." |
| Any other Google error, including a rejected key, or no connection to Google | 502 | "The AI service could not complete the request. Please try again." |

The app does not retry automatically, and Google's own error text is never shown.

</details>

## How the RAG pipeline works

**Adding a document**

1. **Ingestion.** The backend checks the PDF and rejects files that are too large, encrypted, scanned or already stored.
2. **Text extraction.** PyMuPDF reads each page separately, so page numbers are kept. The text is then cleaned.
3. **Chunking.** Each page is split into passages of up to 625 characters. Splits prefer sentence ends and never cut a word. Neighbouring passages can share up to 120 characters. An [offline evaluation](docs/retrieval-evaluation-m4.md) led to this size.
4. **Embeddings.** The E5 model turns each passage into 384 numbers that represent its meaning.
5. **Vector storage.** Qdrant stores the vector with the text, file name and page number.

**Answering a question**

1. **Similarity search.** The question is embedded by the same model, and Qdrant returns the passages with the highest cosine similarity (five by default). A Sinhala or Tamil question is first translated to English, for searching only.
2. **Context retrieval.** The passages are numbered and placed in the prompt as data, separate from the system rules. This limits instructions hidden in a document or question.
3. **Answer generation.** Gemini is told to use only those passages, to cite them as `[1]`, `[2]`, and to reply `NOT_FOUND` when they are not enough.
4. **Safety check.** The backend withholds an answer that matches known unsafe patterns, such as a phone number that is not in the evidence.
5. **Source references.** Each citation is compared with the passages actually sent. The page links valid ones to their sources and warns about the rest.

A valid citation shows where a statement came from. It does not prove that the statement is correct.

## Multilingual support

| | English | Sinhala | Tamil |
| --- | --- | --- | --- |
| Interface | Yes | Yes, machine-assisted | Yes, machine-assisted |
| Questions | Yes | Yes | Yes |
| Search quality | Most reliable | Weaker | Weaker |
| Real AI answer verified | One | None | None |

> **The Sinhala and Tamil translations are machine-assisted.** They still need review by native speakers and disaster specialists. The interface says so whenever either language is selected. Terms to check are in the [translation review list](docs/translation-review.md).

- **The documents are in English.** Sinhala and Tamil searches compare the question with English text and can rank the right passage lower or miss it. In the offline evaluation, the passage holding the answer was in the top five for 93% of English questions, 78% of Sinhala and 73% of Tamil. The Sinhala and Tamil test questions are unreviewed drafts.
- **The Ask page can translate a question before searching.** That needs Gemini, and its effect has not been verified with successful live answers. The Knowledge Library searches with the text as typed.
- **AI answers in Sinhala and Tamil** are requested in that language but are not reviewed.

## Testing and verification

Results on 28 December 2026 (macOS, Python 3.12, Node.js 24):

| Check | Command | Result |
| --- | --- | --- |
| Backend tests | `python -m pytest tests/` | 1,785 passed, 1 expected failure |
| Real embedding model | `python -m pytest -m embedding_model` | 9 passed |
| Frontend tests | `npm test` | 945 passed |
| Type check | `npx tsc -b` | No errors |
| Lint | `npm run lint` | No findings |
| Local build | `npx vite build --mode local-preview` | Succeeded |
| Production build | `npm run build` with an `https://` `VITE_API_BASE_URL` | Succeeded |

- **Run backend commands** from `backend/` with `venv312` active, after `pip install -r requirements-dev.txt`. Run frontend commands from `frontend/`.
- **The automated tests never call Gemini or a real Qdrant server.** The embedding tests need the model already on your computer.
- **The expected failure** is a documentation gap: the API docs describe only one of the two error formats the upload endpoint can return with status 422.
- **Browser check.** In Chrome, seven routes were opened in all three languages at 1440, 768 and 360 pixels wide, with no horizontal overflow or console errors. Navigation, search, keyboard use and the error states were also checked against the local backend and real Qdrant data.
- **Not verified in that session:** a live Gemini answer. The Gemini key was deliberately left empty.

**Retrieval evaluation.** The [evaluation report](docs/retrieval-evaluation-m4.md) covers 171 questions and explains how to reproduce it. It needs your own copies of the PDFs. From `backend/`:

```bash
python eval/compare_chunking.py --output eval/reports/NEW-NAME.json
```

**Mutation checks** break the code on purpose and confirm that a test notices. See [their guide](backend/tests/mutation_checks/README.md).

## Known limitations

**Safety and content**

- It is a knowledge-assistance prototype. It has no real-time weather, river or disaster monitoring, and does not issue alerts.
- It does not replace official emergency instructions, and no disaster specialist has reviewed it.
- The demonstration set covers landslides, floods, thunderstorms and tsunamis only. There is nothing on cyclones, dengue, drought or extreme heat.
- Only the landslide article is Sri Lankan. The other three documents are US guidance and mention services that do not exist in Sri Lanka.
- Permission to redistribute the NBRO article is not confirmed. The PDFs are not in this repository, and no NBRO passages or answers based on them are published here.
- Sinhala and Tamil text and answers need specialist review.

**AI answers**

- Live answers depend on your API key, quota and Google's service.
- **Only one live answer has been recorded:** an English question on 26 December 2026. All its citations matched their sources; 9 of its 10 claims were fully supported and one partly ([record](docs/evidence/2026-12-26-live-gemini-english-landslide/README.md)). It used a different model setting from the one in the template.
- Every recorded request to the suggested model, `gemini-3.8-flash`, failed or timed out. The cause is [not confirmed](docs/evidence/2026-12-27-live-gemini-timeouts/README.md).
- Answers can be wrong or incomplete even when their citations match.

**Technical**

- Search always returns the closest passages, even when the documents do not cover the question.
- There is no sign-in, and no page to list or delete stored documents.
- Scanned PDFs are not supported, and answers are not streamed.
- The first search after a restart is slower while the embedding model loads.
- The application has not been deployed.

### Document uploads and security

The upload endpoint has **no authentication**: anyone who can reach the backend can add documents. `VITE_ENABLE_DOCUMENT_UPLOAD` only hides the page; it is not a security control. Keep uploads on your own computer. With `PUBLIC_DEPLOYMENT=true`, the backend does not offer the upload endpoint at all.

### Public Deployment Settings

The project is **not hosted**. The settings that the code supports, and an untested deployment plan, are in the [deployment notes](docs/deployment.md).

## Future improvements

None of these exist yet:

- Native-speaker and disaster-specialist review of the Sinhala and Tamil text.
- More Sri Lankan documents, chosen with the responsible organisations and used with permission.
- Hybrid search and reranking, especially for Sinhala and Tamil questions.
- Better detection of questions that the documents cannot answer.
- Sign-in and permissions, followed by document management.
- OCR for scanned PDFs, and streamed answers.
- Live weather and warning information from official sources.

## More documentation

- [Local demonstration guide](docs/local-demo-guide.md): checks, document management and troubleshooting
- [Frontend guide](frontend/README.md): configuration, ports, behaviour and testing
- [Retrieval evaluation](docs/retrieval-evaluation-m4.md) and [live Gemini test records](docs/evidence/)
- [Translation review list](docs/translation-review.md) and [image credits](docs/image-credits.md)
- [Deployment notes](docs/deployment.md) (not deployed)

## Author

**Nethuli Dhanapala**
AI undergraduate · GitHub: [@nethuli-dev](https://github.com/nethuli-dev)

SafeLanka AI is an undergraduate AI and software engineering portfolio project.

## License

This project is currently under development. A license will be added when the project licensing is finalized.

**PyMuPDF has its own license.** The backend uses [PyMuPDF](https://pymupdf.io/licensing) to read PDFs. It is available under the GNU AGPL v3.0 or a separate commercial license from Artifex.

- This project's own license and PyMuPDF's license are separate matters. Choosing a license for this project, such as MIT, does not change or remove PyMuPDF's terms.
- Review the PyMuPDF license that applies to you before you distribute this application or host it publicly. The AGPL includes conditions about source code, also for software that people use over a network.
- This is a student portfolio project. This note is general information, not legal advice.

Other dependencies have their own licenses, and so do the photographs: see [image credits](docs/image-credits.md).

## Disclaimer

SafeLanka AI is an educational project. It is not affiliated with or endorsed by the Government of Sri Lanka, the Disaster Management Centre, NBRO or FEMA. Its answers are AI-generated, may be wrong or incomplete, and are not official warnings, emergency instructions or medical advice.

**In an emergency, always follow official instructions from the [Disaster Management Centre](https://www.dmc.gov.lk/), the [Department of Meteorology](https://meteo.gov.lk/), the emergency services and your local authorities.**
