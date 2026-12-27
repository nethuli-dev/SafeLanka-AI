# SafeLanka AI – Frontend

The web interface for SafeLanka AI: a React + TypeScript single-page application built with Vite and Tailwind CSS. It talks to the FastAPI backend in `../backend`.

| Page | Path | What it does |
| --- | --- | --- |
| Home | `/` | What the assistant is for, a link to ask a question, and example questions that open in the question box. |
| Ask SafeLanka AI | `/ask` | Ask a question; shows the AI-generated answer, its citation check and source cards (`POST /api/ask`). |
| Knowledge Library | `/search` | Finds matching passages in the uploaded documents, in ranked order (`POST /api/search`). Also lists the four demonstration documents; that list is fixed (`src/lib/documentCatalogue.ts`), because the backend cannot list what is loaded. |
| Documents | `/documents` | Uploads a PDF to the knowledge base (`POST /api/documents/upload`). **Hidden unless enabled**: see [Document uploads](#document-uploads). |
| Preparedness Guide | `/guide` | For each hazard: what the demonstration documents cover, on which page, and who published them. It gives no advice of its own. |
| About the Project | `/about` | How answers are made, the technology and the limits. |

The top bar shows whether the backend answers `GET /health`. That only means the server is running; it does not check the knowledge base or the AI service.

## Requirements

- Node.js 22.22 or later 22.x, or Node.js 24 (`engines` in `package.json`: React Router needs 22.22 or later, and Vitest supports 22 and 24). The project is developed on Node.js 24.
- The backend running locally (see "Getting Started" in the [root README](../README.md)).

## Setup and scripts

```bash
cd frontend
npm ci
npm run dev
```

| Command | What it does |
| --- | --- |
| `npm ci` | Installs the exact versions in `package-lock.json` |
| `npm run dev` | Development server: http://localhost:5173 |
| `npm test` | Unit and component tests (Vitest, jsdom); every API call is mocked |
| `npm run build` | Type-check and public production build into `dist/`; needs an `https://` `VITE_API_BASE_URL` (see below) |
| `npm run lint` | Oxlint |
| `npm run preview` | Serves the build in `dist/`: http://localhost:4173 (see [Ports and CORS](#ports-and-cors)) |

## Configuration

Copy `.env.example` to `.env.local` (ignored by Git) and adjust it:

| Variable | Default | Meaning |
| --- | --- | --- |
| `VITE_API_BASE_URL` | `http://127.0.0.1:8000` | Backend URL, without a trailing slash. |
| `VITE_ENABLE_DOCUMENT_UPLOAD` | off | `true` shows the Documents page. Anything else, or unset, hides it. |

`VITE_` variables are built into the public JavaScript. Never put API keys or other secrets in them.

## Ports and CORS

The browser only lets the frontend call the backend if the backend lists the frontend's exact origin (scheme, host and port) in `CORS_ORIGINS`.

- Without `CORS_ORIGINS`, the backend allows `http://localhost:5173` and `http://127.0.0.1:5173`: the default address of `npm run dev`.
- If port 5173 is busy, `npm run dev` moves to the next free port (5174, 5175, …), and `npm run preview` uses port 4173. Those origins are **not** allowed by default, so every API call fails with a network error (the browser console shows a CORS error).

To allow another origin, set `CORS_ORIGINS` in `backend/.env` to a comma-separated list of the exact origins you use, then restart the backend:

```env
CORS_ORIGINS=http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173,http://127.0.0.1:4173
```

`localhost` and `127.0.0.1` are different origins, so list the one you open in the browser. `*` is rejected by the backend. Alternatively, keep the frontend on its expected port with `npm run dev -- --port 5173 --strictPort`, which stops with an error instead of switching ports.

## Deploying the production build

`npm run build` produces static files in `dist/`. The app uses browser history routing (`/search`, `/documents`), so the web server must send `index.html` for any path that is not a file in `dist/` (a "history fallback" or rewrite rule). Without it, opening or refreshing `/search` directly returns a 404 from the server. `npm run preview` already does this; a real host needs its own rule. For example, with nginx:

```nginx
location / {
    try_files $uri $uri/ /index.html;
}
```

Also set `VITE_API_BASE_URL` to the deployed backend before building, and add the deployed frontend origin to the backend's `CORS_ORIGINS`.

**A production build checks `VITE_API_BASE_URL`.** `npm run build` stops with an error unless it is an `https://` URL of the deployed backend (no `http://`, no localhost, no user name or password, no query string). Without this, the built site would call `http://127.0.0.1:8000` on each visitor's own computer. The development server (`npm run dev`), `npm run preview` and the tests keep the local default. To build a local preview against a local backend, use `npx vite build --mode local-preview` (then `npm run preview`).

### Vercel

`vercel.json` (in this folder) sends every path that is not a built file to `index.html`, so `/search` and other routes work when opened or refreshed directly. Vercel serves real files (`/assets/...`, `favicon.svg`) first. Unknown paths show the app's "Page not found" page, with HTTP status 200.

In the Vercel project:

- **Root Directory:** `frontend`. The Vite preset then runs `npm run build` and serves `dist/`.
- **Node.js version:** taken from `engines` in `package.json` (22.22+ or 24).
- **Environment variables:** set `VITE_API_BASE_URL=https://<your backend>` for **both the Production and the Preview environments** (Project Settings → Environment Variables). Leave `VITE_ENABLE_DOCUMENT_UPLOAD` unset in both. Never add secrets: every `VITE_` value is built into the public JavaScript.
- On the backend, add the Vercel address to `CORS_ORIGINS` and set `PUBLIC_DEPLOYMENT=true` (see "Public Deployment Settings" in the [root README](../README.md)). Preview deployments have their own addresses and are refused by CORS unless listed.

**Why both environments need `VITE_API_BASE_URL`.** Vercel runs `npm run build` for preview deployments too, and that is a production-mode build, so the same check applies. If the variable is missing in Preview, every preview build stops with "VITE_API_BASE_URL is not set" (safe, but the preview is not created). The value is read at build time, so changing it needs a new deployment.

**The value must be the backend's public HTTPS address.** The build refuses `http://` (an HTTPS site cannot call it), this-computer addresses (`localhost`, `*.localhost`, `127.x.x.x`, `0.0.0.0`, `[::1]`, `[::]`), user names or passwords, query strings and fragments. Use the address the visitor's browser can reach, e.g. `https://api.example.com`, without a trailing path.

**Preview deployments and CORS.** A preview built with the production backend address still gets CORS errors unless its own address is in the backend's `CORS_ORIGINS`. Each preview has a different address, so either list the specific previews you want to test, or test previews against a separate backend. Do not use `*`; the backend refuses it.

SafeLanka AI has **not been deployed to Vercel yet**; these are the settings the deployment is designed for.

## How pages behave

- **Moving between pages.** After a page change (a navigation link, or the browser's Back and Forward), the new page starts at the top and keyboard focus moves to its main heading, which screen readers then read out. Re-selecting the current page, and jumping from a citation to its source card, do not move focus.
- **Page state is not kept.** Leaving a page cancels any request it is still waiting for (a question, a search or an upload), and returning to a page starts it fresh: the previous answer, results and typed text are not restored. An upload cancelled after the file was fully sent may still be added by the server; the page says so.
- **Theme.** Light, Dark or System (follows the device, also while the page is open). The choice is saved in the browser. A small script in `index.html` applies it before the first paint. Colours are defined once, as light and dark values, in `src/index.css`; components use only those names.
- **Mobile menu.** On small screens the menu closes with Escape (focus returns to the menu button), when a page is chosen, and on Back and Forward.

## Document uploads

The Documents page is shown only when `VITE_ENABLE_DOCUMENT_UPLOAD=true`. **This flag only hides the page and its navigation link. It is not authentication or a security boundary.** The backend upload endpoint has no sign-in yet, so anyone who can reach the backend can add documents to the knowledge base, whatever the frontend shows.

- Enable it only for local development, in `.env.local`.
- Never enable it on a public deployment, and never expose the backend's upload endpoint publicly, until authentication and authorisation exist (roadmap Phase 5H).

Upload limits come from the backend: PDF only, up to 15 MB and 300 pages, with selectable text (scanned PDFs need OCR, roadmap Phase 5F), not password-protected, and not already uploaded.

## Testing

`npm test` runs the automated tests in jsdom. They never contact a server: the API services are mocked in each test, and `src/test/setup.ts` blocks `XMLHttpRequest` and `fetch` so an unmocked request fails instead of reaching the backend, Qdrant or Gemini.

### Safe local integration testing (manual)

To try the real frontend against a real backend, keep it isolated from the real knowledge base and from the Gemini API. The steps below are guidance; they are not run automatically and are not part of `npm test`.

1. **Use a separate, throwaway Qdrant instance.** The backend's collection name (`safelanka_knowledge`) is fixed in the code, so isolation has to come from a different Qdrant instance, not a different collection. Never point a test at the Qdrant instance that holds the real knowledge base (by default `http://localhost:6333`). For example, a temporary container on another port with no volume, so its data is deleted when it stops:

   ```bash
   docker run --rm --name safelanka-qdrant-test -p 6343:6333 qdrant/qdrant
   ```

2. **Start the backend with test settings in its environment.** Variables set in the shell take precedence over `backend/.env`. Set `GEMINI_API_KEY` to an empty value; do not just unset it, or `backend/.env` will supply the real key. Use offline Hugging Face settings so the embedding model is never downloaded: it must already be in the local cache, otherwise embedding fails instead of downloading.

   ```bash
   cd backend
   source venv312/bin/activate
   QDRANT_URL=http://localhost:6343 \
   GEMINI_API_KEY= \
   HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 \
   python -m uvicorn app.main:app --port 8000
   ```

3. **Start the frontend on the allowed port** (or add your origin to `CORS_ORIGINS` for this backend only): `npm run dev -- --port 5173 --strictPort`, with `VITE_ENABLE_DOCUMENT_UPLOAD=true` in your shell or `.env.local` if you are testing uploads.

4. **Use a synthetic PDF**: a small, text-based PDF you create yourself, with clearly fictional test content (for example "SafeLanka integration test document: test evacuation point A"). Do not use real documents, personal data or files meant for the real knowledge base.

5. **Things to check**, with the expected results given the settings above:
   - Search before any upload: "The knowledge base has no documents yet".
   - Ask before any upload: "The knowledge base has no documents yet" (Gemini is not called).
   - Upload the synthetic PDF: success, with page and section counts.
   - Search for a phrase from it: its passages appear, ranked.
   - Upload the same PDF again: rejected as a duplicate.
   - Ask a question it answers: retrieval runs, then the request stops at the AI step with "The AI service is temporarily unavailable…", because `GEMINI_API_KEY` is empty. No Gemini request is made.

6. **Clean up**: stop the backend, stop the test container (`docker stop safelanka-qdrant-test`; with `--rm` and no volume its data is deleted), and remove any test-only values from `.env.local`.

## Project layout

```text
src/
├── api/          # Axios client, typed API services and error mapping
├── assets/       # Homepage photographs (credits: docs/image-credits.md in the repository root)
├── components/   # Layout, UI primitives, and Ask, Search and Documents components
├── hooks/        # Request hooks (one request at a time, cancellable) and focus helpers
├── i18n/         # Language selection and the English, Sinhala and Tamil texts
├── lib/          # Pure helpers: answer formatting, citations, validation, feature flags
├── pages/        # Home, Ask, Search, Documents, Guide, About and Not Found pages
├── test/         # Test setup and helpers
└── theme/        # Light, dark and system themes
```
