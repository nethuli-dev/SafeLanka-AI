"""End-to-end /api/ask tests through the real RAG pipeline.

Only the external boundaries are mocked:

- the embedding model (embedding_service.get_embedding_model -> FakeEmbeddingModel)
- the Qdrant client (vector_service.client -> MagicMock)
- the Gemini SDK client (gemini_service._get_client -> MagicMock)

Everything in between runs for real: generate_query_embedding,
search_similar_chunks, retrieve_chunks, prepare_rag_request, generate_text,
validate_citations, answer_question and the /api/ask endpoint.
"""

import json
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import httpx2
import numpy as np
import pytest
from fastapi.testclient import TestClient
from google.genai import errors as genai_errors
from qdrant_client.http.exceptions import ResponseHandlingException, UnexpectedResponse

from app.main import app
from app.services import embedding_service, gemini_service, qa_service, vector_service
from app.services.rag_service import RAG_SYSTEM_INSTRUCTION


client = TestClient(app)

FAKE_API_KEY = "test-fake-gemini-key-do-not-leak"
FAKE_MODEL = "gemini-test-model"
QUESTION = "What should I do during a flood warning?"
EVIDENCE_HEADER = "EVIDENCE (JSON array of sources):"
FAKE_VECTOR_VALUE = 0.0625  # exact in binary, so the vector compares equal after tolist()
UNAVAILABLE = "The knowledge base is temporarily unavailable."
UNEXPECTED_ASK_ERROR = "An unexpected error occurred while answering the question."

# Three chunks as stored by ingestion, in Qdrant's ranking order.
STORED_CHUNKS = [
    (0.91, {
        "text": "Move to higher ground immediately when a flood warning is issued.",
        "filename": "dmc_flood_guide.pdf", "page_number": 4,
        "document_id": "doc-flood", "chunk_id": "page-4-chunk-0", "file_hash": "a" * 64,
    }),
    (0.84, {
        "text": "Keep an emergency kit with clean water, a torch and medicines.",
        "filename": "dmc_flood_guide.pdf", "page_number": 7,
        "document_id": "doc-flood", "chunk_id": "page-7-chunk-1", "file_hash": "a" * 64,
    }),
    (0.79, {
        "text": "Cracks in walls and tilting trees are landslide warning signs.",
        "filename": "nbro_landslide_guide.pdf", "page_number": 2,
        "document_id": "doc-landslide", "chunk_id": "page-2-chunk-0", "file_hash": "b" * 64,
    }),
]


class FakeEmbeddingModel:
    """Stands in for SentenceTransformer: records inputs, returns fixed vectors."""

    def __init__(self):
        self.calls = []
        self.error = None

    def encode(self, texts, normalize_embeddings=False):
        self.calls.append((list(texts), normalize_embeddings))
        if self.error:
            raise self.error
        return np.full((len(texts), 384), FAKE_VECTOR_VALUE)


def qdrant_points(chunks):
    return SimpleNamespace(points=[SimpleNamespace(score=score, payload=dict(payload))
                                   for score, payload in chunks])


def gemini_error(error_class, code, status, message="Request failed"):
    return error_class(code, {"error": {"code": code, "message": message, "status": status}})


@pytest.fixture
def rag(monkeypatch):
    """Mock the three external boundaries; the default run answers with [1][2]."""
    model = FakeEmbeddingModel()
    monkeypatch.setattr(embedding_service, "get_embedding_model", lambda: model)

    qdrant = MagicMock()
    qdrant.collection_exists.return_value = True
    qdrant.query_points.return_value = qdrant_points(STORED_CHUNKS)
    monkeypatch.setattr(vector_service, "client", qdrant)

    monkeypatch.setenv("GEMINI_API_KEY", FAKE_API_KEY)
    monkeypatch.setenv("GEMINI_MODEL", FAKE_MODEL)
    sdk = MagicMock()
    sdk.models.generate_content.return_value = SimpleNamespace(
        text="1. Move to higher ground [1].\n2. Keep an emergency kit ready [2]."
    )
    get_client = MagicMock(return_value=sdk)
    monkeypatch.setattr(gemini_service, "_get_client", get_client)

    return SimpleNamespace(model=model, qdrant=qdrant, sdk=sdk, get_client=get_client)


