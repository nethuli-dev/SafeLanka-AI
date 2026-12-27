# Mutation checks

These scripts break the code on purpose, one change at a time, and check that a test fails each time. A break that no test notices is a gap in the tests.

**They are not part of the normal test suite.** `pytest` collects only `test_*.py` files, so `python -m pytest tests/` never runs them. Start them by hand after changing the covered code or its tests.

## Running

From `backend/`, with the virtual environment active and `npm install` done in `frontend/`:

```bash
python tests/mutation_checks/run_mutation_checks.py                                 # all 25
python tests/mutation_checks/run_mutation_checks.py --area index --area duplicates  # Qdrant only
```

Areas: `index` (2), `duplicates` (7), `gemini` (8), `privacy` (8). Node is needed only for `privacy`. macOS or Linux only.

| Result | Meaning |
| --- | --- |
| `caught` | A test failed, as it should. |
| `MISSED` | All tests still passed. Add a test for this failure. |
| `UNCLEAR` | The run timed out or crashed, or the tests already failed before anything was broken. Not counted as caught. |
| `OUTDATED` | The code no longer contains the text to break. Update the case in `CASES`. |

The exit code is 0 only when every selected case is caught.

## Safety

- Only copies in a temporary folder are changed. The folder is deleted afterwards. The script refuses to change a file inside the project, and compares checksums of the project files before and after.
- Files ignored by Git, such as `backend/.env`, are never copied. `backend/eval/` is not copied either.
- The tests are the ordinary ones, so Gemini, Qdrant and the network are mocked or blocked.

## The failure that was missed

The first run caught 24 of 25. **`index lookup error ignored`** was missed: no test covered Qdrant failing while the app checks whether the `file_hash` index exists. The code was already safe (a 503, with nothing stored), but a later change could have broken that unnoticed. `test_index_lookup_error_returns_503_and_stores_nothing` in `tests/test_file_hash_index.py` now covers it.

## If the AI provider changes

The `gemini` and `privacy` cases describe the current Gemini code and notice. Replace them together with that code.
