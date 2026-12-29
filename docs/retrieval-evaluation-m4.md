# M4: offline retrieval evaluation of document splitting

Date: 26 December 2026. Offline only: no Gemini, no Qdrant server, no network, no API credits.
No application code was changed during the evaluation.

> **Status, updated 26 December 2026 after the evaluation:** 625/120 (up to 625 characters, overlap 120) is now the
> **adopted default**, following approval and validation. 800/120 was the **previous** setting, and is the one the other
> settings were compared with. The measurements below are the original historical results and have not been changed.

## Summary

- **The M3 splitter is better than the old one at finding the passage that holds the answer.** Averaged over 21 passage
  sizes (500 to 1,000 characters), that passage is in the top five for 77.1% of questions, against 70.3% before
  (difference 6.8 points, 95% interval 3.1 to 10.6).
- **Finding the right page is about the same**: Recall@5 0.840 against 0.845.
- **The drop reported in M3 is real at 800/120, but it is mostly an effect of that one size.** 800 is one of the weakest
  sizes for the new splitter. It is not a general loss.
- **Recommended, and since adopted: keep the M3 splitter and change the size from 800 to 625 characters, overlap 120.**
- The evidence supports "about 550 to 700", not exactly 625. On the 81 new questions alone, the gain over 800 is
  positive but not statistically certain.

## 1. Questions

