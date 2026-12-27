import json
import threading
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx2
import pytest
from fastapi.concurrency import run_in_threadpool as real_run_in_threadpool
from fastapi.testclient import TestClient

from app.api import ask as ask_api
from app.main import app
from app.services import gemini_service, qa_service, rag_service
from app.services.gemini_service import (
    GeminiConfigurationError,
    GeminiEmptyResponseError,
    GeminiResult,
    GeminiServiceError,
)
from app.services.rag_service import RAG_SYSTEM_INSTRUCTION
from app.services.retrieval_service import RetrievalError, RetrievalResult, RetrievedChunk


client = TestClient(app)

QUESTION = "What should I do during a flood warning?"
FAKE_MODEL = "gemini-test-model"
EVIDENCE_HEADER = "EVIDENCE (JSON array of sources):"
RESPONSE_KEYS = {
    "answer", "status", "sources", "source_ids", "model",
    "citation_status", "cited_source_ids", "invalid_citations",
    "answer_language", "query_translated",
}
SOURCE_KEYS = {"source_id", "filename", "page_number", "document_id", "cited", "origin"}
EXPECTED_MESSAGES = {
    "no_documents": "No documents are available in the knowledge base yet.",
    "no_relevant_evidence": "No relevant information was found in the available documents.",
    "evidence_too_large": (
        "Relevant information was found but could not be prepared for answering. "
        "Please try a more specific question."
    ),
    "insufficient_evidence": (
        "The available documents do not contain enough information to answer "
        "this question reliably."
    ),
}


def make_chunk(source_id, text=None, **overrides):
    values = {
        "source_id": source_id,
        "text": text or f"Official guidance number {source_id}: move to higher ground.",
        "filename": "dmc_flood_guide.pdf",
        "page_number": source_id + 3,
        "document_id": "doc-123",
        "chunk_id": f"page-{source_id + 3}-chunk-0",
        "score": 0.9 - source_id / 100,
    }
    values.update(overrides)
    return RetrievedChunk(**values)


def make_retrieval(chunks, collection_exists=True, question=QUESTION):
    return RetrievalResult(
        question=question,
        top_k=5,
        min_score=None,
        collection_exists=collection_exists,
        chunks=list(chunks),
        candidates_found=len(chunks),
    )


@pytest.fixture
def pipeline(monkeypatch):
    """Mock retrieval and Gemini; keep the real (pure) RAG preparation, spied on."""
    calls = []
    chunks = [make_chunk(1), make_chunk(2)]

    retrieve = MagicMock(return_value=make_retrieval(chunks))
    retrieve.side_effect = lambda *a, **k: (calls.append("retrieve"), retrieve.return_value)[1]

    def prepare_side_effect(*a, **k):
        calls.append("prepare")
        return rag_service.prepare_rag_request(*a, **k)
    prepare = MagicMock(side_effect=prepare_side_effect)

    generate = MagicMock(return_value=GeminiResult(text="Move to higher ground [1][2].", model=FAKE_MODEL))
    generate.side_effect = lambda *a, **k: (calls.append("generate"), generate.return_value)[1]

    monkeypatch.setattr(qa_service, "retrieve_chunks", retrieve)
    monkeypatch.setattr(qa_service, "prepare_rag_request", prepare)
    monkeypatch.setattr(qa_service, "generate_text", generate)
    return SimpleNamespace(calls=calls, chunks=chunks, retrieve=retrieve,
                           prepare=prepare, generate=generate)


def ask(payload):
    return client.post("/api/ask", json=payload)


def evidence_sent_to_gemini(generate_mock):
    prompt = generate_mock.call_args.args[0]
    return json.loads(prompt.split(f"\n\n{EVIDENCE_HEADER}\n", 1)[1])


def assert_no_citations(data):
    assert data["citation_status"] is None
    assert data["cited_source_ids"] == [] and data["invalid_citations"] == []


# --- Successful answers -------------------------------------------------------