def ask(payload=None, test_client=client):
    return test_client.post("/api/ask", json=payload or {"question": QUESTION})


def set_reply(rag, text):
    rag.sdk.models.generate_content.return_value = SimpleNamespace(text=text)


def gemini_request(rag):
    return rag.sdk.models.generate_content.call_args.kwargs


def evidence_sent_to_gemini(rag):
    prompt = gemini_request(rag)["contents"]
    return json.loads(prompt.split(f"\n\n{EVIDENCE_HEADER}\n", 1)[1])


def assert_no_citations(data):
    assert data["citation_status"] is None
    assert data["cited_source_ids"] == [] and data["invalid_citations"] == []


# --- A. Successful pipeline ---------------------------------------------------

def test_full_pipeline_returns_cited_answer_with_source_metadata(rag):
    response = ask()

    assert response.status_code == 200
    assert response.json() == {
        "answer": "1. Move to higher ground [1].\n2. Keep an emergency kit ready [2].",
        "status": "answered",
        "sources": [
            {"source_id": 1, "filename": "dmc_flood_guide.pdf", "page_number": 4,
             "document_id": "doc-flood", "cited": True, "origin": None},
            {"source_id": 2, "filename": "dmc_flood_guide.pdf", "page_number": 7,
             "document_id": "doc-flood", "cited": True, "origin": None},
            {"source_id": 3, "filename": "nbro_landslide_guide.pdf", "page_number": 2,
             "document_id": "doc-landslide", "cited": False, "origin": None},
        ],
        "source_ids": [1, 2, 3],
        "model": FAKE_MODEL,
        "citation_status": "valid",
        "cited_source_ids": [1, 2],
        "invalid_citations": [],
        "answer_language": None,
        "query_translated": False,
    }


def test_question_is_embedded_and_used_for_the_qdrant_search(rag):
    ask({"question": f"  {QUESTION}  ", "top_k": 3})

    assert rag.model.calls == [([f"query: {QUESTION}"], True)]
    rag.qdrant.query_points.assert_called_once_with(
        collection_name="safelanka_knowledge",
        query=[FAKE_VECTOR_VALUE] * 384,
        limit=3,
        with_payload=True,
    )


def test_gemini_receives_retrieved_evidence_prompt_and_system_instruction(rag):
    ask()

    rag.get_client.assert_called_once_with(FAKE_API_KEY)
    request = gemini_request(rag)
    assert request["model"] == FAKE_MODEL
    assert request["config"].system_instruction == RAG_SYSTEM_INSTRUCTION.strip()
    assert request["config"].temperature == qa_service.RAG_TEMPERATURE
    assert RAG_SYSTEM_INSTRUCTION.strip() not in request["contents"]
    assert json.dumps(QUESTION) in request["contents"]

    # Evidence = the Qdrant payloads, numbered in ranking order; no scores,
    # chunk IDs or file hashes are sent to Gemini.
    assert evidence_sent_to_gemini(rag) == [
        {"source_id": source_id, "filename": payload["filename"],
         "page_number": payload["page_number"], "document_id": payload["document_id"],
         "text": payload["text"]}
        for source_id, (_, payload) in enumerate(STORED_CHUNKS, start=1)
    ]


def test_sinhala_question_flows_through_the_pipeline(rag):
    question = "ගංවතුරකදී මා කළ යුත්තේ කුමක්ද?"
    set_reply(rag, "උස් ස්ථානයකට යන්න [1].")

    data = ask({"question": question}).json()

    assert rag.model.calls == [([f"query: {question}"], True)]
    assert question in gemini_request(rag)["contents"]  # readable, not \u-escaped
    assert data["answer"] == "උස් ස්ථානයකට යන්න [1]."
    assert data["citation_status"] == "valid" and data["cited_source_ids"] == [1]


# --- B. Retrieval and evidence handling ---------------------------------------