The public copies are in [`backend/eval/public/`](../backend/eval/public/). They leave out the short quotes from the source
documents, because permission to republish that text is not confirmed. The checksums below are for the complete local
files, which `restore_quotes.py` rebuilds (see [Reproduce the results](#reproduce-the-results)).

| File | Questions | SHA-256 of the complete local file |
| --- | --- | --- |
| `questions.jsonl` (unchanged) | 20 English | `61599321a189acfaf966c4c806128cc54aa2b7802e9d09b603548ed51493f015` |
| `questions-multilingual-draft.jsonl` (unchanged) | 15 Sinhala, 15 Tamil | `96b523cbc8a6168f7c045f13e5cdcd6100272e8d0baceaae0fdb9e497eb501a4` |
| `questions-m4-draft.jsonl` (**new**) | 37 English, 42 Sinhala, 42 Tamil | `cc7b1fb3786191d43ff7f677321dfeb741aa2b24caf691977c2b76e9db05af08` |

Together: 171 questions, 57 per language (42 answerable, 15 unanswerable). They cover 57 different topics; each topic is
asked in all three languages. The three versions of a topic are not independent, so intervals are calculated over topics.

- **Labels.** Every evidence quote was found on its labelled page with two different ways of extracting the PDF text.
  Every page of the four documents was read when writing the labels. Afterwards, the top three English results that were
  *not* labelled were read as well: no clear mistake was found. A few pages are debatable (for example thunderstorm
  page 1 for "swimming and a storm starts") and were left as they were.
- **Unanswerable questions.** Key words (cyclone, dengue, snake, chlorine, permit, 2004, and others) were searched in the
  four documents to confirm that the answer is absent.
- **Duplicates.** No two questions in one language have more than 80% matching text. The closest pairs by meaning were read
  and ask different things.
- **Not independent review.** The labels were written and checked by the same AI assistant, not by a second person.
  **All 84 new Sinhala and Tamil questions are machine-assisted drafts that no native speaker has reviewed.**

Documents: the four demonstration PDFs (NBRO landslide article; FEMA flood, thunderstorm and tsunami sheets). Their
hashes are stored in every result file.

## 2. Method

`backend/eval/compare_chunking.py` uses the application's own PDF extraction, cleaning, splitter and embedding model
(`intfloat/multilingual-e5-small`, local copy), and ranks passages by exact cosine similarity in memory.

| Measure | Meaning |
| --- | --- |
| Recall@5 | Share of the labelled pages found in the top five passages |
| MRR@10 | How high the first passage from a labelled page is (1 = always first) |
| Correct page first | The first passage comes from a labelled page |
| Answer in top 5 | One of the top five passages contains the whole evidence quote that answers the question |
| Signs list | The NBRO list of landslide warning signs is in the top five, for 7 wordings (3 English, 2 Sinhala, 2 Tamil) |

"Answer in top 5" matters most: a passage from the right page is no help to the AI if it lacks the answer.

**Nearby sizes.** Changing the size by 10 characters moves every cut and can change a score by several points. Results are
therefore averages over nearby sizes, not single runs.

**Checks on the tool.** Its scores equal the official evaluator's on the 81 new answerable questions for both splitters.
A repeat without saved embeddings gave identical scores. Its copy of the old splitter equals commit `3e7b2cc` in 28
comparisons.

### Reproduce the results

A fresh copy of this repository has the questions, but **not the source PDFs**. They are not published here, because
permission to redistribute them is not confirmed. Run all commands from `backend/`, after installing the backend
([setup guide](setup-guide.md#4-start-the-backend)).

**Works immediately, without the PDFs:** the tests of the rebuilding script. They need `requirements-dev.txt`. The one
test that needs the PDFs is skipped.

```bash
venv312/bin/python -m pytest tests/test_restore_quotes.py
```

**Needs your own copies of the PDFs:**

1. Read [`sources.json`](../backend/eval/public/sources.json). It gives each document's publisher, link, checksum and what
   is known about reuse. Check the publisher's terms yourself: being able to download a PDF does not mean that you may
   redistribute it.
2. Download the four documents with `"has_labels": true` from their publishers and save them in `backend/eval/corpus/`,
   under the exact names in `sources.json`. The NBRO website refuses `curl`, so use a browser. The files must
   match the checksums; if a publisher has changed one, these results cannot be reproduced exactly.
3. Rebuild the complete question files. They are written to `backend/eval/`, and existing files are never overwritten:

   ```bash
   venv312/bin/python eval/restore_quotes.py --output eval
   ```

4. Run the main comparison. It is offline, so the embedding model must already be on your computer (the app downloads it
   at the first upload or search):

   ```bash
   mkdir -p eval/reports
   venv312/bin/python eval/compare_chunking.py --output eval/reports/NEW-NAME.json
   ```

5. Optional, for the larger collection: add the other three documents from `sources.json` to `backend/eval/corpus/` first.
   The command does not warn you if one is missing.

   ```bash
   venv312/bin/python eval/compare_chunking.py --corpus all --jitter 0 --only M3:625:120 M3:800:120 old:800:120 --output eval/reports/NEW-NAME-2.json
   ```

Git ignores the PDFs, the rebuilt question files and the reports. Keep them on your own computer.

## 3. Results

### Main settings (126 answerable questions, average of 9 nearby sizes, ±20 characters)

| Splitter, size/overlap | Passages | Recall@5 | MRR@10 | Correct page first | Answer in top 5 | Signs list in top 5 |
| --- | --- | --- | --- | --- | --- | --- |
| Old 800/120 (before M3) | 38 | 0.842 | 0.781 | 0.668 | 0.683 | 89% |
| M3 800/120 (previous default) | 38 | 0.813 | 0.761 | 0.650 | 0.711 | 86% |
| M3 800/0 | 38 | 0.859 | 0.794 | 0.681 | 0.802 | 86% |
| M3 700/120 | 43 | 0.811 | 0.800 | 0.711 | 0.793 | 86% |
| M3 650/120 | 49 | 0.851 | 0.809 | 0.728 | 0.780 | 86% |
| **M3 625/120 (recommended, now the default)** | 51 | 0.863 | 0.806 | 0.717 | 0.810 | 86% |
| M3 575/120 | 56 | 0.856 | 0.799 | 0.705 | 0.822 | 86% |

The 86% is 6 of 7 wordings. One Sinhala wording (unreviewed) misses the list at every M3 size in this table.

### Other sizes and overlaps (average of 5 nearby sizes)

| M3 size/overlap | Recall@5 | MRR@10 | Answer in top 5 | Signs list, English |
| --- | --- | --- | --- | --- |
| 400/60 | 0.865 | 0.820 | 0.762 | 40% |
| 500/75 | 0.886 | 0.817 | 0.786 | 27% |
| 600/90 | 0.877 | 0.811 | **0.867** | **27%** |
| 600/150 | 0.858 | 0.820 | 0.827 | 73% |
| 800/60 | 0.848 | 0.785 | 0.779 | 100% |
| 800/200 | 0.838 | 0.790 | 0.760 | 0% |
| 900/135 | 0.864 | 0.791 | 0.752 | 0% |
| 1000/150 | 0.790 | 0.700 | 0.719 | 0% |
| 1200/180 | 0.870 | 0.790 | 0.849 | 100% |

600/90 has the best average but usually loses the warning-signs list, so it was rejected.

### By language (Recall@5 / MRR@10 / answer in top 5)

| Setting | English | Sinhala (unreviewed) | Tamil (unreviewed) |
| --- | --- | --- | --- |
| Old 800/120 | 0.950 / 0.905 / 0.897 | 0.771 / 0.704 / 0.566 | 0.803 / 0.733 / 0.587 |
| M3 800/120 | 0.914 / 0.866 / 0.921 | 0.765 / 0.692 / 0.603 | 0.761 / 0.725 / 0.608 |
| M3 625/120 | 0.956 / 0.938 / 0.929 | 0.795 / 0.700 / 0.778 | 0.836 / 0.782 / 0.725 |

The Ask page first translates Sinhala and Tamil questions into English with Gemini. These rows search with the original
text, which is what happens when that translation fails. Translated retrieval could not be measured offline here.

### Averages over many sizes (overlap 120)

| Sizes | Old: Recall@5 / answer / signs list | M3: Recall@5 / answer / signs list |
| --- | --- | --- |
| 500 to 700 | 0.862 / 0.720 / 68% | 0.852 / 0.806 / 78% |
| 700 to 900 | 0.827 / 0.675 / 48% | 0.828 / 0.751 / 59% |
| 800 to 1,000 | 0.830 / 0.687 / 49% | 0.833 / 0.741 / 27% |

### Difference from M3 800/120, with 95% intervals

| Setting | Questions | Recall@5 | Answer in top 5 |
| --- | --- | --- | --- |
| M3 625/120 | all | +0.049 (-0.012 to +0.119) | **+0.100 (+0.008 to +0.195)** |
| M3 625/120 | new only | +0.006 (-0.058 to +0.084) | +0.056 (-0.063 to +0.181) |
| M3 800/0 | all | +0.046 (-0.013 to +0.116) | **+0.092 (+0.014 to +0.174)** |
| Old 800/120 | all | +0.028 (-0.016 to +0.085) | -0.027 (-0.097 to +0.039) |
| Old 800/120 | new only | -0.005 (-0.029 to +0.025) | +0.001 (-0.063 to +0.066) |

### Larger collection: all seven PDFs, one size each

| Setting | Passages | Recall@5 | MRR@10 | Answer in top 5 |
| --- | --- | --- | --- | --- |
| Old 800/120 | 652 | 0.530 | 0.431 | 0.397 |
| M3 800/120 | 653 | 0.504 | 0.448 | 0.444 |
| M3 800/0 | 636 | 0.583 | 0.515 | 0.524 |
| **M3 625/120** | 846 | 0.624 | 0.533 | 0.587 |

Compare the rows only. The absolute values are too low, because relevant pages in the three added documents (disaster
plan, dengue plan, UNESCO book) are not labelled and count as wrong.

### Unanswerable questions

Search always returns five passages, whatever the question. The best similarity is lower for unanswerable questions, but
the ranges overlap (English, M3 800/120: average 0.830 against 0.881, highest 0.877). A cut-off that keeps 95% of
answerable questions would reject only this share of unanswerable ones:

| Setting | English | Sinhala | Tamil |
| --- | --- | --- | --- |
| Old 800/120 | 67% | 40% | 53% |
| M3 800/120 | 73% | 33% | 53% |

With 15 questions per language, one question is 7 points. A similarity cut-off alone is not a safe way to refuse; the
AI's `NOT_FOUND` rule is still needed.

### Passage integrity (four documents)

| Setting | Start inside a word | End at a sentence |
| --- | --- | --- |
| Old 800/120 | 17 of 38 | 13% |
| M3 800/120 | 0 of 38 | 71% |
| M3 625/120 | 0 of 51 | 73% |

## 4. Why some scores fell in M3

1. **The old 800/120 score was partly luck.** At nearby sizes the old splitter's Recall@5 runs from 0.803 to 0.861.
2. **The earlier questions exaggerated the drop.** On those 45 questions Recall@5 fell from 0.790 to 0.702. On the 81 new
   ones it did not fall (0.870 to 0.875).
3. **Rankings are nearly tied.** Fifth and sixth place typically differ by about 0.0015 in similarity, so moving a cut
   slightly can swap them.
4. **Page scores count passages without the answer.** For Sinhala and Tamil "muddy spring water", the old splitter scored
   1.0 for the right page, although the passage with the answer was ranked 24th and 15th.
5. **Long passages mix subjects.** At 800, many answers share a passage with unrelated advice. Smaller passages are more
   specific, which fits the gains at 550 to 700.

Points 1 to 4 were measured. Point 5 is the likely explanation, not a proven one.

**Real regressions at 800/120** (rank of the passage with the answer, old to M3): English "muddy spring water" 1 to 8;
English "running water or landline phone in a storm" 1 to 4; Tamil "why is floodwater dangerous for children" 4 to 10.
**Improvements:** English "warning signs near my home" 12 to 2; "wet fridge and sockets" 4 to 3.

## 5. Recommendation

**Keep the M3 splitter. Change `chunk_size` from 800 to 625 and keep `overlap` at 120.** This has been adopted.

- Better than 800/120 on every average in the main table, with the same warning-signs result and no broken words.
- Its neighbours (575 and 650) are also better, so it does not depend on one lucky value.
- It also leads on the larger collection.

800/0 is a reasonable second choice: similar gains with the same number of passages. It has no overlap to protect answers
that cross a cut, and with overlap 0 a few settings did split an evidence quote.

Going back to the old splitter is not recommended.

## 6. Limitations

- 625 was chosen and tested on the same questions, among many settings. Expect a smaller gain on new questions.
- Four short documents, three of them American; the NBRO article is the only Sri Lankan one.
- Labels had no second human reviewer, and the Sinhala and Tamil wording is unreviewed.
- The signs list is one passage. At exactly 600/120 it drops out of the top five for most wordings, although 575 and 625
  keep it.
- Only retrieval was measured, not the answers Gemini would write.

## 7. Next steps

1. **Done after the evaluation:** the default is 625/120, the tests and README passage counts are updated (38 became 51),
   and the backend checks pass. Documents already loaded in Qdrant keep their old passages until they are loaded again.

Still open (each needs approval):

2. Ask native speakers to review the Sinhala and Tamil questions.
3. Ask a second person to check the labels, and add more Sri Lankan documents.
4. Later: test hybrid search or reranking, which address near-ties more directly than passage size.
