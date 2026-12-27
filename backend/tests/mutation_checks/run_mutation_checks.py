"""Break the code on purpose, in scratch copies, and check that the tests notice.

Not part of the normal test suite: pytest does not collect this file. See
README.md in this folder. Run from ``backend/`` with its virtual environment:

    python tests/mutation_checks/run_mutation_checks.py
    python tests/mutation_checks/run_mutation_checks.py --area index --area duplicates
"""

import argparse
import hashlib
import os
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[3]
TIMEOUT_SECONDS = 60
COPIES_PER_SUITE = 2

VECTOR = "backend/app/services/vector_service.py"
UPLOAD_API = "backend/app/api/documents.py"
GEMINI = "backend/app/services/gemini_service.py"
TRANSLATION = "backend/app/services/query_translation.py"
ASK_PAGE = "frontend/src/pages/AskPage.tsx"
NOTICE = "frontend/src/components/ask/PrivacyNotice.tsx"
LANGUAGE_PROVIDER = "frontend/src/i18n/LanguageProvider.tsx"
MESSAGES = "frontend/src/i18n/messages/"

NOTICE_ELEMENT = '<PrivacyNotice doNotShareId={privacyId} className="mt-4" />'
PRIVACY_BLOCK = re.compile(r"  privacy: \{.*?\n  \},\n", re.DOTALL)

BACKEND_TESTS = [
    "tests/test_file_hash_index.py", "tests/test_gemini_model_setting.py", "tests/test_documents_upload.py",
    "tests/test_ai.py", "tests/test_ask.py", "tests/test_multilingual.py",
]
FRONTEND_TESTS = ["src/components/ask/PrivacyNotice.test.tsx", "src/i18n"]


@dataclass(frozen=True)
class Case:
    area: str
    name: str
    path: str
    edits: tuple[tuple[str, str], ...] = ()  # (old, new); each old text must occur exactly once
    privacy_from: str | None = None  # use another language's privacy texts instead of edits

    @property
    def suite(self) -> str:
        return self.path.split("/")[0]