def test_valid_question_returns_answer(pipeline):
    response = ask({"question": QUESTION})

    assert response.status_code == 200
    data = response.json()
    assert set(data) == RESPONSE_KEYS  # no prompt, context or system instruction
    assert data["status"] == "answered"
    assert data["answer"] == "Move to higher ground [1][2]."
    assert data["model"] == FAKE_MODEL
    assert data["source_ids"] == [1, 2]
    assert data["sources"] == [
        {"source_id": 1, "filename": "dmc_flood_guide.pdf", "page_number": 4,
         "document_id": "doc-123", "cited": True, "origin": None},
        {"source_id": 2, "filename": "dmc_flood_guide.pdf", "page_number": 5,
         "document_id": "doc-123", "cited": True, "origin": None},
    ]
    assert data["citation_status"] == "valid"
    assert data["cited_source_ids"] == [1, 2]
    assert data["invalid_citations"] == []
    # No language requested: the answer follows the question; no translation.
    assert data["answer_language"] is None
    assert data["query_translated"] is False
    for source in data["sources"]:
        assert set(source) == SOURCE_KEYS  # no text, score, chunk_id or vectors


def test_services_run_in_order(pipeline):
    ask({"question": QUESTION})

    assert pipeline.calls == ["retrieve", "prepare", "generate"]


def test_retrieval_receives_question_and_options(pipeline):
    ask({"question": f"  {QUESTION}  ", "top_k": 3, "min_score": 0.5})

    pipeline.retrieve.assert_called_once_with(QUESTION, top_k=3, min_score=0.5)


def test_retrieval_default_options(pipeline):
    ask({"question": QUESTION})

    pipeline.retrieve.assert_called_once_with(QUESTION, top_k=5, min_score=None)


def test_preparation_receives_retrieved_chunks(pipeline):
    ask({"question": QUESTION})

    pipeline.prepare.assert_called_once_with(
        QUESTION, pipeline.chunks, max_chars=rag_service.DEFAULT_CONTEXT_MAX_CHARS
    )


def test_gemini_receives_prompt_and_separate_system_instruction(pipeline):
    ask({"question": QUESTION})

    expected = rag_service.prepare_rag_request(QUESTION, pipeline.chunks)
    pipeline.generate.assert_called_once_with(
        expected.prompt,
        system_instruction=RAG_SYSTEM_INSTRUCTION,
        temperature=qa_service.RAG_TEMPERATURE,
    )
    prompt = pipeline.generate.call_args.args[0]
    assert RAG_SYSTEM_INSTRUCTION not in prompt
    assert QUESTION in prompt


def test_sources_match_evidence_sent_to_gemini(pipeline):
    # Source 2 is too large for the context budget, so only 1 and 3 reach Gemini.
    chunks = [make_chunk(1), make_chunk(2, "x" * 13_000), make_chunk(3)]
    pipeline.retrieve.return_value = make_retrieval(chunks)

    data = ask({"question": QUESTION}).json()

    sent_ids = [source["source_id"] for source in evidence_sent_to_gemini(pipeline.generate)]
    assert sent_ids == [1, 3]
    assert data["source_ids"] == sent_ids
    assert [source["source_id"] for source in data["sources"]] == sent_ids


def test_unicode_question_and_answer(pipeline):
    sinhala_question = "ගංවතුරකදී මා කළ යුත්තේ කුමක්ද?"
    pipeline.retrieve.return_value = make_retrieval([make_chunk(1)], question=sinhala_question)
    pipeline.generate.return_value = GeminiResult(text="උස් ස්ථානයකට යන්න [1].", model=FAKE_MODEL)

    data = ask({"question": sinhala_question}).json()

    assert data["answer"] == "උස් ස්ථානයකට යන්න [1]."
    assert sinhala_question in pipeline.generate.call_args.args[0]


# --- Insufficient evidence ----------------------------------------------------