def test_no_documents_skips_search_and_gemini(rag):
    rag.qdrant.collection_exists.return_value = False

    data = ask().json()

    assert data["status"] == "no_documents"
    assert data["answer"] == qa_service.QA_MESSAGES["no_documents"]
    assert data["sources"] == [] and data["source_ids"] == [] and data["model"] is None
    assert_no_citations(data)
    rag.qdrant.query_points.assert_not_called()
    rag.sdk.models.generate_content.assert_not_called()


def test_no_search_results_skips_gemini(rag):
    rag.qdrant.query_points.return_value = qdrant_points([])

    data = ask().json()

    assert data["status"] == "no_relevant_evidence"
    assert_no_citations(data)
    rag.sdk.models.generate_content.assert_not_called()


def test_min_score_filtering_renumbers_and_limits_evidence(rag):
    # Only the first two chunks score >= 0.8; IDs are assigned after filtering.
    set_reply(rag, "Move [1]. Keep a kit [2]. Watch for cracks [3].")

    data = ask({"question": QUESTION, "min_score": 0.8}).json()

    assert [s["source_id"] for s in evidence_sent_to_gemini(rag)] == [1, 2]
    assert data["source_ids"] == [1, 2]
    assert data["citation_status"] == "partially_valid"
    assert data["cited_source_ids"] == [1, 2]
    assert data["invalid_citations"] == ["[3]"]  # filtered out, never sent to Gemini


def test_min_score_filtering_everything_skips_gemini(rag):
    data = ask({"question": QUESTION, "min_score": 0.95}).json()

    assert data["status"] == "no_relevant_evidence"
    assert_no_citations(data)
    rag.sdk.models.generate_content.assert_not_called()


def test_evidence_over_context_limit_creates_gap_in_source_ids(rag):
    chunks = [STORED_CHUNKS[0], (0.84, {**STORED_CHUNKS[1][1], "text": "x" * 13_000}), STORED_CHUNKS[2]]
    rag.qdrant.query_points.return_value = qdrant_points(chunks)
    set_reply(rag, "Move [1]. Kit [2]. Cracks [3].")

    data = ask().json()

    # Source 2 does not fit the 12,000-character budget; IDs keep their numbers.
    sent = evidence_sent_to_gemini(rag)
    assert [s["source_id"] for s in sent] == [1, 3]
    assert "x" * 13_000 not in gemini_request(rag)["contents"]
    assert data["source_ids"] == [1, 3]
    assert [(s["source_id"], s["filename"], s["page_number"], s["cited"]) for s in data["sources"]] == [
        (1, "dmc_flood_guide.pdf", 4, True),
        (3, "nbro_landslide_guide.pdf", 2, True),
    ]
    assert data["citation_status"] == "partially_valid"
    assert data["cited_source_ids"] == [1, 3]
    assert data["invalid_citations"] == ["[2]"]


def test_all_evidence_over_context_limit_skips_gemini(rag):
    rag.qdrant.query_points.return_value = qdrant_points(
        [(0.9, {**STORED_CHUNKS[0][1], "text": "x" * 13_000})]
    )

    data = ask().json()

    assert data["status"] == "evidence_too_large"
    assert_no_citations(data)
    rag.sdk.models.generate_content.assert_not_called()


def test_source_metadata_matches_payload_for_every_source_id(rag):
    chunks = STORED_CHUNKS + [(0.7, {"text": "Boil water before drinking.", "filename": "health.pdf",
                                     "document_id": "doc-health", "chunk_id": "page-1-chunk-0"})]
    rag.qdrant.query_points.return_value = qdrant_points(chunks)

    data = ask().json()

    expected = [
        (source_id, payload["filename"], payload.get("page_number"), payload["document_id"])
        for source_id, (_, payload) in enumerate(chunks, start=1)
    ]
    sent = [(s["source_id"], s["filename"], s["page_number"], s["document_id"])
            for s in evidence_sent_to_gemini(rag)]
    returned = [(s["source_id"], s["filename"], s["page_number"], s["document_id"])
                for s in data["sources"]]
    assert sent == returned == expected  # page_number missing -> None
    assert data["source_ids"] == [1, 2, 3, 4]


# --- C. Gemini integration ----------------------------------------------------

