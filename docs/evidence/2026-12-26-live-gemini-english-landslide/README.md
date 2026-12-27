# Live Gemini test: one English question (26 December 2026)

A record of the first real AI answer captured from SafeLanka AI. One question was sent from the real Ask page, through the real backend, to Google Gemini. One request was made, with no retry. An earlier request the same day failed with HTTP 503 and gave no answer. For that error, the Ask page now says "The AI service is temporarily unavailable. Please try again later."

**The answer itself is not published here.** It closely follows a document from the National Building Research Organisation (NBRO), and permission to redistribute that text has not been confirmed. This page gives only the method and the measurements.

**This answer did not come from `gemini-3.8-flash`,** the model the project's settings template now suggests. Every recorded attempt to use that model failed without an answer: a [connection failure](../2026-12-26-live-gemini-3.8-english-landslide-failed/README.md), an [HTTP 503](../2026-12-26-live-gemini-3.8-english-landslide-503/README.md), and the [tests of 27 December](../2026-12-27-live-gemini-timeouts/README.md). One of those later tests also used the model setting of this page, and it gave no answer either.

**This is one English question. It does not show that answers are correct in general, and no real Sinhala or Tamil answer has been tested.** It is not disaster advice.

| | |
| --- | --- |
| Question | What are the warning signs of a landslide? |
| Response time | 23.5 seconds (the app gives up after 30) |
| Citation check | `valid`: sources 1, 4 and 5 cited, none invalid |
| Claims supported by the retrieved text | 9 of 10 fully, 1 partly |
| Configured model | `gemini-3.5-flash` |
| Model version reported by the API | `gemini-3.6-flash` |

## Files

| File | Content |
| --- | --- |
| `metadata.json` | Summary of the test conditions and results |

The server log and lock file were not copied: they hold nothing about the answer. The raw HTTP response was not captured.

## Sources sent to the AI

| Source | File | Page | Cited | Origin |
| --- | --- | --- | --- | --- |
| [1] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 4 | yes | `sri_lanka` |
| [2] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 2 | no | `sri_lanka` |
| [3] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 7 | no | `sri_lanka` |
| [4] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 6 | yes | `sri_lanka` |
| [5] | nbro-monsoon-landslide-preparedness-en-2021.pdf | 4 | yes | `sri_lanka` |

## Claim check

Each claim was compared with the passages sent to the AI, by an AI assistant (Claude), not by a disaster specialist. Those passages are not in this repository (see the end of this page), so the check cannot be repeated from the published files. The claims are numbered in the order they appear in the answer; their wording is left out.

| Claim | Cited | Supported by the passages sent? |
| --- | --- | --- |
| 1 | [1][5] | Yes |
| 2 | [1] | **Partly** |
| 3 | [1] | Yes |
| 4 | [1] | Yes |
| 5 | [1] | Yes |
| 6 | [1] | Yes |
| 7 | [1] | Yes |
| 8 | [1] | Yes |
| 9 | [1] | Yes |
| 10 | [4] | Yes |

**Claim 2.** Passage [1] began in the middle of a word, so the AI received only part of the sentence that describes this sign. The full PDF (page 4) does describe it, so the claim is true to the document but was not fully supported by what the AI received. The citation check cannot detect this. The cause was the way documents were split into passages, which has since been changed; the change has not been tested with a live request.

**Not complete.** The same page of the PDF lists two more warning signs. Those passages were not among the five retrieved, so the answer leaves them out.

## Which model answered?

- **Confirmed:** the app asked for `gemini-3.5-flash`. The API response's own `model_version` field said `gemini-3.6-flash`; the SDK copies it from the response and describes it as "the model version used to generate the response". It is not a logging mistake. The app's `model` field shows the configured name, not the reported one.
- **Likely explanation, not confirmed:** Google's documentation, from a copy saved on 24 December 2026, says that requests to `gemini-3.5-flash` are automatically routed to `gemini-3.6-flash`. That matches what was observed, but the response itself gave no reason for the difference, so this test does not independently confirm it.

## Local-only files, not in this repository

These files are kept only on the author's computer, because they contain the answer or passages from the NBRO document. They must not be published unless permission to redistribute that text is confirmed.

| Local-only file | Content |
| --- | --- |
| `api-response.json` | Unedited `/api/ask` response, including the full answer |
| `gemini-response.json` | Unedited capture: the answer and the five passages sent, with token counts, response time and reported model version |
| `screenshot-desktop.png`, `screenshot-mobile.png` | The answer on the real page, before the interface was redesigned |

The measurements are also in `metadata.json`, which holds no answer or document text.
