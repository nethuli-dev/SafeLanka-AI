# Setup guide

The full instructions for running SafeLanka AI on your own computer. For a short version, see the [README](../README.md#getting-started). To check your setup, manage documents or solve a problem, see the [local demonstration guide](local-demo-guide.md).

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

`GEMINI_API_KEY` is needed only for AI answers (`/api/ask`); search and upload work without it. `GEMINI_MODEL` can be any Gemini text model your key can use; the template currently suggests `gemini-3.8-flash`. **No answer from that model has been recorded in this project yet**; see [Known limitations](technical-details.md#known-limitations). If you already have a `backend/.env`, change the value there yourself: the template does not update it. `CORS_ORIGINS` must list the exact address the frontend runs on (see the [frontend README](../frontend/README.md#ports-and-cors)).

**Frontend** – copy the template to `frontend/.env.local`:

```bash
cp frontend/.env.example frontend/.env.local
```

```env
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_ENABLE_DOCUMENT_UPLOAD=false
```

To load the demonstration documents from the browser (step 6), change the second value to `true` in `frontend/.env.local`. Only do this on your own computer; see [Document uploads](technical-details.md#document-uploads-and-security).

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

You do not need `npm run build` to run the project locally. See the [frontend README](../frontend/README.md) for more on ports, CORS and deployment.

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

**Then check your setup.** The [local demonstration guide](local-demo-guide.md) has a [verification checklist](local-demo-guide.md#verification-checklist), commands to [list or remove documents](local-demo-guide.md#managing-the-stored-documents) and [troubleshooting](local-demo-guide.md#troubleshooting).

To stop, press Ctrl+C in terminals B and C, then run `docker compose stop` in terminal A. Your documents are kept.