@pytest.mark.parametrize(
    "reply",
    [SimpleNamespace(text=None), SimpleNamespace(text=""), SimpleNamespace(text="  \n"), SimpleNamespace()],
    ids=["none", "empty", "whitespace", "no-text-attribute"],
)
def test_empty_gemini_response_returns_502(rag, reply):
    rag.sdk.models.generate_content.return_value = reply

    response = ask()

    assert response.status_code == 502
    assert response.json() == {"detail": "Gemini returned an empty response."}


@pytest.mark.parametrize(
    "error, status_code, detail",
    [
        (httpx2.ReadTimeout("read timed out"), 504,
         "The Gemini API request timed out. Please try again later."),
        (httpx2.ConnectError("connection refused"), 502, "Could not reach the Gemini API."),
        (gemini_error(genai_errors.ClientError, 429, "RESOURCE_EXHAUSTED"), 429,
         "Gemini API rate limit or quota exceeded. Please try again later."),
        (gemini_error(genai_errors.ClientError, 404, "NOT_FOUND"), 503,
         "Gemini AI is misconfigured on the server: the model set in GEMINI_MODEL is not available."),
        (RuntimeError("SDK changed"), 500, "An unexpected error occurred while calling Gemini."),
    ],
    ids=["timeout", "network", "quota", "model-not-found", "unexpected-sdk-error"],
)
def test_gemini_errors_propagate_safely(rag, error, status_code, detail):
    rag.sdk.models.generate_content.side_effect = error

    response = ask()

    assert response.status_code == status_code
    assert response.json() == {"detail": detail}


@pytest.mark.parametrize(
    "payload, calls",
    [
        ({"question": QUESTION}, 1),
        # The translation fails too, and the answer is still attempted.
        ({"question": "ගංවතුරකදී මා කළ යුත්තේ කුමක්ද?", "language": "si"}, 2),
    ],
    ids=["english", "sinhala"],
)
@pytest.mark.parametrize(
    "code, status, detail",
    [
        (503, "UNAVAILABLE", "The Gemini API is temporarily unavailable. Please try again later."),
        (504, "DEADLINE_EXCEEDED", "The Gemini API took too long to respond. Please try again later."),
    ],
)
def test_google_503_and_504_keep_their_status(rag, code, status, detail, payload, calls, caplog):
    rag.sdk.models.generate_content.side_effect = gemini_error(
        genai_errors.ServerError, code, status, message=f"raw Google text {FAKE_API_KEY}"
    )

    response = ask(payload)

    # The web app chooses its message by status: 503 "unavailable", 504 "took too long".
    assert response.status_code == code
    assert response.json() == {"detail": detail}
    assert rag.sdk.models.generate_content.call_count == calls  # reported, not retried
    assert f"code={code} status={status}" in caplog.text
    for text in (response.text, caplog.text):
        assert "raw Google text" not in text
        assert FAKE_API_KEY not in text


@pytest.mark.parametrize("code, status", [(500, "INTERNAL"), (502, "BAD_GATEWAY")])
def test_other_google_server_errors_return_502(rag, code, status):
    rag.sdk.models.generate_content.side_effect = gemini_error(genai_errors.ServerError, code, status)

    response = ask()

    assert response.status_code == 502
    assert response.json() == {"detail": "The Gemini API request failed."}


@pytest.mark.parametrize(
    "code, status",
    [(400, "INVALID_ARGUMENT"), (401, "UNAUTHENTICATED"), (403, "PERMISSION_DENIED")],
)
def test_gemini_authentication_failure_returns_502_without_key(rag, code, status, caplog):
    # Current design: an invalid key is reported as a failed request (502).
    rag.sdk.models.generate_content.side_effect = gemini_error(
        genai_errors.ClientError, code, status, message=f"API key not valid: {FAKE_API_KEY}"
    )

    response = ask()

    assert response.status_code == 502
    assert response.json() == {"detail": "The Gemini API request failed."}
    assert FAKE_API_KEY not in response.text
    assert FAKE_API_KEY not in caplog.text


