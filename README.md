# SafeLanka AI

**Clear, easy-to-find disaster-preparedness information for Sri Lanka.**

SafeLanka AI is a web application that helps people find disaster-preparedness information. You can search a collection of documents or ask a question in your own words. The app then gives an AI-generated answer and shows which documents and pages it came from.

> **Please note:** SafeLanka AI is not an official service and does not send disaster alerts. In an emergency, follow the [Disaster Management Centre](https://www.dmc.gov.lk/) and your local authorities.

**Jump to:** [Features](#features) · [Screenshots](#screenshots) · [Architecture](#system-architecture) · [Getting started](#getting-started) · [API](#api-reference) · [Testing](#testing-and-verification)

## About the project

Sri Lanka faces natural hazards such as floods, landslides, lightning and tsunamis. Useful advice on preparing for them exists, but it is spread across different organisations and long documents. Finding the right part quickly can be difficult, and many people would rather ask a question than read through a long PDF.

SafeLanka AI was developed to make this easier. It brings preparedness documents together in one place, finds the parts that match your question, and always shows the source so that you can check it yourself.

## Features

- **Ask a question:** get an AI-generated answer based on information found in the documents.
- **Search by meaning:** find relevant passages even when your words differ from the document's.
- **See the sources:** every source is listed with its document name and page number.
- **Three languages:** use the interface in English, Sinhala or Tamil. The Sinhala and Tamil text is machine-assisted and has not yet been reviewed by native-speaking specialists.
- **Browse by hazard:** see what the documents say about floods, landslides, lightning and tsunamis.
- **Works on any screen:** a responsive design for phones, tablets and computers.
- **Light and dark themes.**

## Screenshots

<table>
  <tr>
    <td width="50%" valign="top"><img src="docs/assets/screenshots/02-ask-ai.png" alt="Ask page with a typed question and suggested topics"><br><sub><b>Ask a question</b> in your own words</sub></td>
    <td width="50%" valign="top"><img src="docs/assets/screenshots/04-search-results.png" alt="Search results listing passages for a tsunami question"><br><sub><b>Search results</b> from the documents</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/assets/screenshots/03-language-selection.png" alt="Homepage in Sinhala"><br><sub><b>Sinhala</b> homepage</sub></td>
    <td valign="top"><img src="docs/assets/screenshots/03-language-selection-tamil.png" alt="Homepage in Tamil"><br><sub><b>Tamil</b> homepage</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/assets/screenshots/06-preparedness-guide.png" alt="Preparedness Guide listing what each document covers"><br><sub><b>Preparedness Guide</b>, organised by hazard</sub></td>
    <td valign="top"><img src="docs/assets/screenshots/05-source-references.png" alt="Two search results, each with its document name, page number and origin"><br><sub><b>Source references</b> with document name and page</sub></td>
  </tr>
  <tr>
    <td valign="top"><img src="docs/assets/screenshots/01-homepage.png" alt="Homepage with topics for floods, landslides, lightning and tsunamis"><br><sub><b>Homepage</b> with common topics</sub></td>
    <td valign="top"><img src="docs/assets/screenshots/07-knowledge-library.png" alt="Knowledge Library with a search form and a list of documents"><br><sub><b>Knowledge Library</b> with the original documents</sub></td>
  </tr>
</table>

<sub>Homepage photos: Vyacheslav Argenberg (CC BY 4.0); McKay Savage, dronepicr and Shixart1985 (CC BY 2.0); ABORISADEADETONA (CC0); Kevin Skow, NOAA (public domain). Cropped and resized; see [image credits](docs/image-credits.md). Document text shown: FEMA / Ready.gov.</sub>

## System architecture

```mermaid
flowchart TD
    U([User]) <--> FE["React frontend"]
    FE -- "question or search" --> BE["FastAPI backend"]
    BE --> QE["Embedding model<br/>turns the question into numbers"]
    QE --> DB[("Qdrant<br/>vector database")]
    DB --> PS["Relevant document passages"]
    PS -- "search results" --> FE
    PS -- "question and passages" --> GM["Google Gemini"]
    GM --> AN["Answer with source references<br/>checked by the backend"]
    AN --> FE

    subgraph ADD["Adding a document"]
        direction LR
        PDF["PDF upload"] --> TX["Text extraction"] --> CH["Text chunking"] --> EM["Embedding model"]
    end
    EM -- "stored passages" --> DB
```

- **Frontend:** the website people see and use.
- **Backend:** receives each request, runs the steps in order and checks the citations in each answer.
- **Embedding model:** turns text into numbers that represent its meaning. It runs on the same computer as the backend.
- **Qdrant:** stores the document passages and finds the ones closest in meaning to a question.
- **Google Gemini:** writes the answer from those passages. It also translates Sinhala and Tamil questions into English for the document search on the Ask page. Searching in the Knowledge Library never uses Gemini.

More detail is in the [technical details](docs/technical-details.md).

## Technology stack

| Technology | Purpose |
| --- | --- |
| Python and FastAPI | Backend server and API |
| React and TypeScript | Website |
| Tailwind CSS | Design and layout |
| PyMuPDF | Reads text from PDF files |
| Sentence Transformers | Runs the embedding model |
| multilingual-e5-small | The embedding model; supports many languages |
| Qdrant | Stores and searches the document passages |
| Google Gemini | Writes answers and translates questions |
| Docker | Runs Qdrant on your computer |

## Repository structure

```text
SafeLanka-AI/
├── backend/              Server, written in Python
│   ├── app/              Application code: API, search, AI answers
│   └── tests/            Backend tests
├── frontend/             Website, written in React
│   └── src/              Pages, components, translations and tests
├── docs/                 Guides and screenshots
└── docker-compose.yml    Starts the Qdrant database
```

## Prerequisites

- **[Python 3.12](https://www.python.org/downloads/)**
- **[Node.js](https://nodejs.org/) 24**, or 22.22 or later in version 22. It includes **npm**.
- **[Docker Desktop](https://www.docker.com/products/docker-desktop/)**, open and running
- **[Git](https://git-scm.com/downloads)**
- **Internet access** and about 3 GB of free disk space, for packages, Qdrant and the embedding model

## Getting started

SafeLanka AI is not hosted online. It runs on your own computer, using **two terminal windows** that stay open: one for the backend and one for the frontend.

Choose your system: [Windows](#a-windows) or [macOS](#b-macos). Then [add documents](#add-documents). The project was developed and tested on macOS; the Windows steps have not been tested yet.

### A. Windows

Use **PowerShell**.

**1. Download the project.** This creates the project folder, `SafeLanka-AI`.

```powershell
git clone https://github.com/nethuli-dev/SafeLanka-AI.git
cd SafeLanka-AI
```

**2. Create the settings files and start Qdrant.** Stay in the project folder.

```powershell
Copy-Item backend\.env.example backend\.env
Copy-Item frontend\.env.example frontend\.env.local
docker compose up -d qdrant
```

**3. Start the backend.** The first line allows scripts in this window only, so that the virtual environment can be activated.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
cd backend
py -3.12 -m venv venv312
.\venv312\Scripts\Activate.ps1
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

**4. Start the frontend.** Leave the first window open. Open a **second** PowerShell window, go to the project folder, then run:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy RemoteSigned
cd frontend
npm ci
npm run dev
```

**5. Open http://localhost:5173.** The top of the page should say "Server online".

### B. macOS

Use **Terminal**.

**1. Download the project.** This creates the project folder, `SafeLanka-AI`.

```bash
git clone https://github.com/nethuli-dev/SafeLanka-AI.git
cd SafeLanka-AI
```

**2. Create the settings files and start Qdrant.** Stay in the project folder.

```bash
cp backend/.env.example backend/.env
cp frontend/.env.example frontend/.env.local
docker compose up -d qdrant
```

**3. Start the backend.**

```bash
cd backend
python3.12 -m venv venv312
source venv312/bin/activate
pip install -r requirements.txt
python -m uvicorn app.main:app --reload
```

**4. Start the frontend.** Leave the first window open. Open a **second** Terminal window, go to the project folder, then run:

```bash
cd frontend
npm ci
npm run dev
```

**5. Open http://localhost:5173.** The top of the page should say "Server online".

### Add documents

The document collection starts **empty**, so searches find nothing until you add some PDFs.

1. Open `frontend/.env.local` in a text editor, change `VITE_ENABLE_DOCUMENT_UPLOAD` to `true`, and save.
2. In the frontend window, press Ctrl+C and run `npm run dev` again.
3. Download the PDFs and give them the exact file names listed in the [setup guide](docs/setup-guide.md#6-load-the-demonstration-documents). The app uses these names to show where a document comes from.
4. Open http://localhost:5173/documents and upload them one at a time.

The demonstration set has four English documents. **Only the landslide document is from Sri Lanka** (National Building Research Organisation). The flood, thunderstorm and tsunami documents are from the United States (FEMA / Ready.gov). They are not official Sri Lankan guidance, and some services they mention do not exist in Sri Lanka.

Your first upload or search downloads the embedding model (about 490 MB), so it can take several minutes.

### Turn on AI answers (optional)

Searching works without an AI key. To ask questions, you need a Google Gemini API key:

1. Open `backend/.env` and set `GEMINI_API_KEY` to your key.
2. Check `GEMINI_MODEL`. The default model did not return an answer in our tests; `gemini-3.5-flash-lite` did.
3. In the backend window, press Ctrl+C and run the `uvicorn` command again.

**Keep your key only in `backend/.env`.** Never put it in `frontend/.env.local`, because those settings become part of the public website code.

**Need more help?** The [setup guide](docs/setup-guide.md) explains each step in detail, with commands for macOS and Linux. The [local demonstration guide](docs/local-demo-guide.md#troubleshooting) covers common problems.

## API reference

With the backend running, you can view and try every endpoint at **http://127.0.0.1:8000/docs**.

| Method | Endpoint | What it does |
| --- | --- | --- |
| GET | `/` | Returns a welcome message. |
| GET | `/health` | Confirms that the backend is running. |
| POST | `/api/search` | Finds the document passages closest to a search. |
| POST | `/api/ask` | Answers a question using Gemini, with sources. |
| POST | `/api/documents/upload` | Adds a PDF to the document collection. For local use only: it has no sign-in. |
| POST | `/api/ai/test` | Sends a test message to Gemini. Not used by the website. |

These examples are for macOS. On Windows, the page above is the easiest way to try them.

**Search**

```bash
curl -X POST http://127.0.0.1:8000/api/search \
  -H 'Content-Type: application/json' \
  -d '{"query": "What should I do if a tsunami warning is issued?", "top_k": 3}'
```

Returns up to `top_k` results (1 to 10), each with its text, file name, page number and similarity score.

**Ask a question** (uses your Gemini key)

```bash
curl -X POST http://127.0.0.1:8000/api/ask \
  -H 'Content-Type: application/json' \
  -d '{"question": "How should I prepare for a flood?", "language": "en"}'
```

Returns the answer, its status, its sources and the result of the citation check. `language` can be `en`, `si` or `ta`.

## How the RAG pipeline works

RAG stands for *retrieval-augmented generation*. In simple terms, the app first finds relevant information, then asks AI to write an answer from it.

**When a document is added**

1. **Document upload:** the app accepts a PDF.
2. **Text extraction:** it reads the text from each page.
3. **Text splitting:** it divides the text into short passages.
4. **Embeddings:** the embedding model turns each passage into numbers that represent its meaning.
5. **Storage:** Qdrant stores the passages with these numbers.

**When someone asks a question**

6. **Retrieval:** the app finds the passages closest in meaning to the question.
7. **Answer generation:** Gemini writes an answer using those passages.
8. **Citations:** the answer refers to the documents and pages it used, and the app checks that each reference matches a passage it found.

If the documents do not cover a question, the app is designed to say so instead of guessing. A matching reference shows where a statement came from; it does not prove that the statement is correct.

## Testing and verification

Latest automated results, from 29 December 2026 on macOS:

| Check | Result |
| --- | --- |
| Backend tests | 1,785 passed, 1 expected failure |
| Embedding model tests | 9 passed |
| Frontend tests | 945 passed |
| TypeScript check | No errors |
| Lint check | No problems found |
| Production build | Successful |

**These tests do not call Google Gemini.** They use simulated replies. Real AI answers have been checked only a few times: four have been recorded, two in English, one in Sinhala and one in Tamil. Other attempts failed or timed out, so AI answers may not always be available. See the [test details](docs/technical-details.md#testing-and-verification).

## Future improvements

These are ideas for later. None of them exist yet.

- **Expert review** of the Sinhala and Tamil text by native speakers and disaster specialists.
- **More Sri Lankan documents**, chosen with the responsible organisations and used with permission.
- **Better search**, especially for Sinhala and Tamil questions, by combining meaning with exact words and improving the order of results.
- **Better detection** of questions that the documents cannot answer.
- **Sign-in and permissions**, followed by tools to manage documents.
- **Scanned PDF support**, and answers that appear as they are written.
- **Live weather and warning information** from official sources.

## Author

**Nethuli Dhanapala**

AI Enthusiast

## License

The license for this project has not been finalized yet.

The software and images it uses have their own licenses. In particular, **PyMuPDF** is available under the GNU AGPL v3.0 or a commercial license. Review its terms before you share this application or host it publicly. See [third-party licenses](docs/technical-details.md#third-party-licenses).

## Disclaimer

SafeLanka AI is not an official government service, and it is not connected to or endorsed by any organisation whose documents it uses. It does not provide real-time disaster alerts. AI-generated information may be wrong or incomplete.

**In an emergency, always follow official instructions** from the [Disaster Management Centre](https://www.dmc.gov.lk/), the [Department of Meteorology](https://meteo.gov.lk/) and your local authorities.
