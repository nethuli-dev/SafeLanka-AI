# Local demonstration guide

Details for running the demonstration described in the [setup guide](setup-guide.md#getting-started). "Step" means a step there. Terminal A is the project root, B runs the backend and C runs the frontend.

- [Managing the stored documents](#managing-the-stored-documents)
- [Verification checklist](#verification-checklist)
- [Troubleshooting](#troubleshooting)

## Managing the stored documents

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

## Verification checklist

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

## Troubleshooting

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
