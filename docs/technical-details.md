# Technical details

How SafeLanka AI is built, tested and limited. For an introduction, see the [README](../README.md). For installation, see the [setup guide](setup-guide.md).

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
├── docs/                   # Guides, evaluation, test records, screenshots
└── docker-compose.yml      # Local Qdrant
```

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

`origin` is `sri_lanka`, `international` or `null` when it is not recorded. It says who published a document, not that anyone approved it. It is looked up by file name, so keep the names from [step 6 of the setup guide](setup-guide.md#6-load-the-demonstration-documents).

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
3. **Chunking.** Each page is split into passages of up to 625 characters. Splits prefer sentence ends and never cut a word. Neighbouring passages can share up to 120 characters. An [offline evaluation](retrieval-evaluation-m4.md) led to this size.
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

> **The Sinhala and Tamil translations are machine-assisted.** They still need review by native speakers and disaster specialists. The interface says so whenever either language is selected. Terms to check are in the [translation review list](translation-review.md).

- **The documents are in English.** Sinhala and Tamil searches compare the question with English text and can rank the right passage lower or miss it. In the offline evaluation, the passage holding the answer was in the top five for 93% of English questions, 78% of Sinhala and 73% of Tamil. The Sinhala and Tamil test questions are unreviewed drafts.
- **The Ask page can translate a question before searching.** That needs Gemini, and it worked in the two live Sinhala and Tamil questions recorded on 29 December 2026. Its effect on search quality has not been measured. The Knowledge Library searches with the text as typed.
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

**Retrieval evaluation.** The [evaluation report](retrieval-evaluation-m4.md) covers 171 questions and explains how to reproduce it. It needs your own copies of the PDFs. From `backend/`:

```bash
python eval/compare_chunking.py --output eval/reports/NEW-NAME.json
```

**Mutation checks** break the code on purpose and confirm that a test notices. See [their guide](../backend/tests/mutation_checks/README.md).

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
- **Only four live answers have been recorded.** One was checked in detail: an English question on 26 December 2026. All its citations matched their sources; 9 of its 10 claims were fully supported and one partly ([record](evidence/2026-12-26-live-gemini-english-landslide/README.md)). It used a different model setting from the one in the template.
- The other three answer one flood question in English, Sinhala and Tamil, recorded on 29 December 2026 with `gemini-3.5-flash-lite`. All their citations matched retrieved passages. Their content was not scored, and no native-speaking specialist has reviewed the Sinhala and Tamil. The Tamil answer mixes some tsunami advice into its flood advice.
- Every recorded request to the suggested model, `gemini-3.8-flash`, failed or timed out. The cause is [not confirmed](evidence/2026-12-27-live-gemini-timeouts/README.md).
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

The project is **not hosted**. The settings that the code supports, and an untested deployment plan, are in the [deployment notes](deployment.md).

## Future improvements

None of these exist yet:

- Native-speaker and disaster-specialist review of the Sinhala and Tamil text.
- More Sri Lankan documents, chosen with the responsible organisations and used with permission.
- Hybrid search and reranking, especially for Sinhala and Tamil questions.
- Better detection of questions that the documents cannot answer.
- Sign-in and permissions, followed by document management.
- OCR for scanned PDFs, and streamed answers.
- Live weather and warning information from official sources.

## Third-party licenses

**PyMuPDF.** The backend uses [PyMuPDF](https://pymupdf.io/licensing) to read PDFs. It is available under the GNU AGPL v3.0 or a separate commercial license from Artifex.

- This project's own license and PyMuPDF's license are separate matters. Choosing a license for this project, such as MIT, does not change or remove PyMuPDF's terms.
- Review the PyMuPDF license that applies to you before you distribute this application or host it publicly. The AGPL includes conditions about source code, also for software that people use over a network.
- This note is general information, not legal advice.

Other dependencies have their own licenses, and so do the photographs: see [image credits](image-credits.md).