CASES = [
    # --- The file_hash index ---
    Case("index", "index creation error ignored", VECTOR, ((
        "    client.create_payload_index(",
        "    import contextlib\n    with contextlib.suppress(Exception): client.create_payload_index(",
    ),)),
    # Missed until test_index_lookup_error_returns_503_and_stores_nothing was added.
    Case("index", "index lookup error ignored", VECTOR, ((
        "    collection = client.get_collection(COLLECTION_NAME)\n",
        "    try:\n        collection = client.get_collection(COLLECTION_NAME)\n    except Exception:\n        return\n",
    ),)),
    # --- Duplicate detection ---
    Case("duplicates", "check always says new", VECTOR, (("return len(records) > 0", "return False"),)),
    Case("duplicates", "check always says duplicate", VECTOR, (("return len(records) > 0", "return True"),)),
    Case("duplicates", "check looks for the wrong value", VECTOR, ((
        "MatchValue(value=file_hash)", "MatchValue(value=file_hash.upper())",
    ),)),
    Case("duplicates", "check filters on the wrong field", VECTOR, (("key=FILE_HASH_FIELD,", 'key="filename",'),)),
    Case("duplicates", "hash not stored", VECTOR, (("FILE_HASH_FIELD: file_hash,", '"other": file_hash,'),)),
    Case("duplicates", "upload ignores the duplicate result", UPLOAD_API, ((
        '"duplicate_check", document_hash_exists, file_hash\n        ):',
        '"duplicate_check", document_hash_exists, file_hash\n        ) and False:',
    ),)),
    Case("duplicates", "failed check treated as new", VECTOR, (
        ("def document_hash_exists(", (
            "def _scroll_or_nothing(**arguments):\n    try:\n        return client.scroll(**arguments)\n"
            "    except Exception:\n        return [], None\n\n\ndef document_hash_exists("
        )),
        ("records, _ = client.scroll(", "records, _ = _scroll_or_nothing("),
    )),
    # --- Gemini settings and errors ---
    Case("gemini", "missing key allowed", GEMINI, (("    if not api_key:", "    if False:"),)),
    Case("gemini", "missing model allowed", GEMINI, (("    if not model:", "    if False:"),)),
    Case("gemini", "model fixed in the code", GEMINI, ((
        'return os.getenv("GEMINI_MODEL", "").strip()', 'return "fixed-model"',
    ),)),
    Case("gemini", "unknown model (404) not recognised", GEMINI, (("error.code == 404", "error.code == 9404"),)),
    Case("gemini", "quota error (429) not recognised", GEMINI, (("error.code == 429", "error.code == 9429"),)),
    Case("gemini", "timeout not recognised", GEMINI, (("except _TIMEOUT_ERRORS as error", "except () as error"),)),
    Case("gemini", "empty reply accepted", GEMINI, (("if not text or not text.strip():", "if False:"),)),
    Case("gemini", "unsupported thinking level sent", TRANSLATION, ((
        "TRANSLATION_THINKING_LEVEL: str | None = None", 'TRANSLATION_THINKING_LEVEL: str | None = "MINIMAL"',
    ),)),
    # --- Privacy notice ---
    Case("privacy", "notice removed", ASK_PAGE, ((NOTICE_ELEMENT, ""),)),
    Case("privacy", "notice only in English", NOTICE, ((
        "  return (\n    <section",
        "  if (document.documentElement.lang !== 'en') return null\n  return (\n    <section",
    ),)),
    Case("privacy", "notice hidden by a style", NOTICE, (("space-y-2 break-words", "space-y-2 break-words hidden"),)),
    Case("privacy", "notice after the Ask button", ASK_PAGE, (
        (NOTICE_ELEMENT, ""), ("            </form>", f"            {NOTICE_ELEMENT}</form>"),
    )),
    Case("privacy", "English text in Sinhala", MESSAGES + "si.ts", privacy_from="en.ts"),
    Case("privacy", "Sinhala text in Tamil", MESSAGES + "ta.ts", privacy_from="si.ts"),
    Case("privacy", "Tamil text in Sinhala", MESSAGES + "si.ts", privacy_from="ta.ts"),
    Case("privacy", "language change not applied", LANGUAGE_PROVIDER, ((
        "[language, setLanguage],\n  )", "[setLanguage],\n  )",
    ),)),
]


def project_files() -> list[str]:
    """Files Git tracks or would add. Ignored files, such as ``.env``, are never listed."""
    listed = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard", "-z", "--", "backend", "frontend", "README.md"],
        cwd=PROJECT, capture_output=True, text=True, check=True,
    ).stdout.split("\0")
    return [
        name for name in listed
        if name and not name.startswith("backend/eval/")
        and (not Path(name).name.startswith(".env") or name.endswith(".env.example"))
        and (PROJECT / name).is_file()
    ]


def checksums(files: list[str]) -> dict[str, str]:
    return {name: hashlib.sha256((PROJECT / name).read_bytes()).hexdigest() for name in files}


def make_copy(target: Path, files: list[str], frontend: bool) -> Path:
    for name in files:
        (target / name).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(PROJECT / name, target / name)
    if frontend:
        # A real folder of links: caches written by Vite stay in the copy.
        modules = target / "frontend" / "node_modules"
        modules.mkdir()
        for entry in (PROJECT / "frontend" / "node_modules").iterdir():
            if entry.name == ".bin" or not entry.name.startswith("."):
                (modules / entry.name).symlink_to(entry)
    return target


def run_tests(suite: str, copy: Path) -> tuple[int | None, str]:
    """Run the suite's tests in a copy. The exit code is None after a timeout."""
    if suite == "backend":
        command = [sys.executable, "-m", "pytest", "-q", "-x", "-p", "no:cacheprovider", *BACKEND_TESTS]
    else:
        command = [
            "node", "node_modules/vitest/vitest.mjs", "run", "--maxWorkers=2", "--bail=1", *FRONTEND_TESTS,
        ]
    process = subprocess.Popen(
        command, cwd=copy / suite, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1", "NO_COLOR": "1"},
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, start_new_session=True,
    )
    try:
        output, _ = process.communicate(timeout=TIMEOUT_SECONDS)
        return process.returncode, output
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        output, _ = process.communicate()
        return None, output


