# Live Gemini tests: seven requests, no answer (27 December 2026)

Three tests sent seven real requests to Google Gemini. None was retried. **None returned an answer, so there are no answers or citations to evaluate.** This says nothing about the quality of either model.

**The cause is not confirmed.** It could be Google's service, the account, the network connection or the app's time limits. These tests cannot tell them apart.

## Requests

| # | Test | Model | Thinking | Request | Stopped after | Result |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | `gemini-3.8-flash` | Default | English answer | 29.5 s | No reply within the app's 30-second limit (`ReadTimeout`) |
| 2 | 1 | `gemini-3.8-flash` | Default | Sinhala question: translation | 14.6 s | HTTP 504 `DEADLINE_EXCEEDED` (the app's limit is 15 seconds) |
| 3 | 1 | `gemini-3.8-flash` | Default | Sinhala question: answer | 4.4 s | HTTP 503 `UNAVAILABLE` |
| 4 | 1 | `gemini-3.8-flash` | Default | Tamil question: translation | 14.8 s | HTTP 504 `DEADLINE_EXCEEDED` (the app's limit is 15 seconds) |
| 5 | 1 | `gemini-3.8-flash` | Default | Tamil question: answer | 3.2 s | HTTP 503 `UNAVAILABLE` |
| 6 | 2 | `gemini-3.5-flash` | Default | English answer | 29.9 s | HTTP 504 `DEADLINE_EXCEEDED` (the app's limit is 30 seconds) |
| 7 | 3 | `gemini-3.8-flash` | **Low** | English answer | 30.0 s | No reply within the app's 30-second limit (`ReadTimeout`) |

The app sends its time limit to Google with each request, so an HTTP 504 close to that limit does not by itself show a fault at Google.

**Low thinking was really used in request 7.** The outgoing request was checked before it was sent and contained `"thinkingConfig": {"thinking_level": "LOW"}`. The app itself does not set a thinking level; this was set only for the test. One request cannot show whether low thinking would help at other times.

## What the app returned

| Question | `/api/ask` | Message from the backend |
| --- | --- | --- |
| English (requests 1 and 7) | 504 | "The Gemini API request timed out. Please try again later." |
| English (request 6) | 504 | "The Gemini API took too long to respond. Please try again later." |
| Sinhala and Tamil | 503 | "The Gemini API is temporarily unavailable. Please try again later." |

After each failed translation the app went on and searched with the original question, as designed. The tests called the API, not the web page.

## Setup

- **Questions:** "What are the warning signs of a landslide?" in English, and the same example question from the Ask page in Sinhala and Tamil.
- **Route:** the real `/api/ask` code, with a counter that blocked any request above the approved number.
- **Test 1:** a temporary in-memory database with the four demonstration PDFs (51 sections).
- **Tests 2 and 3:** the local Qdrant database with the same four PDFs and one other document (55 sections). All five passages sent came from the NBRO landslide document (pages 4, 6, 4, 2 and 6), and they include its warning signs.

## Not evaluated

Answer quality, citations, answer language and response time of a successful request. Real Sinhala and Tamil answers remain unverified.

The request captures are kept only on the author's computer, because they contain passages from the NBRO document, and permission to redistribute that text has not been confirmed.