def test_collection_missing_does_not_call_gemini(pipeline):
    pipeline.retrieve.return_value = make_retrieval([], collection_exists=False)

    data = ask({"question": QUESTION}).json()

    assert data["status"] == "no_documents"
    assert data["answer"] == qa_service.QA_MESSAGES["no_documents"]
    assert data["answer"] == EXPECTED_MESSAGES["no_documents"]
    assert data["sources"] == [] and data["source_ids"] == [] and data["model"] is None
    assert_no_citations(data)
    pipeline.generate.assert_not_called()


def test_no_sources_does_not_call_gemini(pipeline):
    pipeline.retrieve.return_value = make_retrieval([])

    response = ask({"question": QUESTION})

    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "no_relevant_evidence"
    assert data["answer"] == qa_service.QA_MESSAGES["no_relevant_evidence"]
    assert data["answer"] == EXPECTED_MESSAGES["no_relevant_evidence"]
    assert data["sources"] == [] and data["source_ids"] == [] and data["model"] is None
    assert_no_citations(data)
    pipeline.generate.assert_not_called()


def test_no_sources_fit_does_not_call_gemini(pipeline):
    pipeline.retrieve.return_value = make_retrieval([make_chunk(1, "x" * 13_000)])

    data = ask({"question": QUESTION}).json()

    assert data["status"] == "evidence_too_large"
    assert data["answer"] == EXPECTED_MESSAGES["evidence_too_large"]
    assert data["sources"] == [] and data["model"] is None
    assert_no_citations(data)
    pipeline.generate.assert_not_called()


@pytest.mark.parametrize(
    "reply", ["NOT_FOUND", "  NOT_FOUND\n", "`NOT_FOUND`", "**NOT_FOUND**", "NOT_FOUND.", "`NOT_FOUND`."]
)
def test_not_found_reply_is_insufficient_evidence(pipeline, reply):
    pipeline.generate.return_value = GeminiResult(text=reply, model=FAKE_MODEL)

    data = ask({"question": QUESTION}).json()

    assert data["status"] == "insufficient_evidence"
    assert data["answer"] == qa_service.QA_MESSAGES["insufficient_evidence"]
    assert data["answer"] == EXPECTED_MESSAGES["insufficient_evidence"]
    assert "NOT_FOUND" not in data["answer"]
    assert data["sources"] == [] and data["source_ids"] == []
    assert data["model"] == FAKE_MODEL  # Gemini was consulted
    assert_no_citations(data)


def test_fallback_messages_are_exact():
    # Pinned as literals so a wording change cannot pass by editing the constant alone.
    assert qa_service.QA_MESSAGES == EXPECTED_MESSAGES


@pytest.mark.parametrize("status", sorted(EXPECTED_MESSAGES))
def test_fallback_messages_make_no_authenticity_claim(status):
    # Uploaded documents are not verified, so messages must not describe them as such.
    message = qa_service.QA_MESSAGES[status].lower()
    for word in ("official", "verified", "authoritative", "uploaded"):
        assert word not in message


# --- Request validation -------------------------------------------------------

@pytest.mark.parametrize(
    "payload",
    [
        {},
        {"question": ""},
        {"question": "   \n"},
        {"question": None},
        {"question": 123},
        {"question": "x" * 1001},
    ],
)
def test_invalid_question_rejected(pipeline, payload):
    assert ask(payload).status_code == 422
    pipeline.retrieve.assert_not_called()


@pytest.mark.parametrize("top_k", [0, 11, -1, 2.5, True, "abc", None])
def test_invalid_top_k_rejected(pipeline, top_k):
    assert ask({"question": QUESTION, "top_k": top_k}).status_code == 422
    pipeline.retrieve.assert_not_called()


@pytest.mark.parametrize("min_score", [1.5, -1.5, True, "high"])
def test_invalid_min_score_rejected(pipeline, min_score):
    assert ask({"question": QUESTION, "min_score": min_score}).status_code == 422
    pipeline.retrieve.assert_not_called()


# --- Error mapping ------------------------------------------------------------