def test_missing_api_key_returns_503_without_contacting_gemini(rag, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY")

    response = ask()

    assert response.status_code == 503
    assert response.json() == {
        "detail": "Gemini AI is not configured on the server: GEMINI_API_KEY is not set."
    }
    rag.get_client.assert_not_called()


def test_unexpected_gemini_response_object_returns_generic_500(rag, caplog):
    class BrokenResponse:
        @property
        def text(self):
            raise ValueError(f"Blocked candidate for question {QUESTION}")

    rag.sdk.models.generate_content.return_value = BrokenResponse()

    response = ask()

    assert response.status_code == 500
    assert response.json() == {"detail": UNEXPECTED_ASK_ERROR}
    assert "ValueError" in caplog.text
    assert QUESTION not in caplog.text


# --- D. Citation integration --------------------------------------------------

@pytest.mark.parametrize(
    "answer, citation_status, cited, invalid",
    [
        ("Move [1]. Kit [2]. Cracks [3].", "valid", [1, 2, 3], []),
        ("Kit [2][2]. Move [1][2]. Again [1].", "valid", [2, 1], []),
        ("Move [1]. Call the hotline [9]. Kit [Source 2].", "partially_valid", [1], ["[9]", "[Source 2]"]),
        ("Move [0]. Kit [1-2]. Cracks [ 3 ].", "invalid", [], ["[0]", "[1-2]", "[ 3 ]"]),
        ("Move to higher ground. See [the guide](flood-guide).", "missing", [], []),
    ],
    ids=["all-valid", "repeated", "partially-valid", "all-invalid", "missing"],
)
def test_citations_validated_against_evidence_sent(rag, answer, citation_status, cited, invalid):
    set_reply(rag, answer)

    data = ask().json()

    assert data["status"] == "answered"
    assert data["answer"] == answer
    assert data["citation_status"] == citation_status
    assert data["cited_source_ids"] == cited
    assert data["invalid_citations"] == invalid
    assert {s["source_id"]: s["cited"] for s in data["sources"]} == {
        source_id: source_id in cited for source_id in (1, 2, 3)
    }


def test_citation_beyond_top_k_is_invalid(rag):
    # Qdrant returns only top_k=2 chunks, so [3] refers to nothing Gemini saw.
    rag.qdrant.query_points.return_value = qdrant_points(STORED_CHUNKS[:2])
    set_reply(rag, "Move [1]. Cracks [3].")

    data = ask({"question": QUESTION, "top_k": 2}).json()

    assert data["source_ids"] == [1, 2]
    assert data["cited_source_ids"] == [1]
    assert data["invalid_citations"] == ["[3]"]


def test_not_found_reply_has_no_sources_or_citations(rag):
    set_reply(rag, "NOT_FOUND")

    data = ask().json()

    assert data["status"] == "insufficient_evidence"
    assert data["sources"] == [] and data["source_ids"] == []
    assert data["model"] == FAKE_MODEL
    assert_no_citations(data)


# --- E. API-level failure handling --------------------------------------------

def qdrant_unavailable_error():
    return ResponseHandlingException(
        httpx.ConnectError("Connection refused: http://qdrant-user:qdrant-secret@qdrant:6333")
    )


def test_embedding_model_load_failure_returns_503(rag, monkeypatch):
    monkeypatch.setattr(
        embedding_service, "get_embedding_model",
        MagicMock(side_effect=OSError("Can't load model from /Users/someone/.cache/huggingface")),
    )

    response = ask()

    assert response.status_code == 503
    assert response.json() == {"detail": UNAVAILABLE}
    assert "huggingface" not in response.text
    rag.qdrant.query_points.assert_not_called()
    rag.sdk.models.generate_content.assert_not_called()


def test_embedding_encode_failure_returns_503(rag):
    rag.model.error = RuntimeError(f"CUDA error while encoding '{QUESTION}'")

    response = ask()

    assert response.status_code == 503
    assert response.json() == {"detail": UNAVAILABLE}
    rag.qdrant.query_points.assert_not_called()
    rag.sdk.models.generate_content.assert_not_called()


@pytest.mark.parametrize(
    "setup",
    [
        lambda q: setattr(q.collection_exists, "side_effect", qdrant_unavailable_error()),
        lambda q: setattr(q.query_points, "side_effect", qdrant_unavailable_error()),
        lambda q: setattr(q.query_points, "side_effect", ResponseHandlingException(
            httpx.ReadTimeout("timed out")
        )),
        lambda q: setattr(q.query_points, "side_effect", UnexpectedResponse(
            404, "Not Found", b'{"status":{"error":"Collection doesn\'t exist!"}}', httpx.Headers()
        )),
        lambda q: setattr(q.query_points, "return_value", SimpleNamespace()),  # malformed result
    ],
    ids=["collection-check-down", "search-down", "search-timeout", "collection-deleted", "malformed-result"],
)
def test_qdrant_failures_return_503_without_details(rag, setup):
    setup(rag.qdrant)

    response = ask()

    assert response.status_code == 503
    assert response.json() == {"detail": UNAVAILABLE}
    assert "qdrant-secret" not in response.text
    rag.sdk.models.generate_content.assert_not_called()


def test_context_construction_failure_returns_generic_500(rag, monkeypatch, caplog):
    # Not reachable with valid input; simulates an internal bug in preparation.
    def broken_prepare(question, chunks, max_chars):
        raise ValueError(f"could not build context for {question}")
    monkeypatch.setattr(qa_service, "prepare_rag_request", broken_prepare)

    response = ask()

    assert response.status_code == 500
    assert response.json() == {"detail": UNEXPECTED_ASK_ERROR}
    assert QUESTION not in response.text and QUESTION not in caplog.text
    rag.sdk.models.generate_content.assert_not_called()


def test_pipeline_logs_contain_no_question_evidence_answer_or_key(rag, caplog):
    answer = "Unique generated answer about sandbags [1]."
    set_reply(rag, answer)

    with caplog.at_level("DEBUG"):
        response = ask()

    assert response.status_code == 200
    assert "citation_status=valid" in caplog.text
    for secret in [QUESTION, answer, FAKE_API_KEY, *(payload["text"] for _, payload in STORED_CHUNKS)]:
        assert secret not in caplog.text


def test_success_response_exposes_no_internal_data(rag):
    response = ask()

    prompt = gemini_request(rag)["contents"]
    assert prompt not in response.text
    assert RAG_SYSTEM_INSTRUCTION.strip() not in response.text
    assert EVIDENCE_HEADER not in response.text
    for score, payload in STORED_CHUNKS:
        assert payload["text"] not in response.text
        assert payload["chunk_id"] not in response.text
        assert payload["file_hash"] not in response.text
        assert str(score) not in response.text
    assert str(FAKE_VECTOR_VALUE) not in response.text
    assert FAKE_API_KEY not in response.text


# --- Current behaviour and defect: malformed Qdrant payload metadata ----------

non_raising_client = TestClient(app, raise_server_exceptions=False)

MALFORMED_PAYLOADS = [
    {**STORED_CHUNKS[0][1], "filename": None},
    {**STORED_CHUNKS[0][1], "page_number": "four"},
]


@pytest.mark.parametrize("payload", MALFORMED_PAYLOADS, ids=["filename-null", "page-number-text"])
def test_malformed_payload_metadata_currently_crashes_after_gemini(rag, payload):
    # Current behaviour: the bad value reaches AskResponse, which is built
    # outside the endpoint's error handling, so the request fails with an
    # unhandled exception (plain-text 500) after Gemini has already been paid for.
    rag.qdrant.query_points.return_value = qdrant_points([(0.9, payload)])

    response = ask(test_client=non_raising_client)

    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    rag.sdk.models.generate_content.assert_called_once()


@pytest.mark.xfail(strict=True, reason=(
    "Defect: malformed Qdrant payload metadata raises while building AskResponse, "
    "outside /api/ask error handling -> unhandled plain-text 500 instead of the JSON error"
))
@pytest.mark.parametrize("payload", MALFORMED_PAYLOADS, ids=["filename-null", "page-number-text"])
def test_defect_malformed_payload_should_return_json_error(rag, payload):
    rag.qdrant.query_points.return_value = qdrant_points([(0.9, payload)])

    response = ask(test_client=non_raising_client)

    assert response.headers["content-type"].startswith("application/json")
    assert response.json() == {"detail": UNEXPECTED_ASK_ERROR}