def break_code(case: Case, copy: Path, text: str) -> str | None:
    """The broken text, or None if the code no longer matches the case."""
    if case.privacy_from:
        other = PRIVACY_BLOCK.search((copy / MESSAGES / case.privacy_from).read_text(encoding="utf-8"))
        if other is None or len(PRIVACY_BLOCK.findall(text)) != 1:
            return None
        return PRIVACY_BLOCK.sub(lambda _: other[0], text)
    for old, new in case.edits:
        if text.count(old) != 1:
            return None
        text = text.replace(old, new)
    return text


def check(case: Case, copy: Path) -> str:
    target = (copy / case.path).resolve()
    if not target.is_relative_to(copy) or target.is_relative_to(PROJECT):
        raise RuntimeError("Refusing to change a file outside the scratch copy.")
    original = target.read_bytes()
    broken = break_code(case, copy, original.decode("utf-8"))
    if broken is None:
        return "OUTDATED"
    try:
        target.write_text(broken, encoding="utf-8")
        code, output = run_tests(case.suite, copy)
    finally:
        target.write_bytes(original)
    if code == 0:
        return "MISSED"
    # Only a failing test counts: not a timeout, crash or collection error.
    failed = code == 1 and re.search(r"^FAILED |\bTests\s+\d+ failed", output, re.MULTILINE)
    return "caught" if failed else "UNCLEAR"


def run_suite(suite: str, cases: list[Case], workspace: Path, files: list[str]) -> list[str]:
    if not cases:
        return []
    copies = [
        make_copy(workspace / f"{suite}{number}", files, frontend=suite == "frontend")
        for number in range(COPIES_PER_SUITE)
    ]
    code, output = run_tests(suite, copies[0])
    if code != 0:
        print(f"{suite}: the tests fail before anything is broken.\n{output[-2000:]}", flush=True)
        return ["UNCLEAR"]

    def work(number: int) -> list[str]:
        results = []
        for case in cases[number::COPIES_PER_SUITE]:
            result = check(case, copies[number])
            print(f"{result:<9}{case.area}: {case.name}", flush=True)
            results.append(result)
        return results

    with ThreadPoolExecutor(COPIES_PER_SUITE) as pool:
        return sum(pool.map(work, range(COPIES_PER_SUITE)), [])


def main() -> int:
    parser = argparse.ArgumentParser(description="Check that the tests notice deliberately broken code.")
    parser.add_argument("--area", action="append", choices=sorted({case.area for case in CASES}),
                        help="only this area (can be repeated); default: all")
    areas = parser.parse_args().area
    cases = [case for case in CASES if not areas or case.area in areas]

    started = time.monotonic()
    files = project_files()
    before = checksums(files)
    with tempfile.TemporaryDirectory(prefix="mutation-checks-") as folder:
        workspace = Path(folder).resolve()
        if workspace.is_relative_to(PROJECT):
            raise RuntimeError("The scratch folder must be outside the project.")
        with ThreadPoolExecutor(2) as pool:
            jobs = [
                pool.submit(run_suite, suite, [c for c in cases if c.suite == suite], workspace, files)
                for suite in ("backend", "frontend")
            ]
            results = sum((job.result() for job in jobs), [])

    unchanged = checksums(files) == before
    caught = results.count("caught")
    print(f"\n{caught} of {len(cases)} caught in {time.monotonic() - started:.0f} s.")
    print("Project files unchanged." if unchanged else "WARNING: project files changed during the run.")
    return 0 if caught == len(cases) and unchanged else 1


if __name__ == "__main__":
    sys.exit(main())