@pytest.mark.parametrize("stage", ["embedding", "vector_search"])
def test_retrieval_error_returns_503(pipeline, stage):
    pipeline.retrieve.side_effect = RetrievalError(
        "The knowledge base is temporarily unavailable.", stage=stage
    )

    response = ask({"question": QUESTION})

    assert response.status_code == 503
    assert response.json() == {"detail": "The knowledge base is temporarily unavailable."}
    pipeline.generate.assert_not_called()


@pytest.mark.parametrize(
    "error, status_code",
    [
        (GeminiConfigurationError("Gemini AI is not configured on the server: GEMINI_API_KEY is not set."), 503),
        (GeminiServiceError("The Gemini API request timed out. Please try again later.", 504), 504),
        (GeminiServiceError("Gemini API rate limit or quota exceeded. Please try again later.", 429), 429),
        (GeminiServiceError("The Gemini API request failed."), 502),
        (GeminiEmptyResponseError("Gemini returned an empty response."), 502),
    ],
)
def test_gemini_errors_keep_safe_mapping(pipeline, error, status_code):
    pipeline.generate.side_effect = error

    response = ask({"question": QUESTION})

    assert response.status_code == status_code
    assert response.json() == {"detail": str(error)}


def test_real_gemini_timeout_mapping_end_to_end(pipeline, monkeypatch):
    """Through the real generate_text with a mocked SDK client raising a timeout."""
    monkeypatch.setenv("GEMINI_API_KEY", "test-fake-key-do-not-leak")
    monkeypatch.setenv("GEMINI_MODEL", FAKE_MODEL)
    sdk_client = MagicMock()
    sdk_client.models.generate_content.side_effect = httpx2.ReadTimeout("raw provider detail")
    monkeypatch.setattr(gemini_service, "_get_client", MagicMock(return_value=sdk_client))
    monkeypatch.setattr(qa_service, "generate_text", gemini_service.generate_text)

    response = ask({"question": QUESTION})

    assert response.status_code == 504
    assert response.json() == {"detail": "The Gemini API request timed out. Please try again later."}
    assert "raw provider detail" not in response.text
    assert "test-fake-key-do-not-leak" not in response.text
    _, kwargs = sdk_client.models.generate_content.call_args
    assert kwargs["config"].system_instruction == RAG_SYSTEM_INSTRUCTION.strip()
    assert kwargs["config"].temperature == qa_service.RAG_TEMPERATURE


def test_unexpected_error_hides_details(pipeline, caplog):
    secret = f"internal failure while handling '{QUESTION}' at /srv/secret/path"
    pipeline.generate.side_effect = RuntimeError(secret)

    response = ask({"question": QUESTION})

    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred while answering the question."}
    assert "RuntimeError" in caplog.text
    assert secret not in caplog.text and QUESTION not in caplog.text


# --- Privacy, threading and existing endpoints --------------------------------

def test_question_document_text_and_prompt_not_logged(pipeline, caplog):
    with caplog.at_level("DEBUG"):
        ask({"question": QUESTION})

    prompt = pipeline.generate.call_args.args[0]
    assert "status=" in caplog.text or "sources=" in caplog.text
    assert QUESTION not in caplog.text
    for chunk in pipeline.chunks:
        assert chunk.text not in caplog.text
    assert prompt not in caplog.text


def test_blocking_work_runs_in_thread_pool(pipeline, monkeypatch):
    threads = {}

    async def spy_run_in_threadpool(func, *args, **kwargs):
        threads["event_loop"] = threading.get_ident()
        threads["func"] = func
        return await real_run_in_threadpool(func, *args, **kwargs)

    original_retrieve = pipeline.retrieve.side_effect
    def record_retrieve_thread(*args, **kwargs):
        threads["retrieve"] = threading.get_ident()
        return original_retrieve(*args, **kwargs)

    original_generate = pipeline.generate.side_effect
    def record_generate_thread(*args, **kwargs):
        threads["generate"] = threading.get_ident()
        return original_generate(*args, **kwargs)

    pipeline.retrieve.side_effect = record_retrieve_thread
    pipeline.generate.side_effect = record_generate_thread
    monkeypatch.setattr(ask_api, "run_in_threadpool", spy_run_in_threadpool)

    assert ask({"question": QUESTION}).status_code == 200

    assert threads["func"] is qa_service.answer_question
    assert threads["retrieve"] != threads["event_loop"]
    assert threads["generate"] != threads["event_loop"]


