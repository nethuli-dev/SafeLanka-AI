# Live Gemini test with gemini-3.8-flash: failed, no answer (26 December 2026)

The first attempt to test `gemini-3.8-flash` with SafeLanka AI. The app made one call and it was not repeated. **The connection failed, so there is no answer to evaluate.** This says nothing about the quality of the model, the answer or the citations.

| | |
| --- | --- |
| Purpose | Check one real English answer against the passages sent, with the current 625/120 sections |
| Question | What should I do if I suspect immediate landslide danger? (`en-landslide-004` in [`backend/eval/public/questions.jsonl`](../../../backend/eval/public/questions.jsonl)) |
| Result | `ConnectTimeout` after 271 seconds |
| Requested model | `gemini-3.8-flash` |
| Reported model | Unavailable: no reply was received |
| What the app returned | "The Gemini API request timed out. Please try again later." |

## What happened

Connection counters were read on the test computer while the attempt was running:

- It first tried Google's IPv6 addresses. Those seen were stuck opening a connection, with 0 bytes received.
- At 13:21:41 it connected to an IPv4 address. It had sent 1,553 bytes and received 5,704 when progress stopped, and it timed out 30 seconds later.

The connection failed. The available evidence does not establish whether the request reached Google's servers. The error was a connection timeout, and fewer bytes were sent (1,553) than the request text alone contains (7,332), but these measurements are not proof. The cause was not investigated, because that needs further external requests.

**Also found:** at the time, the app's 30-second limit applied to each network address and to each silent period, not to the whole request. That is why this attempt lasted 271 seconds, although the web page gives up after 60 seconds.

**Changed since this test:** the 30 seconds now cover the whole Gemini request. The next live request, which got a [503 error](../2026-12-26-live-gemini-3.8-english-landslide-503/README.md), ran with the new limit but ended after 2.7 seconds. Requests on [27 December](../2026-12-27-live-gemini-timeouts/README.md) did reach the limit, and the app stopped them after about 30 seconds. For a 503 error, the Ask page now says "The AI service is temporarily unavailable. Please try again later."

## Setup

The real `/api/ask` route ran with a temporary in-memory Qdrant database. The four PDFs were loaded through the real upload route, with sections of 625 characters and an overlap of 120.

| Document | Pages | Sections |
| --- | --- | --- |
| nbro-monsoon-landslide-preparedness-en-2021.pdf | 7 | 24 |
| readygov-flood-info-sheet-en-2024.pdf | 2 | 11 |
| readygov-thunderstorm-lightning-hail-info-sheet-en-2024.pdf | 2 | 6 |
| readygov-tsunami-info-sheet-en-2024.pdf | 2 | 10 |
| **Total** | | **51** |

## Passages retrieved

| Source | File | Page |
| --- | --- | --- |
| [1] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 7 |
| [2] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 6 |
| [3] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 6 |
| [4] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 6 |
| [5] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 5 |

Checked before the call: source [1] holds the NBRO document's whole list of actions for immediate landslide danger, so the passages were enough to answer the question.

## Not evaluated

Claim-by-claim support, citations, language, extra advice and uncertainty could not be checked, because there is no answer.

## Files

| File | Content |
| --- | --- |
| `api-response.json` | The `/api/ask` error response. It holds no answer and no document text |
| `app-log.txt` | The app's log lines for this call |
| `metadata.json` | Summary of the conditions and result. Corrected on 27 December 2026: it first said that there was no secure connection and that the question did not reach Gemini, which the evidence does not establish |

## Local-only file, not in this repository

`gemini-request.json`, the request body with the rules, question and passages, is kept only on the author's computer. It holds no API key, but it contains passages quoted from the NBRO document, and permission to redistribute that document has not been confirmed.
