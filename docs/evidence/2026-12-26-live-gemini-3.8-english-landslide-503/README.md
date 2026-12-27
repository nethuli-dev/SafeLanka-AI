# Live Gemini test with gemini-3.8-flash: HTTP 503, no answer (26 December 2026)

The second attempt to test `gemini-3.8-flash` with SafeLanka AI. One request was sent and it was not repeated. **Google replied that the model was too busy, so there is no answer to evaluate.** An [earlier attempt](../2026-12-26-live-gemini-3.8-english-landslide-failed/README.md) the same day failed with a connection error.

| | |
| --- | --- |
| Question | What should I do if I suspect immediate landslide danger? (`en-landslide-004` in [`backend/eval/public/questions.jsonl`](../../../backend/eval/public/questions.jsonl)) |
| **API response** | **Failed:** HTTP 503 `UNAVAILABLE` after 2.7 seconds |
| **Factual evaluation** | **Not possible:** there is no answer |
| Google's message | "This model is currently experiencing high demand. Spikes in demand are usually temporary. Please try again later." |
| Requested model | `gemini-3.8-flash` |
| Reported model | Unavailable: the error reply names no model version |
| What the app returned | HTTP 502, "The Gemini API request failed." after 2.86 seconds. This has since changed: see below |

## What this shows

- The app reached Google over a secure connection and got a reply within its 30-second overall limit.
- The app gave a safe message and one log line, with no retry and no other model.

**Changed since this test:** the app reported Google's 503 as a general failure (502). It now returns 503, and the Ask page says "The AI service is temporarily unavailable. Please try again later." The change was tested with simulated errors, not with another live request. The files here show the earlier behaviour.

## What it does not show

- Anything about the quality of an answer from `gemini-3.8-flash`, or its citations.
- That the API key can use this model. The error does not mention the key or the model name as a problem, but only a successful reply would confirm both.

## Setup

The real `/api/ask` route ran with a temporary in-memory Qdrant database. The four PDFs were loaded through the real upload route, with sections of 625 characters and an overlap of 120. The question, rules, settings and passages were the same as in the earlier attempt.

| Document | Pages | Sections |
| --- | --- | --- |
| nbro-monsoon-landslide-preparedness-en-2021.pdf | 7 | 24 |
| readygov-flood-info-sheet-en-2024.pdf | 2 | 11 |
| readygov-thunderstorm-lightning-hail-info-sheet-en-2024.pdf | 2 | 6 |
| readygov-tsunami-info-sheet-en-2024.pdf | 2 | 10 |
| **Total** | | **51** |

## Passages sent

| Source | File | Page |
| --- | --- | --- |
| [1] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 7 |
| [2] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 6 |
| [3] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 6 |
| [4] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 6 |
| [5] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 5 |

Source [1] holds the NBRO document's whole list of actions for immediate landslide danger, so the passages were enough to answer the question.

## Files

| File | Content |
| --- | --- |
| `gemini-response.json` | Google's unedited error reply. It holds no answer and no document text |
| `api-response.json` | The `/api/ask` error response. It holds no answer and no document text |
| `app-log.txt` | The app's log line for this call |
| `metadata.json` | Summary of the conditions and result |

## Local-only file, not in this repository

`gemini-request.json`, the request body with the rules, question and passages, is kept only on the author's computer. It holds no API key, but it contains passages quoted from the NBRO document, and permission to redistribute that document has not been confirmed.