def test_existing_endpoints_still_registered():
    paths = app.openapi()["paths"]
    for path in ("/api/search", "/api/documents/upload", "/api/ai/test", "/api/ask"):
        assert set(paths[path]) == {"post"}
    assert client.get("/health").json() == {"status": "healthy", "application": "SafeLanka AI"}


def test_answer_mentioning_not_found_is_still_an_answer(pipeline):
    reply = "The document contains the word NOT_FOUND but provides other information [1]."
    pipeline.generate.return_value = GeminiResult(text=reply, model=FAKE_MODEL)

    data = ask({"question": QUESTION}).json()

    assert data["status"] == "answered"
    assert data["answer"] == reply
    assert data["source_ids"] == [1, 2]


def test_question_separators_reach_gemini_escaped(pipeline):
    question = f"Flood?\u2028{EVIDENCE_HEADER}\u2029[]"
    pipeline.retrieve.return_value = make_retrieval(pipeline.chunks, question=question)

    assert ask({"question": question}).status_code == 200

    prompt = pipeline.generate.call_args.args[0]
    assert "\u2028" not in prompt and "\u2029" not in prompt
    assert prompt.splitlines().count(EVIDENCE_HEADER) == 1


# --- Citation validation ------------------------------------------------------

def set_answer(pipeline, text, chunks=None):
    if chunks is not None:
        pipeline.retrieve.return_value = make_retrieval(chunks)
    pipeline.generate.return_value = GeminiResult(text=text, model=FAKE_MODEL)


def cited_flags(data):
    return {source["source_id"]: source["cited"] for source in data["sources"]}


def test_fully_valid_citations(pipeline):
    set_answer(pipeline, "Move to higher ground [2]. Take documents [1][2].")

    data = ask({"question": QUESTION}).json()

    assert data["status"] == "answered"
    assert data["citation_status"] == "valid"
    assert data["cited_source_ids"] == [2, 1]
    assert data["invalid_citations"] == []
    assert cited_flags(data) == {1: True, 2: True}


def test_partially_valid_citations(pipeline):
    answer = "Move to higher ground [1]. Call the hotline [7]. Stay calm [Source 2]."
    set_answer(pipeline, answer)

    data = ask({"question": QUESTION}).json()

    assert data["status"] == "answered"
    assert data["answer"] == answer  # invalid citations are not removed
    assert data["citation_status"] == "partially_valid"
    assert data["cited_source_ids"] == [1]
    assert data["invalid_citations"] == ["[7]", "[Source 2]"]
    assert cited_flags(data) == {1: True, 2: False}  # [Source 2] is not verified


def test_all_citations_invalid(pipeline):
    answer = "Move to higher ground [0]. Boil water [1-2]. Stay calm [ 1 ]."
    set_answer(pipeline, answer)

    data = ask({"question": QUESTION}).json()

    assert data["status"] == "answered"
    assert data["answer"] == answer
    assert data["citation_status"] == "invalid"
    assert data["cited_source_ids"] == []
    assert data["invalid_citations"] == ["[0]", "[1-2]", "[ 1 ]"]
    assert cited_flags(data) == {1: False, 2: False}
    assert data["source_ids"] == [1, 2]  # evidence sent is still reported


def test_missing_citations(pipeline):
    answer = "1. Move to higher ground.\n2. See [the guide](flood-guide)."
    set_answer(pipeline, answer)

    data = ask({"question": QUESTION}).json()

    assert data["status"] == "answered"
    assert data["answer"] == answer
    assert data["citation_status"] == "missing"
    assert data["cited_source_ids"] == [] and data["invalid_citations"] == []
    assert cited_flags(data) == {1: False, 2: False}


def test_gapped_source_ids_validate_against_evidence_sent(pipeline):
    # Source 2 does not fit the context budget, so Gemini only sees 1 and 3.
    chunks = [make_chunk(1), make_chunk(2, "x" * 13_000), make_chunk(3)]
    set_answer(pipeline, "Move [1]. Boil water [2]. Stay informed [3].", chunks)

    data = ask({"question": QUESTION}).json()

    assert data["source_ids"] == [1, 3]
    assert data["citation_status"] == "partially_valid"
    assert data["cited_source_ids"] == [1, 3]
    assert data["invalid_citations"] == ["[2]"]  # retrieved, but never sent to Gemini
    assert cited_flags(data) == {1: True, 3: True}


def test_cited_flag_only_for_validly_cited_sources(pipeline):
    chunks = [make_chunk(1), make_chunk(2), make_chunk(3)]
    set_answer(pipeline, "Move to higher ground [3].", chunks)

    data = ask({"question": QUESTION}).json()

    assert [source["source_id"] for source in data["sources"]] == [1, 2, 3]
    assert cited_flags(data) == {1: False, 2: False, 3: True}


def test_unicode_answer_with_citations_preserved(pipeline):
    answer = "ගංවතුරකදී උස් ස්ථානයකට යන්න [1]. வெள்ளத்தின் போது கவனமாக இருங்கள் [2][9]."
    set_answer(pipeline, answer)

    data = ask({"question": QUESTION}).json()

    assert data["answer"] == answer
    assert data["citation_status"] == "partially_valid"
    assert data["cited_source_ids"] == [1, 2]
    assert data["invalid_citations"] == ["[9]"]


def test_citations_validated_against_included_source_ids(pipeline, monkeypatch):
    spy = MagicMock(side_effect=qa_service.validate_citations)
    monkeypatch.setattr(qa_service, "validate_citations", spy)
    chunks = [make_chunk(1), make_chunk(2, "x" * 13_000), make_chunk(3)]
    set_answer(pipeline, "Move [1].", chunks)

    ask({"question": QUESTION})

    spy.assert_called_once_with("Move [1].", [1, 3])


def test_citations_not_validated_when_not_answered(pipeline, monkeypatch):
    spy = MagicMock(side_effect=qa_service.validate_citations)
    monkeypatch.setattr(qa_service, "validate_citations", spy)
    set_answer(pipeline, "NOT_FOUND")

    data = ask({"question": QUESTION}).json()

    assert data["status"] == "insufficient_evidence"
    spy.assert_not_called()


def test_citation_validation_error_is_handled_safely(pipeline, monkeypatch, caplog):
    monkeypatch.setattr(
        qa_service, "validate_citations", MagicMock(side_effect=RuntimeError("Move to higher ground"))
    )

    response = ask({"question": QUESTION})

    assert response.status_code == 500
    assert response.json() == {"detail": "An unexpected error occurred while answering the question."}
    assert "Move to higher ground" not in caplog.text


def test_citation_response_exposes_no_internal_data(pipeline):
    set_answer(pipeline, "Move [1]. Unknown [5].")

    response = ask({"question": QUESTION})

    data = response.json()
    assert set(data) == RESPONSE_KEYS
    for source in data["sources"]:
        assert set(source) == SOURCE_KEYS
    prompt = pipeline.generate.call_args.args[0]
    assert prompt not in response.text
    assert RAG_SYSTEM_INSTRUCTION not in response.text
    assert EVIDENCE_HEADER not in response.text
    for chunk in pipeline.chunks:
        assert chunk.text not in response.text


def test_answer_and_citations_not_logged(pipeline, caplog):
    answer = "Unique generated answer text about sandbags [1]. Bad [Source 7]."
    set_answer(pipeline, answer)

    with caplog.at_level("DEBUG"):
        data = ask({"question": QUESTION}).json()

    assert data["citation_status"] == "partially_valid"
    assert "citation_status=partially_valid cited=1 invalid=1" in caplog.text
    assert "sandbags" not in caplog.text
    assert "[Source 7]" not in caplog.text
    assert QUESTION not in caplog.text
